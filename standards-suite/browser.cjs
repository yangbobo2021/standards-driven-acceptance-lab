const { writeFile } = require('node:fs/promises');
const { resolve } = require('node:path');

async function main() {
  const [playwrightPath, chromePath, base, archiveDigest, output] = process.argv.slice(2);
  const { chromium } = require(resolve(playwrightPath));
  const browser = await chromium.launch({executablePath: chromePath, headless: true});
  try {
    const page = await browser.newPage();
    const steps = [];

    async function capture(key) {
      const state = await page.evaluate(() => ({
        path: location.pathname,
        focus: document.activeElement?.id || document.activeElement?.tagName,
        outcome: document.querySelector('#outcome')?.textContent || null,
        checked: [...document.querySelectorAll('input[type=checkbox]')].filter(box => box.checked).map(box => box.id),
      }));
      steps.push({key, ...state});
    }

    async function press(key, path) {
      if (path) {
        await Promise.all([
          page.waitForURL(url => url.pathname === path),
          page.keyboard.press(key),
        ]);
      } else {
        await page.keyboard.press(key);
      }
      await capture(key);
    }

    await page.goto(base + '/');
    await capture('load');
    await press('Tab');
    await press('Tab');
    await press('Tab');
    await press('Enter', '/review');
    for (const key of ['Tab', 'Space', 'Tab', 'Space', 'Tab', 'Space', 'Space', 'Tab']) await press(key);
    await press('Shift+Tab');
    await press('Tab');
    await press('Enter', '/result');
    await press('Tab');
    await press('Tab');
    await press('Shift+Tab');
    await press('Tab');
    await press('Enter', '/review');
    for (let tab = 0; steps.at(-1).focus !== 'evaluate' && tab < 8; tab++) await press('Tab');
    if (steps.at(-1).focus !== 'evaluate') throw new Error(JSON.stringify(steps));
    await press('Enter', '/result');
    await press('Tab');
    await press('Enter', '/');
    await writeFile(output, JSON.stringify({
      candidate_sha256: archiveDigest, browser: 'Chrome', version: browser.version(), input: 'keyboard-only', steps,
    }, null, 2) + '\n', {flag: 'wx'});
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
