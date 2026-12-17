/**
 * QA · 方寸交大 local HTTP version (3D_Viewer/index.html)
 * Node static server rooted at 3D_Viewer/ → http://127.0.0.1:<port>/index.html
 * Checks lazy-loaded GLB + presets, all 9 presets, drag, R, Space, trees, console/network.
 * Run: cd 3D_Viewer && node qa/qa_sjtu_local.js
 */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const http = require('http');
const { chromium } = require('playwright-core');
const ROOT = path.resolve(__dirname, '..');
const SERVE_ROOT = ROOT;
const PRESETS = JSON.parse(fs.readFileSync(path.join(ROOT, 'presets.json'), 'utf8')).sjtu;
const VIEWPORT = { width: 1440, height: 900 };
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8', '.glb': 'model/gltf-binary' };

function findChrome() {
  const c = [];
  if (process.env.SDU_CHROME) c.push(process.env.SDU_CHROME);
  const cache = path.join(os.homedir(), 'Library/Caches/ms-playwright');
  try { fs.readdirSync(cache).filter((d) => d.startsWith('chromium-')).sort().reverse().forEach((d) => c.push(path.join(cache, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'))); } catch (e) { /* ignore */ }
  c.push('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
  try { c.push(chromium.executablePath()); } catch (e) { /* ignore */ }
  const found = c.find((p) => p && fs.existsSync(p));
  if (!found) throw new Error('No Chromium/Chrome executable found (set SDU_CHROME).');
  return found;
}
function startServer() {
  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      try {
        const u = new URL(req.url, 'http://127.0.0.1'); let rel = decodeURIComponent(u.pathname);
        const file = path.normalize(path.join(SERVE_ROOT, rel));
        if (!file.startsWith(SERVE_ROOT + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.writeHead(404); res.end('not found'); return; }
        const st = fs.statSync(file);
        res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream', 'Content-Length': st.size, 'Cache-Control': 'no-store' });
        fs.createReadStream(file).pipe(res);
      } catch (err) { res.writeHead(500); res.end(String(err)); }
    });
    server.on('error', reject); server.listen(0, '127.0.0.1', () => resolve(server));
  });
}
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const near = (a, b, eps = 0.05) => Math.abs(a - b) <= eps;

(async () => {
  const server = await startServer(); const origin = `http://127.0.0.1:${server.address().port}`; const url = `${origin}/index.html`;
  const res = { suite: 'sjtu-local-http', startedAt: new Date().toISOString(), url, viewport: VIEWPORT, browser: { executablePath: findChrome(), version: null }, steps: [], presets: [], consoleErrors: [], consoleWarnings: [], pageErrors: [], failedRequests: [], externalRequests: [], requests: [], screenshots: {}, passed: false };
  const failures = [];
  const check = (name, ok, detail) => { res.steps.push({ name, ok: !!ok, detail }); if (!ok) failures.push(name); console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : '  → ' + JSON.stringify(detail))); };
  let browser;
  try {
    browser = await chromium.launch({ executablePath: res.browser.executablePath, headless: true, args: ['--use-angle=metal', '--enable-webgl', '--ignore-gpu-blocklist', '--disable-gpu-sandbox'] });
    res.browser.version = browser.version();
    const page = await (await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 1 })).newPage();
    page.on('console', (m) => { const rec = { type: m.type(), text: m.text() }; if (rec.type === 'error') res.consoleErrors.push(rec); else if (rec.type === 'warning') res.consoleWarnings.push(rec); });
    page.on('pageerror', (e) => res.pageErrors.push(String(e)));
    page.on('request', (r) => { res.requests.push(r.url()); if (!r.url().startsWith(origin) && !r.url().startsWith('data:')) res.externalRequests.push(r.url()); });
    page.on('requestfailed', (r) => res.failedRequests.push({ url: r.url(), failure: r.failure() ? r.failure().errorText : null }));
    const st = () => page.evaluate(() => window.__SJTU_VIEWER__.getState());
    const tween = async () => { await page.waitForTimeout(95); await page.waitForFunction(() => !window.__SJTU_VIEWER__.getState().tweening, null, { timeout: 30000 }); await page.waitForTimeout(220); };
    const blur = () => page.evaluate(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
    const t0 = Date.now();
    await page.goto(url, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => window.__SJTU_VIEWER__ && window.__SJTU_VIEWER__.ready && document.body.dataset.ready === 'true' && document.getElementById('loading').classList.contains('is-hidden'), null, { timeout: 180000 });
    await page.waitForTimeout(820); res.initialLoadMs = Date.now() - t0;
    let s = await st();
    check('local HTTP version boots and reaches ready state', s.ready && !s.loading && s.presetId === 'p01', { ready: s.ready, presetId: s.presetId });
    check('GLB loaded over local HTTP only; stats match standalone (1,044,619 native → 617,065 rendered; 58 dup nodes removed)', s.stats.nativeTriangles === 1044619 && s.stats.removedDupNodes === 58 && s.stats.renderedTriangles === 617065 && s.stats.treeMeshes === 6 && s.stats.treeTriangles === 124108, s.stats);
    check('initial camera & FOV at p01', near(s.position[0], PRESETS[0].position[0], 0.01) && near(s.position[1], PRESETS[0].position[1], 0.01) && near(s.position[2], PRESETS[0].position[2], 0.01) && near(s.fov, PRESETS[0].fov, 0.01), { pos: s.position, fov: s.fov });
    await page.screenshot({ path: path.join(__dirname, 'qa_sjtu_local_panorama.png') }); res.screenshots.qa_sjtu_local_panorama = 'qa/qa_sjtu_local_panorama.png';
    for (let i = 0; i < PRESETS.length; i++) {
      const p = PRESETS[i]; await page.click(`.preset-btn[data-preset-id="${p.id}"]`); await tween();
      const cur = await st(); const active = await page.evaluate(() => document.querySelector('.preset-btn.is-active') ? document.querySelector('.preset-btn.is-active').dataset.presetId : null);
      const posOk = near(cur.position[0], p.position[0], 0.02) && near(cur.position[1], p.position[1], 0.02) && near(cur.position[2], p.position[2], 0.02) && near(cur.fov, p.fov, 0.02);
      res.presets.push({ id: p.id, label: p.label, active: active === p.id, position: cur.position, target: cur.target, fov: cur.fov, render: cur.render, posFovOk: posOk });
      check(`HTTP preset ${p.id} (${p.label}) → active chip, camera at preset position/FOV`, active === p.id && cur.presetId === p.id && posOk, { active, presetId: cur.presetId, posOk });
    }
    await blur(); await page.keyboard.press('r'); await tween(); s = await st();
    check('keyboard R reset returns to p01', s.presetId === 'p01' && near(s.position[0], PRESETS[0].position[0], 0.02), { presetId: s.presetId });
    const beforeDrag = await st();
    await page.mouse.move(820, 470); await page.mouse.down(); await page.mouse.move(960, 520, { steps: 18 }); await page.mouse.up(); await page.waitForTimeout(880);
    const afterDrag = await st();
    check('left-drag rotates around stable target; clears preset chip', dist(beforeDrag.position, afterDrag.position) > 1 && dist(beforeDrag.target, afterDrag.target) < 0.03 && afterDrag.presetId === null, { moved: dist(beforeDrag.position, afterDrag.position) });
    await page.mouse.move(820, 470); await page.mouse.wheel(0, -600); await page.waitForTimeout(720);
    const afterWheel = await st();
    check('wheel up zooms in', dist(afterWheel.position, afterWheel.target) < dist(afterDrag.position, afterDrag.target) - 0.5, { before: dist(afterDrag.position, afterDrag.target), after: dist(afterWheel.position, afterWheel.target) });
    const beforePan = await st();
    await page.keyboard.down('Shift'); await page.mouse.move(820, 470); await page.mouse.down(); await page.mouse.move(900, 512, { steps: 14 }); await page.mouse.up(); await page.keyboard.up('Shift'); await page.waitForTimeout(600);
    const afterPan = await st();
    check('Shift + left-drag pans the target', dist(beforePan.target, afterPan.target) > 0.15, { moved: dist(beforePan.target, afterPan.target) });
    await page.click('#btn-reset'); await tween();
    await blur(); const a0 = await st(); await page.keyboard.press('Space'); await page.waitForTimeout(1000); const a1 = await st();
    check('Space turns auto-rotate on and camera moves', a1.autoRotate === true && dist(a0.position, a1.position) > 0.3, { moved: dist(a0.position, a1.position), fps: a1.fps });
    await page.keyboard.press('Space'); await page.waitForTimeout(2100); const a2 = await st();
    check('Space again stops auto-rotate', a2.autoRotate === false);
    await page.click('#btn-reset'); await tween(); await page.waitForTimeout(250); const tOn = await st();
    await page.click('label.veg-row'); await page.waitForTimeout(500); const tOff = await st();
    check('tree toggle hides the 6 merged tree meshes (−124,108 tris) and restores', tOff.trees === false && tOn.render.triangles - tOff.render.triangles > 100000, { on: tOn.render.triangles, off: tOff.render.triangles });
    await page.click('label.veg-row'); await page.waitForTimeout(300);
    check('zero console errors', res.consoleErrors.length === 0, res.consoleErrors);
    check('zero page errors', res.pageErrors.length === 0, res.pageErrors);
    check('zero console warnings', res.consoleWarnings.length === 0, res.consoleWarnings);
    check('zero failed requests', res.failedRequests.length === 0, res.failedRequests);
    check('zero external requests; every asset came from the local HTTP server', res.externalRequests.length === 0 && res.requests.every((u) => u.startsWith(origin)), { external: res.externalRequests });
    res.requests = Array.from(new Set(res.requests)).map((u) => u.replace(origin, ''));
    check('local asset set is lean: html, css, app, three, addons, presets.json, GLB', res.requests.length <= 10 && res.requests.some((u) => u.endsWith('SJTU_Minhang_Campus_Diorama.glb')) && res.requests.some((u) => u.endsWith('/presets.json')), res.requests);
  } catch (err) {
    failures.push('exception: ' + (err && err.stack ? err.stack : String(err))); res.error = err && err.stack ? err.stack : String(err); console.error('EXCEPTION', err);
  } finally {
    res.finishedAt = new Date().toISOString(); res.passed = failures.length === 0; res.failedSteps = failures;
    res.summary = { steps: res.steps.length, passedSteps: res.steps.filter((x) => x.ok).length, failedSteps: failures.length, consoleErrors: res.consoleErrors.length, pageErrors: res.pageErrors.length, consoleWarnings: res.consoleWarnings.length };
    fs.writeFileSync(path.join(__dirname, 'qa_sjtu_local_result.json'), JSON.stringify(res, null, 2) + '\n');
    console.log('RESULT', JSON.stringify(res.summary), '→ qa_sjtu_local_result.json');
    if (browser) await browser.close().catch(() => {});
    await new Promise((r) => server.close(r)); process.exit(failures.length ? 1 : 0);
  }
})();
