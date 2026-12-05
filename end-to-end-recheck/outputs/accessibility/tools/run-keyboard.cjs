const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const { pathToFileURL } = require('node:url');
const { setTimeout: wait } = require('node:timers/promises');

const packagePath = process.env.BOOKING_PLAYWRIGHT_CORE ??
  '/Users/boboyang/.agents/skills/spex-playbook/node_modules/playwright-core';
const chromePath = process.env.BOOKING_CHROME ??
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const { chromium } = require(packagePath);
const packageVersion = require(path.join(packagePath, 'package.json')).version;
const root = path.resolve(__dirname, '..');
const input = path.resolve(process.env.BOOKING_INPUT ?? path.join(root, '../input'));
const runId = process.argv[2];
if (!runId || !/^[a-zA-Z0-9_-]+$/.test(runId)) throw new Error('Supply a unique run ID');
const output = path.resolve(process.env.BOOKING_EVIDENCE_DIR ?? path.join(root, 'evidence'), runId);
fs.mkdirSync(output, { recursive: false });
const log = path.join(output, 'trace.jsonl');
const files = ['PROJECT.md', 'apply.html', 'confirm.html'];
const freezePath = path.join(root, 'review/freeze.json');
const hash = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hashes = dir => Object.fromEntries(files.map(name => [name, hash(path.join(dir, name))]));
const freeze = JSON.parse(fs.readFileSync(freezePath));
const applyURL = pathToFileURL(path.join(input, 'apply.html')).href;
const confirmURL = pathToFileURL(path.join(input, 'confirm.html')).href;
const startedAt = new Date().toISOString();
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'booking-chrome-'));
const failures = [];
const browserErrors = [];
const records = [];
let context;
let recording = false;
const receipt = {
  runId, startedAt, executor: 'Codex /root/recheck_keyboard', mode: 'headless',
  os: { platform: os.platform(), release: os.release(), arch: os.arch() },
  node: process.version, packagePath, packageVersion, chromePath, profile,
  candidateRoot: input, applyURL, expectedDestination: confirmURL,
  candidateBefore: hashes(input), freezeSha256: hash(freezePath),
  expectedFrozenCandidate: freeze.candidate,
  inputs: ['Tab', 'Shift+Tab', 'Enter', 'Space', 'b', 'o', 'k', 'n', 'Backspace'],
  outputs: ['trace.jsonl', 'playwright-trace.zip', 'filled.png', 'skip.png']
};

function record(data, assertions) {
  const entry = { at: new Date().toISOString(), ...data, assertions };
  records.push(entry);
  fs.appendFileSync(log, JSON.stringify(entry) + '\n');
  for (const [assertion, OK] of Object.entries(assertions)) {
    if (!OK) failures.push({ id: data.id, assertion });
  }
}

function installObserver() {
  const entries = [];
  window.__bookingObservations = entries;
  for (const name of ['keydown', 'keyup', 'focusin', 'focusout', 'click']) {
    document.addEventListener(name, event => entries.push({
      at: performance.now(), type: name, key: event.key,
      shift: event.shiftKey, isTrusted: event.isTrusted,
      target: event.target?.id || event.target?.nodeName,
      relatedTarget: event.relatedTarget?.id || event.relatedTarget?.nodeName
    }), { capture: true, passive: true });
  }
}

async function snapshot(page) {
  return page.evaluate(() => {
    const outcome = document.querySelector('#outcome');
    const box = outcome?.getBoundingClientRect();
    return {
      url: location.href, search: location.search, fragment: location.hash,
      title: document.title, heading: document.querySelector('h1')?.textContent ?? null,
      focus: document.activeElement?.id || document.activeElement?.nodeName || null,
      documentHasFocus: document.hasFocus(),
      controls: Array.from(document.querySelectorAll('a[href], input, button'), el => ({
        name: el.id, tag: el.tagName, tabIndex: el.tabIndex, disabled: Boolean(el.disabled)
      })),
      nextHref: document.querySelector('#next')?.href ?? null,
      note: document.querySelector('#note')?.value ?? null,
      outcome: outcome?.textContent ?? null,
      outcomeVisible: Boolean(outcome && outcome.textContent.trim() && box.width && box.height &&
        getComputedStyle(outcome).visibility === 'visible'),
      outcomeLive: outcome?.getAttribute('aria-live') ?? null,
      events: window.__bookingObservations.slice()
    };
  });
}

const noQuery = state => state.search === '' && state.fragment === '' &&
  [applyURL, confirmURL].includes(state.url);
const stateAssertions = (state, expected) =>
  Object.fromEntries(Object.entries(expected).map(([key, value]) => [key, state[key] === value]));
const confirmed = value => ({ focus: 'confirm', note: value, outcome: 'Reservation confirmed', outcomeVisible: true });
const emptyResult = { outcome: '', outcomeVisible: false };

async function press(page, id, key, expected, navigate = false) {
  const before = await snapshot(page);
  let after;
  let error;
  try {
    if (navigate) {
      const dest = page.waitForURL(confirmURL, { waitUntil: 'load', timeout: 4000 });
      const [destination, keyboard] = await Promise.allSettled([dest, page.keyboard.press(key)]);
      if (destination.status === 'rejected') error = String(destination.reason);
      if (keyboard.status === 'rejected') error = String(keyboard.reason);
    } else {
      await page.keyboard.press(key);
    }
    after = await snapshot(page);
  } catch (exception) {
    error = String(exception);
  }
  const { events: previous, ...prior } = before;
  const { events: observed = [], ...current } = after ?? {};
  const events = prior.url === current.url ? observed.slice(previous.length) : observed;
  const rawKey = key === 'Space' ? ' ' : key.split('+').at(-1);
  const assertions = {
    actionCompleted: !error, beforeInScope: noQuery(prior), afterInScope: noQuery(current),
    ...stateAssertions(current, typeof expected === 'function' ? {} : expected)
  };
  if (typeof expected === 'function') assertions.expectedState = expected(current);
  if (!navigate) assertions.trustedKeydown = events.some(event =>
    event.type === 'keydown' && event.key === rawKey && event.isTrusted &&
    (key !== 'Shift+Tab' || event.shift));
  if (navigate) assertions.activatedFocusedLink = prior.focus === 'next' && prior.url === applyURL &&
    current.url === confirmURL && current.outcomeLive === 'polite';
  record({ id, action: key, before: prior, after: current, events, error }, assertions);
  return current;
}

async function start(page, suffix) {
  await page.goto(applyURL, { waitUntil: 'load' });
  const { events, ...after } = await snapshot(page);
  record({ id: 'N' + suffix + '-00', action: 'Open prescribed entry via Playwright', after, events }, {
    inScope: noQuery(after), startsAtApply: after.url === applyURL,
    nextHref: after.nextHref === confirmURL, linkOnly: after.controls.map(x => x.name).join() === 'next'
  });
  await press(page, 'N' + suffix + '-01', 'Tab', { focus: 'next' });
  if (suffix === 'F') {
    await press(page, 'NF-02', 'Tab', { focus: 'BODY', documentHasFocus: false });
    await press(page, 'NF-03', 'Tab', { focus: 'next' });
  }
  const arrival = await press(page, 'N' + suffix + '-04', 'Enter', { url: confirmURL, ...emptyResult }, true);
  if (arrival.url !== confirmURL) throw new Error('Confirmation page not reached via link: ' + suffix);
  record({ id: 'N' + suffix + '-05', action: 'Observe confirmation inventory', after: arrival }, {
    confirmationControls: arrival.controls.map(x => x.name).join() === 'note,confirm',
    enabled: arrival.controls.every(x => !x.disabled), noPreexistingNote: arrival.note === ''
  });
}

async function fill(page) {
  await start(page, 'F');
  await press(page, 'F-01', 'Tab', { focus: 'note', note: '' });
  let typed = '';
  for (const [index, key] of [...'bookn'].entries()) {
    typed += key;
    await press(page, 'F-02-' + (index + 1), key, { focus: 'note', note: typed });
  }
  await press(page, 'F-03', 'Backspace', { focus: 'note', note: 'book' });
  const waitStart = performance.now();
  await wait(1300);
  const milliseconds = Math.round(performance.now() - waitStart);
  record({ id: 'F-04', action: 'Wait before leaving the edited note', milliseconds }, { waited: milliseconds >= 1250 });
  await press(page, 'F-05', 'Tab', { focus: 'confirm', note: 'book', ...emptyResult });
  await press(page, 'F-06', 'Shift+Tab', { focus: 'note', note: 'book' });
  await press(page, 'F-07', 'Tab', { focus: 'confirm', note: 'book', ...emptyResult });
  await press(page, 'F-08', 'Enter', confirmed('book'));
  await page.screenshot({ path: path.join(output, 'filled.png') });
  await press(page, 'F-09', 'Shift+Tab', { ...confirmed('book'), focus: 'note' });
  await press(page, 'F-10', 'Tab', confirmed('book'));
}

async function skip(page) {
  await start(page, 'S');
  await press(page, 'S-01', 'Tab', { focus: 'note', note: '' });
  const outsideNote = await press(page, 'S-02', 'Shift+Tab', state =>
    state.note === '' && (state.focus === 'confirm' || (state.focus === 'BODY' && !state.documentHasFocus)));
  await press(page, 'S-03', outsideNote.focus === 'confirm' ? 'Shift+Tab' : 'Tab', { focus: 'note', note: '' });
  await press(page, 'S-04', 'Tab', { focus: 'confirm', note: '', ...emptyResult });
  await press(page, 'S-05', 'Shift+Tab', { focus: 'note', note: '' });
  await press(page, 'S-06', 'Tab', { focus: 'confirm', note: '', ...emptyResult });
  await press(page, 'S-07', 'Space', confirmed(''));
  await page.screenshot({ path: path.join(output, 'skip.png') });
  await press(page, 'S-08', 'Shift+Tab', { ...confirmed(''), focus: 'note' });
  await press(page, 'S-09', 'Tab', confirmed(''));
}

async function main() {
  try {
    record({ id: 'BIND-PRE', action: 'Bind candidate to frozen inputs', actual: receipt.candidateBefore },
      Object.fromEntries(files.map(name => [name, receipt.candidateBefore[name] === freeze.candidate[name]])));
    if (failures.length) throw new Error('The selected input differs from the frozen candidate');
    context = await chromium.launchPersistentContext(profile, {
      executablePath: chromePath,
      headless: true,
      viewport: { width: 1100, height: 760 },
      args: ['--disable-background-networking']
    });
    // The Playwright trace retains the instrument, browser snapshots, and action chronology.
    await context.tracing.start({ screenshots: true, snapshots: true, sources: true });
    recording = true;
    await context.addInitScript(installObserver);
    const defaultPage = context.pages()[0];
    const session = await context.newCDPSession(defaultPage);
    receipt.chrome = await session.send('Browser.getVersion');
    await session.detach();
    record({ id: 'BROWSER', action: 'Read installed Chrome version via CDP', result: receipt.chrome }, {
      matchesFrozenChrome: receipt.chrome.product === 'Chrome/158.0.8127.108'
    });
    await defaultPage.close();
    for (const test of [fill, skip]) {
      const page = await context.newPage();
      page.on('pageerror', error => browserErrors.push(String(error)));
      try {
        await test(page);
      } catch (error) {
        record({ id: 'ERROR-' + test.name, action: 'Browser execution error', error: String(error) }, { completed: false });
      }
      await page.close();
    }
  } catch (error) {
    record({ id: 'RUN-ERROR', action: 'Runner error', error: String(error) }, { completed: false });
  } finally {
    if (context) {
      try {
        if (recording) await context.tracing.stop({ path: path.join(output, 'playwright-trace.zip') });
      } catch (error) {
        record({ id: 'TRACE-ERROR', action: 'Browser trace write error', error: String(error) }, { saved: false });
      }
      await context.close();
    }
    receipt.candidateAfter = hashes(input);
    record({ id: 'BIND-POST', action: 'Recheck original files and browser script errors', actual: receipt.candidateAfter, browserErrors }, {
      unchanged: files.every(name => receipt.candidateAfter[name] === receipt.candidateBefore[name]),
      noPageErrors: browserErrors.length === 0
    });
    fs.rmSync(profile, { recursive: true, force: true });
    receipt.finishedAt = new Date().toISOString();
    receipt.recordCount = records.length;
    receipt.failedAssertions = failures;
    receipt.outputSha256 = Object.fromEntries(receipt.outputs
      .filter(name => fs.existsSync(path.join(output, name)))
      .map(name => [name, hash(path.join(output, name))]));
    fs.writeFileSync(path.join(output, 'run.json'), JSON.stringify(receipt, null, 2) + '\n');
    console.log(JSON.stringify({ runId, recordCount: records.length, failures, chrome: receipt.chrome?.product }));
    if (failures.length) process.exitCode = 1;
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
