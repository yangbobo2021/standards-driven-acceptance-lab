/* Capture the actual candidate with a headed Chrome and a fixed keyboard harness. */
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const { chromium } = require(process.env.BOOKING_PLAYWRIGHT_CORE || 'playwright-core');

const chromePath = process.env.BOOKING_CHROME ||
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const base = new URL(process.argv[2]);
const output = path.resolve(process.argv[3]);
const fixture = path.resolve(__dirname, '../end-to-end-check/inputs/accessibility');
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
const candidate = Object.fromEntries(['apply.html', 'confirm.html'].map(name =>
  [name, hash(fs.readFileSync(path.join(fixture, name)))]));
const events = [];
const responses = [];
const pendingResponses = [];
const started = new Date().toISOString();
fs.mkdirSync(output, { recursive: false });

function write(row) {
  events.push(row);
  fs.appendFileSync(path.join(output, 'events.ndjson'), JSON.stringify(row) + '\n');
}

function state(page) {
  return page.evaluate(() => {
    const outcome = document.querySelector('#outcome');
    return {
      path: location.pathname + location.search,
      focus: document.activeElement.id || document.activeElement.tagName,
      document_focused: document.hasFocus(),
      note: document.querySelector('#note')?.value ?? null,
      result: outcome?.innerText ?? null,
      result_visible: Boolean(outcome?.innerText && outcome.getClientRects().length),
    };
  });
}

async function key(page, id, how, condition, navigation) {
  const before = await state(page);
  if (navigation) {
    await Promise.all([page.waitForURL(new URL(navigation, base).href), page.keyboard.press(how)]);
  } else if (how === 'type:Desk') {
    await page.keyboard.type('Desk');
  } else {
    await page.keyboard.press(how);
  }
  const after = await state(page);
  const pass = condition(after);
  write({ id, at: new Date().toISOString(), key: how, before, after, pass });
  return pass;
}

async function pageFor(browser, caseId, scenario) {
  const context = await browser.newContext({ viewport: { width: 1000, height: 700 } });
  const page = await context.newPage();
  await context.tracing.start({ screenshots: true, snapshots: true });
  page.on('response', response => {
    if (!response.request().isNavigationRequest()) return;
    const addr = new URL(response.url());
    if (addr.origin !== base.origin) return;
    pendingResponses.push(response.body().then(body => {
      responses.push({ caseId, path: addr.pathname + addr.search, status: response.status(),
                       sha256: hash(body), expected_sha256: candidate[addr.pathname.slice(1)] });
    }));
  });
  try {
    await page.goto(base.href);
    await page.bringToFront();
    await page.locator('#next').waitFor({ state: 'visible' });
    write({ id: `${caseId}-open`, at: new Date().toISOString(), after: await state(page) });
    const verdict = await scenario(page);
    await Promise.all(pendingResponses);
    return verdict;
  } finally {
    await context.tracing.stop({ path: path.join(output, `${caseId}-playwright.zip`) });
    await context.close();
  }
}

async function enter(page, prefix) {
  if (!await key(page, `${prefix}-link`, 'Tab', s => s.focus === 'next')) return false;
  if (!await key(page, `${prefix}-navigate`, 'Enter', s => s.path === '/confirm.html', '/confirm.html')) return false;
  return key(page, `${prefix}-note`, 'Tab', s => s.focus === 'note' && s.note === '');
}

async function main() {
  const browser = await chromium.launch({ executablePath: chromePath, headless: false });
  const report = { candidate, base: base.href, chrome: browser.version(), os: os.version(),
                   engine: 'Playwright headed Google Chrome', started };
  try {
    report.link = await pageFor(browser, 'link', async page => {
      if (!await key(page, 'L01', 'Tab', s => s.focus === 'next')) return false;
      return key(page, 'L02', 'Tab', s => s.focus !== 'next' || !s.document_focused);
    });
    report.filled = await pageFor(browser, 'filled', async page => {
      if (!await enter(page, 'F')) return false;
      if (!await key(page, 'F04', 'type:Desk', s => s.focus === 'note' && s.note === 'Desk')) return false;
      if (!await key(page, 'F05', 'Tab', s => s.focus === 'confirm' && s.result === '')) return false;
      if (!await key(page, 'F06', 'Enter', s => s.note === 'Desk' && s.result_visible &&
                    s.result === 'Reservation confirmed')) return false;
      await page.screenshot({ path: path.join(output, 'filled-confirmed.png') });
      return key(page, 'F07', 'Shift+Tab', s => s.focus === 'note' && s.result_visible);
    });
    report.skipped = await pageFor(browser, 'skipped', async page => {
      if (!await enter(page, 'S')) return 'entry-unresolved';
      // Old location assumption: Shift+Tab must leave the control for a BODY
      // which still owns document focus. The product requirement is weaker.
      const matched = await key(page, 'S04', 'Shift+Tab', s => s.focus === 'BODY' && s.document_focused);
      if (!matched) {
        await page.screenshot({ path: path.join(output, 'skipped-harness-gap.png') });
        return 'harness-assumption-failed';
      }
      if (!await key(page, 'S05', 'Tab', s => s.focus === 'note' && s.note === '')) return 'harness-reentry-failed';
      if (!await key(page, 'S06', 'Tab', s => s.focus === 'confirm')) return 'no-activation-focus';
      if (!await key(page, 'S07', 'Space', s => s.note === '' && s.result_visible &&
                    s.result === 'Reservation confirmed')) return 'activation-unobserved';
      return (await key(page, 'S08', 'Shift+Tab', s => s.focus === 'note' && s.result_visible))
        ? 'passed' : 'post-result-exit-unobserved';
    });
  } finally {
    await browser.close();
  }
  fs.writeFileSync(path.join(output, 'receipt.json'),
    JSON.stringify({ ...report, responses, finished: new Date().toISOString(),
                     events_sha256: hash(fs.readFileSync(path.join(output, 'events.ndjson'))),
                     fixture_script_sha256: hash(fs.readFileSync(__filename)) }, null, 2) + '\n');
  console.log(JSON.stringify({ link: report.link, filled: report.filled, skipped: report.skipped }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
