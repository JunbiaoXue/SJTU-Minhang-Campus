const { chromium } = require('playwright-core');
const { pathToFileURL } = require('node:url');
const fs = require('node:fs');
const assert = require('node:assert/strict');

async function main() {
  const file = fs.readdirSync('.').find(name => name.endsWith('_3D_Viewer.html'));
  const sdu = file.startsWith('SDU');
  const browser = await chromium.launch({
    executablePath: process.env.CHROME || chromium.executablePath(),
    args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  });
  try {
    for (const url of ['http://127.0.0.1:8173/', pathToFileURL(file).href]) {
      const page = await browser.newPage({ viewport: {width: 1024, height: 700} });
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      page.on('console', msg => console.log(msg.text().slice(0, 250)));
      page.on('request', req => {
        if (url.startsWith('file:') && /^https?:/.test(req.url())) errors.push(req.url());
      });
      await page.goto(url, {timeout: 90000});
      for (const campus of sdu ? ['qingdao', 'jinan'] : ['sjtu']) {
        if (campus === 'jinan') await page.keyboard.press('2');
        await page.waitForFunction(name => {
          const v = window.__SDU_VIEWER__ || window.__SJTU_VIEWER__;
          return v?.ready && (v.campus || 'sjtu') === name && v.getState().render?.triangles > 1000;
        }, campus, {timeout: 90000});
        console.log(url, campus, 'rendered');
      }
      await page.getByTitle('使用帮助').click();
      assert(await page.locator('#help-dialog').isVisible());
      await page.keyboard.press('Escape');
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
main().catch(e => { console.error(e); process.exitCode = 1; });
