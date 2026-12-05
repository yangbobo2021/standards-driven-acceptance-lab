const { createHash } = require('node:crypto');
const { mkdir, readFile, writeFile } = require('node:fs/promises');
const { join, resolve } = require('node:path');
const { pathToFileURL } = require('node:url');

async function run() {
  const [modulePath, executablePath, output] = process.argv.slice(2);
  if (!modulePath || !executablePath || !output) throw new Error('Usage: run.cjs PLAYWRIGHT_CORE CHROME OUTPUT');
  const { chromium } = require(resolve(modulePath));
  const browser = await chromium.launch({executablePath, headless: true});
  try {
    await mkdir(output, {recursive: true});
    const sourceDigests = {};
    for (const file of ['apply.html', 'confirm.html']) {
      sourceDigests[file] = createHash('sha256').update(await readFile(join(__dirname, file))).digest('hex');
    }
    for (const variant of ['working', 'trap']) {
      const page = await browser.newPage();
      const startURL = pathToFileURL(join(__dirname, 'apply.html'));
      if (variant === 'trap') startURL.searchParams.set('trap', '1');
      await page.goto(startURL.href);
      const steps = [];
      async function capture(key) {
        const path = new URL(page.url()).pathname.split('/').pop();
        const active = await page.evaluate(() => document.activeElement?.id || document.activeElement?.tagName);
        const status = await page.locator('#outcome').count() ? await page.locator('#outcome').textContent() : null;
        const note = await page.locator('#note').count() ? await page.locator('#note').inputValue() : null;
        steps.push({key, page: path, focus: active, status, note});
      }
      async function press(key) {
        await page.keyboard.press(key);
        await capture(key);
      }
      await capture('load');
      await press('Tab');
      await Promise.all([page.waitForURL(/confirm\.html/), page.keyboard.press('Enter')]);
      await capture('Enter');
      await press('Tab');
      await press('a');
      await press('Tab');
      if (steps.at(-1).focus === 'confirm') {
        await press('Enter');
        await press('Tab');
      } else {
        for (const key of ['Shift+Tab', 'Escape', 'ArrowDown', 'Tab']) await press(key);
      }
      const record = {variant, browser: 'Chrome', version: browser.version(), input: 'keyboard-only', sourceDigests, steps};
      await writeFile(join(output, variant + '.json'), JSON.stringify(record, null, 2) + '\n', {flag: 'wx'});
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
