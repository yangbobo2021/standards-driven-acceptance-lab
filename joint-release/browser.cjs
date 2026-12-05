const { createHash } = require('node:crypto');
const { readFile, writeFile } = require('node:fs/promises');
const { resolve } = require('node:path');

const digest = (bytes) => createHash('sha256').update(bytes).digest('hex');

async function main() {
  const [playwrightPath, chromePath, site, archiveDigest, output] = process.argv.slice(2);
  if (!output) throw new Error('Supply Playwright, Chrome, site, ZIP digest and evidence directory.');
  const { chromium } = require(resolve(playwrightPath));
  const browser = await chromium.launch({executablePath: chromePath, headless: true});
  try {
    const page = await browser.newPage({acceptDownloads: true});
    const observations = [];
    const navigations = [];
    page.on('response', response => {
      if (response.request().resourceType() === 'document') {
        navigations.push(response.body().then(bytes => ({
          path: new URL(response.url()).pathname, status: response.status(), sha256: digest(bytes),
        })));
      }
    });

    async function capture(key) {
      const focus = await page.evaluate(() => document.activeElement?.id || document.activeElement?.tagName);
      observations.push({key, path: new URL(page.url()).pathname, focus});
    }
    async function press(key, navigation) {
      if (navigation) {
        await Promise.all([page.waitForURL(navigation), page.keyboard.press(key)]);
      } else {
        await page.keyboard.press(key);
      }
      await capture(key);
    }

    await page.goto(new URL('index.html', site).href);
    await capture('load');
    await press('Tab');
    await press('Tab');
    await press('Tab');
    await press('Enter', '**/guide.html');
    await press('Tab');
    await press('Tab');
    await press('Shift+Tab');
    const [download] = await Promise.all([page.waitForEvent('download'), page.keyboard.press('Enter')]);
    const path = resolve(output, 'downloaded.epub');
    await download.saveAs(path);
    await capture('Enter (download)');
    await press('Tab');
    await press('Enter', '**/index.html');
    await press('Tab');
    await press('Enter', '**/guide.html');
    const observed = {
      observer: 'Playwright keyboard-only run', browser: 'Chrome', version: browser.version(),
      deployment_zip_sha256: archiveDigest, navigations: await Promise.all(navigations), observations,
      download: {path: new URL(download.url()).pathname, filename: download.suggestedFilename(), sha256: digest(await readFile(path))},
    };
    await writeFile(resolve(output, 'browser.json'), JSON.stringify(observed, null, 2) + '\n', {flag: 'wx'});
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
