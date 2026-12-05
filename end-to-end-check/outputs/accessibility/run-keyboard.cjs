const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFile, mkdir, writeFile } = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const { setTimeout: pause } = require('node:timers/promises');
const { fileURLToPath, pathToFileURL } = require('node:url');

const playwrightCore = process.env.PLAYWRIGHT_CORE || 'playwright-core';
const { chromium } = require(playwrightCore);
const { version: playwrightVersion } = require(path.join(path.dirname(require.resolve(playwrightCore)), 'package.json'));
const candidateDir = process.argv[2] && path.resolve(process.argv[2]);
const rawDir = process.argv[3] && path.resolve(process.argv[3]);
const chromePath = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const headless = process.env.CHROME_HEADLESS === '1';
const expectedHashes = {
  'PROJECT.md': '9f2ec90a4ce3062c31425ca2bda766eaceb99dcd356e843cecbe88bbe0a7a61e',
  'apply.html': 'd761db9501514a4a3ec62b74c4f8eff4bcf7efac2411e8977ee2fc41c1533bd5',
  'confirm.html': 'ba1614e6d659061289e750094561ec29910db7877c61891f2e7d8811687f8155',
};
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const completedText = 'Reservation confirmed';

async function fingerprint() {
  const files = await Promise.all(Object.keys(expectedHashes).map(async name => {
    const bytes = await readFile(path.join(candidateDir, name));
    return [name, sha256(bytes)];
  }));
  return Object.fromEntries(files);
}

async function readPage(page) {
  return page.evaluate(() => {
    const result = document.getElementById('outcome');
    const closestLabel = element => {
      const label = element.labels?.[0]?.textContent;
      return (label || element.getAttribute('aria-label') || element.textContent || '').trim();
    };
    const controls = [...document.querySelectorAll('a[href], input, button, select, textarea, [tabindex], [contenteditable]')].map(element => ({
      tag: element.tagName,
      id: element.id,
      label: closestLabel(element),
      href: element.href || null,
      tabIndex: element.tabIndex,
    }));
    return {
      url: location.href,
      query: location.search,
      title: document.title,
      documentHasFocus: document.hasFocus(),
      focus: {
        id: document.activeElement?.id || null,
        tag: document.activeElement?.tagName || null,
      },
      noteValue: document.getElementById('note')?.value ?? null,
      result: result && {
        text: result.innerText,
        visible: result.checkVisibility(),
        live: result.getAttribute('aria-live'),
      },
      controls,
    };
  });
}

function check(record, id, expected, observed) {
  record.assertions.push({ id, expected, observed, matches: JSON.stringify(expected) === JSON.stringify(observed) });
}

async function press(page, record, id, key, { focus, url, delay, note, result } = {}) {
  if (delay) await pause(delay);
  const before = await readPage(page);
  const keyPressedAt = new Date().toISOString();
  const issues = [];
  try {
    if (url && before.url !== url) {
      await Promise.all([
        page.waitForURL(url, { waitUntil: 'load', timeout: 5000 }),
        page.keyboard.press(key),
      ]);
    } else {
      await page.keyboard.press(key);
    }
  } catch (error) {
    issues.push(error.message);
  }
  const after = await readPage(page);
  record.steps.push({ id, key, keyPressedAt, requestedPauseBeforeMs: delay ?? 0, before, after, issues });
  check(record, `${id}.query`, '', after.query);
  if (focus !== undefined) check(record, `${id}.focus`, focus, after.focus.id);
  if (url !== undefined) check(record, `${id}.url`, url, after.url);
  if (note !== undefined) check(record, `${id}.note`, note, after.noteValue);
  if (result === '') check(record, `${id}.resultBeforeConfirmation`, '', after.result?.text ?? null);
  else if (result !== undefined) check(record, `${id}.visibleResult`, result, after.result?.visible ? after.result.text : null);
  return after;
}

async function runCase(browser, report, name, applyUrl, action) {
  const context = await browser.newContext({ viewport: { width: 1200, height: 800 } });
  const page = await context.newPage();
  const record = { name, documentResponses: [], pageErrors: [], assertions: [], steps: [] };
  report.cases.push(record);
  const responses = [];
  const group = path.join(rawDir, `${name}-trace.zip`);
  try {
    await context.tracing.start({ screenshots: true, snapshots: true, sources: false });
    page.on('pageerror', error => record.pageErrors.push(error.message));
    page.on('response', response => {
      if (response.request().resourceType() !== 'document') return;
      const observation = { url: response.url(), status: response.status(), contentType: response.headers()['content-type'] ?? null };
      record.documentResponses.push(observation);
      responses.push(response.body().then(body => {
        observation.sha256 = sha256(body);
        const name = path.basename(fileURLToPath(observation.url));
        observation.matchesCandidate = observation.sha256 === expectedHashes[name];
      }).catch(error => {
        observation.bodyReadError = error.message;
      }));
    });
    await page.goto(applyUrl, { waitUntil: 'load' });
    record.entryState = await readPage(page);
    check(record, 'initial-url', applyUrl, record.entryState.url);
    check(record, 'initial-query', '', record.entryState.query);
    await action(page, record);
    await Promise.all(responses);
  } catch (error) {
    record.executionError = error.stack;
  } finally {
    await context.tracing.stop({ path: group });
    await context.close();
  }
}

async function main() {
  assert(candidateDir && rawDir, 'Usage: node run-keyboard.cjs <candidate-directory> <raw-output-directory>');
  await mkdir(rawDir, { recursive: true });
  const applyUrl = pathToFileURL(path.join(candidateDir, 'apply.html')).href;
  const confirmUrl = pathToFileURL(path.join(candidateDir, 'confirm.html')).href;
  const report = {
    captureStartedAt: new Date().toISOString(),
    candidate: { directory: candidateDir, plannedSha256: expectedHashes, beforeSha256: await fingerprint() },
    environment: {
      os: os.version(),
      arch: process.arch,
      node: process.version,
      chromePath,
      headless,
      playwright: playwrightVersion,
      inputMethod: 'Playwright page.keyboard.press through Chromium DevTools Protocol',
      viewport: { width: 1200, height: 800 },
    },
    cases: [],
  };
  assert.deepEqual(report.candidate.beforeSha256, expectedHashes, 'Candidate is different from the frozen plan');
  let browser;
  try {
    browser = await chromium.launch({ executablePath: chromePath, headless });
    report.environment.chromeVersion = browser.version();
    const cdp = await browser.newBrowserCDPSession();
    report.environment.chromeProtocol = await cdp.send('Browser.getVersion');
    await cdp.detach();

    const enter = async (page, record, prefix) => {
      await press(page, record, `${prefix}-01`, 'Tab', { focus: 'next', url: applyUrl });
      await press(page, record, `${prefix}-02`, 'Enter', { url: confirmUrl });
      await press(page, record, `${prefix}-03`, 'Tab', { focus: 'note', url: confirmUrl, note: '' });
    };

    await runCase(browser, report, 'filled', applyUrl, async (page, record) => {
      await enter(page, record, 'F');
      await press(page, record, 'F-04', 'Tab', { focus: 'confirm', result: '' });
      await press(page, record, 'F-05', 'Shift+Tab', { focus: 'note' });
      const input = [['D', 170], ['e', 380], ['s', 1200], ['k', 260], ['7', 680]];
      let note = '';
      for (const [key, delay] of input) {
        note += key;
        await press(page, record, `F-06.${note.length}`, key, { focus: 'note', delay, note });
      }
      await press(page, record, 'F-07', 'Tab', { focus: 'confirm', note: 'Desk7' });
      await press(page, record, 'F-08', 'Enter', { focus: 'confirm', delay: 1600, note: 'Desk7', result: completedText });
      await page.screenshot({ path: path.join(rawDir, 'filled-result.png') });
      await press(page, record, 'F-09', 'Shift+Tab', { focus: 'note', result: completedText });
      await press(page, record, 'F-10', 'Tab', { focus: 'confirm', result: completedText });
    });

    await runCase(browser, report, 'blank', applyUrl, async (page, record) => {
      await enter(page, record, 'B');
      await press(page, record, 'B-04', 'Tab', { focus: 'confirm', note: '' });
      await press(page, record, 'B-05', 'Space', { focus: 'confirm', note: '', result: completedText });
      await page.screenshot({ path: path.join(rawDir, 'blank-result.png') });
    });

    await runCase(browser, report, 'link_exit', applyUrl, async (page, record) => {
      await press(page, record, 'L-01', 'Tab', { focus: 'next', url: applyUrl });
      const after = await press(page, record, 'L-02', 'Tab', { url: applyUrl });
      check(record, 'L-02.link-accepted-focus-exit', true, after.focus.id !== 'next');
    });
  } catch (error) {
    report.executionError = error.stack;
  } finally {
    if (browser) await browser.close();
    report.candidate.afterSha256 = await fingerprint();
    report.candidate.fileIdentityStable = Object.entries(report.candidate.afterSha256).every(([name, digest]) => digest === report.candidate.beforeSha256[name]);
    report.captureFinishedAt = new Date().toISOString();
    await writeFile(path.join(rawDir, 'observations.json'), JSON.stringify(report, null, 2) + '\n');
  }

  let checksPassed = !report.executionError && report.candidate.fileIdentityStable;
  for (const record of report.cases) {
    const failures = record.assertions.filter(check => !check.matches);
    const browserIssues = record.steps.flatMap(step => step.issues).concat(record.pageErrors);
    console.log(`${record.name}: ${record.steps.length} keyboard inputs, ${record.assertions.length - failures.length}/${record.assertions.length} observations matched`);
    if (record.executionError) console.error(record.executionError);
    for (const failure of failures) console.error(JSON.stringify(failure));
    for (const issue of browserIssues) console.error(issue);
    if (record.executionError || failures.length || browserIssues.length) checksPassed = false;
  }
  if (report.executionError) console.error(report.executionError);
  if (!checksPassed) process.exitCode = 1;
}

main().catch(error => {
  console.error(error.stack);
  process.exitCode = 1;
});
