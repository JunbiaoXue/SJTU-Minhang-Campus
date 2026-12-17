/**
 * QA · 方寸交大 standalone single-file viewer (file://)
 * Drives SJTU_Minhang_Campus_3D_Viewer.html through Playwright Chromium:
 * load, all 9 presets, drag/zoom/pan, R/Space, tree toggle, focus, help/perf,
 * console/page errors and network hygiene. Writes qa_sjtu_standalone_result.json.
 *
 * Run: cd 3D_Viewer && node qa/qa_sjtu_standalone.js
 */
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');
const { chromium } = require('playwright-core');
const ROOT = path.resolve(__dirname, '..');
const HTML = path.resolve(ROOT, '..', 'SJTU_Minhang_Campus_3D_Viewer.html');
const PRESETS = JSON.parse(fs.readFileSync(path.join(ROOT, 'presets.json'), 'utf8')).sjtu;
const VIEWPORT = { width: 1440, height: 900 };

function findChrome() {
  const c = [];
  if (process.env.SDU_CHROME) c.push(process.env.SDU_CHROME);
  const cache = path.join(os.homedir(), 'Library/Caches/ms-playwright');
  try {
    fs.readdirSync(cache).filter((d) => d.startsWith('chromium-')).sort().reverse().forEach((d) => c.push(path.join(cache, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')));
  } catch (e) { /* ignore */ }
  c.push('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
  try { c.push(chromium.executablePath()); } catch (e) { /* ignore */ }
  const found = c.find((p) => p && fs.existsSync(p));
  if (!found) throw new Error('No Chromium/Chrome executable found (set SDU_CHROME).');
  return found;
}
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const near = (a, b, eps = 0.05) => Math.abs(a - b) <= eps;

(async () => {
  const url = pathToFileURL(HTML).href;
  const res = {
    suite: 'sjtu-standalone-file', startedAt: new Date().toISOString(), url, viewport: VIEWPORT,
    fileBytes: fs.statSync(HTML).size, browser: { executablePath: findChrome(), version: null },
    steps: [], presets: [], screenshots: {}, consoleErrors: [], consoleWarnings: [], consoleInfo: [],
    pageErrors: [], failedRequests: [], externalRequests: [], requests: [], passed: false,
  };
  const failures = [];
  const check = (name, ok, detail) => { res.steps.push({ name, ok: !!ok, detail }); if (!ok) failures.push(name); console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : '  → ' + JSON.stringify(detail))); };
  let browser;
  try {
    browser = await chromium.launch({ executablePath: res.browser.executablePath, headless: true, args: ['--use-angle=metal', '--enable-webgl', '--ignore-gpu-blocklist', '--disable-gpu-sandbox'] });
    res.browser.version = browser.version();
    const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 1 });
    const page = await context.newPage();
    page.on('console', (m) => { const rec = { type: m.type(), text: m.text() }; if (rec.type === 'error') res.consoleErrors.push(rec); else if (rec.type === 'warning') res.consoleWarnings.push(rec); else res.consoleInfo.push(rec); });
    page.on('pageerror', (e) => res.pageErrors.push(String(e)));
    page.on('request', (r) => { res.requests.push(r.url()); if (!r.url().startsWith('file://')) res.externalRequests.push(r.url()); });
    page.on('requestfailed', (r) => res.failedRequests.push({ url: r.url(), failure: r.failure() ? r.failure().errorText : null }));

    const st = () => page.evaluate(() => window.__SJTU_VIEWER__.getState());
    const blur = () => page.evaluate(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
    const tween = async () => { await page.waitForTimeout(95); await page.waitForFunction(() => !window.__SJTU_VIEWER__.getState().tweening, null, { timeout: 30000 }); await page.waitForTimeout(230); };
    const toastGone = async () => { await page.waitForFunction(() => !document.getElementById('toast').classList.contains('is-visible'), null, { timeout: 7000 }).catch(() => {}); await page.waitForTimeout(110); };
    const t0 = Date.now();
    await page.goto(url, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => window.__SJTU_VIEWER__ && window.__SJTU_VIEWER__.ready && document.body.dataset.ready === 'true' && document.getElementById('loading').classList.contains('is-hidden'), null, { timeout: 180000 });
    await page.waitForTimeout(820);
    res.initialLoadMs = Date.now() - t0;

    let s = await st();
    const env = await page.evaluate(() => ({ protocol: location.protocol, href: location.href, title: document.title, embedded: document.querySelectorAll('script[type="application/octet-stream"]').length, text: document.body.innerText, canvas: { x: scene.getBoundingClientRect().x, y: scene.getBoundingClientRect().y, w: scene.getBoundingClientRect().width, h: scene.getBoundingClientRect().height, bw: scene.width, bh: scene.height }, overflow: Array.from(document.querySelectorAll('.brand, .brand-primary, .brand-secondary, .campus-plaque, .plaque-main, .deck-title, .deck-place, .deck-meta, .ctl-btn, .veg-row, .hint-pill, .stat-pill, .preset-btn, .icon-btn')).filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => ({ cls: el.className, sw: el.scrollWidth, cw: el.clientWidth, text: el.textContent.trim().slice(0, 30) })) }));
    check('opened via file:// with no server', env.protocol === 'file:' && env.href === url, { protocol: env.protocol });
    check('boots to ready from embedded model data; base64 node consumed & removed', s.ready && !s.loading && env.embedded === 0, { ready: s.ready, embedded: env.embedded });
    check('canvas fills 1440×900 viewport', env.canvas.x === 0 && env.canvas.y === 0 && env.canvas.w === 1440 && env.canvas.h === 900 && env.canvas.bw === 1440 && env.canvas.bh === 900, env.canvas);
    check('title + SJTU-only branding, no SDU wording in visible text', env.title.includes('方寸交大') && env.title.includes('上海交通大学') && env.text.includes('方寸交大') && env.text.includes('A CAMPUS IN MINIATURE') && env.text.includes('上海交通大学') && env.text.includes('微缩立体沙盘') && env.text.includes('非测绘') && !/山东大学|山大|SDU|青岛校区|济南中心/.test(env.text) && !/山东大学|SDU/.test(env.title), { title: env.title });
    check('no horizontal text overflow in top bar / deck / footer at 1440×900', env.overflow.length === 0, env.overflow);
    check('9 presets rendered, first active = 方寸全景 · 展台与校园', (await page.locator('.preset-btn').count()) === 9 && s.presetId === 'p01' && (await page.locator('.preset-btn.is-active .preset-label').innerText()) === '方寸全景 · 展台与校园' && (await page.locator('#preset-count').innerText()) === '9 景');
    check('defaults: auto-rotate off, trees on', s.autoRotate === false && s.trees === true);
    const st0 = s.stats;
    check('GLB stats: native 1,044,619 tris · 771 nodes / 764 meshes / 69 mats / 0 images', st0.nativeTriangles === 1044619 && st0.nodes === 771 && st0.meshes === 764 && st0.materials === 69 && st0.images === 0, st0);
    check('duplicate GN Instance children identified & removed (58 nodes, 427,552 tris); rendered 617,065', st0.removedDupNodes === 58 && st0.removedDupTriangles === 427552 && st0.renderedTriangles === 617065 && st0.staticTriangles === 492957, st0);
    check('tree layer = 6 merged meshes, 124,108 tris; studio floor hidden & replaced', st0.treeMeshes === 6 && st0.treeTriangles === 124108 && st0.hiddenStudioFloor === true, st0);
    check('rendered frame triangles match the deduplicated geometry (≈617,067 incl. floor trim)', Math.abs(s.render.triangles - 617067) < 12 && s.render.calls > 500, s.render);
    check('initial p01 camera position & FOV match presets.json', near(s.position[0], PRESETS[0].position[0], 0.01) && near(s.position[1], PRESETS[0].position[1], 0.01) && near(s.position[2], PRESETS[0].position[2], 0.01) && near(s.fov, PRESETS[0].fov, 0.01), { pos: s.position, fov: s.fov });
    await page.screenshot({ path: path.join(__dirname, 'qa_sjtu_panorama.png') });
    res.screenshots.qa_sjtu_panorama = 'qa/qa_sjtu_panorama.png';

    // ── all 9 presets via real clicks ─────────────────────────────
    for (let i = 0; i < PRESETS.length; i++) {
      const p = PRESETS[i];
      if (i === 0) { await page.click(`.preset-btn[data-preset-id="${p.id}"]`); await tween(); }
      else { await page.click(`.preset-btn[data-preset-id="${p.id}"]`); await tween(); }
      const cur = await st();
      const dom = await page.evaluate(() => ({ active: document.querySelector('.preset-btn.is-active') ? document.querySelector('.preset-btn.is-active').dataset.presetId : null, count: document.getElementById('preset-count').textContent }));
      const posOk = near(cur.position[0], p.position[0], 0.02) && near(cur.position[1], p.position[1], 0.02) && near(cur.position[2], p.position[2], 0.02);
      const fovOk = near(cur.fov, p.fov, 0.02);
      const ray = p.target.map((v, k) => v - p.position[k]); const vec = cur.target.map((v, k) => v - cur.position[k]);
      const cos = ray.reduce((a, v, k) => a + v * vec[k], 0) / (Math.hypot(...ray) * Math.hypot(...vec));
      const shot = path.join(__dirname, 'presets', `sjtu_${p.id}.png`);
      await page.screenshot({ path: shot });
      res.presets.push({ id: p.id, label: p.label, sourceName: p.name, active: dom.active === p.id, position: cur.position, target: cur.target, fov: cur.fov, preset: { position: p.position, target: p.target, fov: p.fov }, checks: { positionMatches: posOk, fovMatches: fovOk, targetOnOriginalRay: cos > 0.99999, targetDist: Math.hypot(...vec), rawDist: Math.hypot(...ray) }, render: cur.render, screenshot: path.relative(ROOT, shot) });
      check(`preset ${p.id} (${p.label}) click → active chip, camera at preset position/FOV, target on original ray`, dom.active === p.id && cur.presetId === p.id && !cur.tweening && posOk && fovOk && cos > 0.99999, { active: dom.active, presetId: cur.presetId, posOk, fovOk, cos });
    }
    for (const [id, name] of [['p02', 'qa_sjtu_eastgate.png'], ['p03', 'qa_sjtu_library.png'], ['p05', 'qa_sjtu_lake.png']]) fs.copyFileSync(path.join(__dirname, 'presets', `sjtu_${id}.png`), path.join(__dirname, name));
    res.screenshots.qa_sjtu_eastgate = 'qa/qa_sjtu_eastgate.png'; res.screenshots.qa_sjtu_library = 'qa/qa_sjtu_library.png'; res.screenshots.qa_sjtu_lake = 'qa/qa_sjtu_lake.png';

    // ── keyboard R reset ─────────────────────────────────────────
    await blur(); await page.keyboard.press('r'); await tween();
    s = await st(); let active = await page.evaluate(() => document.querySelector('.preset-btn.is-active') ? document.querySelector('.preset-btn.is-active').dataset.presetId : null);
    check('keyboard R resets to p01 (方寸全景), chip highlighted', s.presetId === 'p01' && active === 'p01' && near(s.position[0], PRESETS[0].position[0], 0.02) && near(s.position[1], PRESETS[0].position[1], 0.02) && near(s.position[2], PRESETS[0].position[2], 0.02), { presetId: s.presetId, pos: s.position });

    // ── left drag rotate ─────────────────────────────────────────
    let before = await st();
    await page.mouse.move(820, 470); await page.mouse.down(); await page.mouse.move(960, 520, { steps: 18 }); await page.mouse.up();
    await page.waitForTimeout(900); let after = await st();
    res.drag = { before: before.position, after: after.position, targetDrift: dist(before.target, after.target) };
    check('left-drag rotates camera around a stable orbit target; free view clears chip', dist(before.position, after.position) > 1 && dist(before.target, after.target) < 0.03 && after.presetId === null && (await page.locator('#preset-count').innerText()) === '自由视角', res.drag);

    // ── wheel zoom ───────────────────────────────────────────────
    before = await st(); await page.mouse.move(820, 470); await page.mouse.wheel(0, -600); await page.waitForTimeout(750); after = await st();
    const dBefore = dist(before.position, before.target), dAfter = dist(after.position, after.target);
    res.wheel = { dBefore, dAfter };
    check('wheel up zooms in (camera–target distance shrinks)', dAfter < dBefore - 0.5, res.wheel);

    // ── Shift + left drag pans; right-drag pans ───────────────────
    before = await st();
    await page.keyboard.down('Shift'); await page.mouse.move(820, 470); await page.mouse.down(); await page.mouse.move(900, 512, { steps: 14 }); await page.mouse.up(); await page.keyboard.up('Shift');
    await page.waitForTimeout(620); after = await st();
    res.shiftPan = { targetBefore: before.target, targetAfter: after.target, moved: dist(before.target, after.target) };
    check('Shift + left-drag pans the orbit target', dist(before.target, after.target) > 0.15, res.shiftPan);
    before = await st();
    await page.mouse.move(830, 480); await page.mouse.down({ button: 'right' }); await page.mouse.move(890, 460, { steps: 12 }); await page.mouse.up({ button: 'right' });
    await page.waitForTimeout(620); after = await st();
    res.rightPan = { targetBefore: before.target, targetAfter: after.target, moved: dist(before.target, after.target) };
    check('right-drag pans the orbit target', dist(before.target, after.target) > 0.15, res.rightPan);

    // ── reset button ─────────────────────────────────────────────
    await page.click('#btn-reset'); await tween(); s = await st();
    check('「重置视角」 button returns to p01', s.presetId === 'p01' && near(s.position[2], PRESETS[0].position[2], 0.02), { presetId: s.presetId, pos: s.position });

    // ── auto-rotate on/off via Space ──────────────────────────────
    await blur(); before = await st(); await page.keyboard.press('Space'); await page.waitForTimeout(1000); after = await st();
    const aui = await page.evaluate(() => ({ pressed: document.getElementById('btn-autorotate').getAttribute('aria-pressed'), toast: document.getElementById('toast').classList.contains('is-visible'), text: document.getElementById('toast').textContent }));
    res.autoOn = { moved: dist(before.position, after.position), fps: after.fps, ui: aui };
    check('Space turns auto-rotate on, camera orbits, button aria-pressed=true + toast', after.autoRotate === true && dist(before.position, after.position) > 0.3 && aui.pressed === 'true' && aui.toast, res.autoOn);
    check('auto-rotate fps sampled (usable headless speed)', typeof after.fps === 'number' && after.fps > 5, { fps: after.fps });
    await page.keyboard.press('Space'); await page.waitForTimeout(1900); const off1 = await st(); await page.waitForTimeout(500); const off2 = await st();
    const pressedOff = await page.evaluate(() => document.getElementById('btn-autorotate').getAttribute('aria-pressed'));
    res.autoOff = { settleDrift: dist(off1.position, off2.position), pressed: pressedOff };
    check('second Space stops auto-rotate; damping settles; aria-pressed=false', off2.autoRotate === false && pressedOff === 'false' && dist(off1.position, off2.position) < 0.08, res.autoOff);
    await toastGone();

    // ── tree toggle ──────────────────────────────────────────────
    await page.click('#btn-reset'); await tween(); await page.waitForTimeout(300); const onS = await st();
    await page.click('label.veg-row'); await page.waitForTimeout(520); const offS = await st();
    const tdom = await page.evaluate(() => ({ checked: document.getElementById('toggle-veg').checked, state: document.getElementById('veg-state').textContent, toast: document.getElementById('toast').textContent }));
    res.trees = { on: { render: onS.render, stats: onS.stats }, off: { render: offS.render, stats: offS.stats }, dom: tdom };
    check('clicking 树木 hides 6 merged tree meshes (state=false, checkbox unchecked, label 隐藏, toast)', offS.trees === false && tdom.checked === false && tdom.state === '隐藏' && tdom.toast.includes('树木已隐藏'), { trees: offS.trees, dom: tdom });
    check('hiding trees drops rendered triangles by ≈124K', onS.render.triangles - offS.render.triangles > 100000 && onS.render.triangles - offS.render.triangles < 140000, { on: onS.render.triangles, off: offS.render.triangles });
    await page.screenshot({ path: path.join(__dirname, 'qa_sjtu_trees_off.png') }); res.screenshots.qa_sjtu_trees_off = 'qa/qa_sjtu_trees_off.png';
    await toastGone(); await page.click('label.veg-row'); await page.waitForTimeout(450); const onS2 = await st();
    check('clicking 树木 again restores the canopies & trunks', onS2.trees === true && onS2.render.triangles > offS.render.triangles + 100000, { tris: onS2.render.triangles });
    await toastGone();

    // ── double-click focus ───────────────────────────────────────
    await page.click('#btn-reset'); await tween(); before = await st();
    await page.mouse.dblclick(920, 510); await page.waitForTimeout(250);
    await page.waitForFunction(() => !window.__SJTU_VIEWER__.getState().tweening, null, { timeout: 30000 }).catch(() => {});
    await page.waitForTimeout(280); after = await st();
    res.focus = { beforeTarget: before.target, afterTarget: after.target, beforePos: before.position, afterPos: after.position, presetId: after.presetId };
    check('double-click focuses the clicked surface (target moves, distance shrinks, free-view)', dist(before.target, after.target) > 0.2 && dist(after.position, after.target) < dist(before.position, before.target) - 0.2 && after.presetId === null, res.focus);

    // ── perf popover + help dialog ───────────────────────────────
    await page.click('#btn-reset'); await tween();
    await page.click('#btn-perf'); await page.waitForTimeout(500);
    const perf = await page.evaluate(() => ({ hidden: document.getElementById('perf-panel').hidden, calls: document.getElementById('perf-calls').textContent, tris: document.getElementById('perf-tris').textContent, dpr: document.getElementById('perf-dpr').textContent, res: document.getElementById('perf-res').textContent, gpu: document.getElementById('perf-gpu').textContent, veg: document.getElementById('perf-veg-stats').textContent }));
    res.perfPanel = perf;
    check('性能 popover opens with live readouts', perf.hidden === false && perf.calls !== '—' && perf.res === '1440 × 900' && perf.gpu.length > 2, perf);
    await page.screenshot({ path: path.join(__dirname, 'qa_sjtu_perf_panel.png') }); res.screenshots.qa_sjtu_perf_panel = 'qa/qa_sjtu_perf_panel.png';
    await page.click('#btn-perf'); await page.waitForTimeout(160);
    check('性能 popover closes', await page.evaluate(() => document.getElementById('perf-panel').hidden === true));
    await page.click('#btn-help'); await page.waitForTimeout(450);
    const dlg = await page.evaluate(() => { const d = document.getElementById('help-dialog'); const r = d.getBoundingClientRect(); return { open: d.open, w: r.width, h: r.height, right: r.right, bottom: r.bottom, text: d.innerText.replace(/\s+/g, ' ') }; });
    check('帮助 dialog opens with mouse/touch/keyboard notes + 非测绘 disclaimer', dlg.open === true && dlg.text.includes('左键') && dlg.text.includes('非测绘') && dlg.right <= 1440 && dlg.bottom <= 900, dlg);
    await page.screenshot({ path: path.join(__dirname, 'qa_sjtu_help.png') }); res.screenshots.qa_sjtu_help = 'qa/qa_sjtu_help.png';
    await page.keyboard.press('Escape'); await page.waitForTimeout(250);
    check('Escape closes help', await page.evaluate(() => document.getElementById('help-dialog').open === false));

    // ── console / network hygiene ────────────────────────────────
    check('zero console errors', res.consoleErrors.length === 0, res.consoleErrors);
    check('zero uncaught page errors', res.pageErrors.length === 0, res.pageErrors);
    check('zero console warnings', res.consoleWarnings.length === 0, res.consoleWarnings);
    check('zero failed requests', res.failedRequests.length === 0, res.failedRequests);
    check('only the local file:// HTML was requested (no network, no assets)', res.requests.length === 1 && res.requests[0] === url && res.externalRequests.length === 0, res.requests);
    res.requests = res.requests.map((u) => u.replace('file://', 'file://'));
  } catch (err) {
    failures.push('exception: ' + (err && err.stack ? err.stack : String(err))); res.error = err && err.stack ? err.stack : String(err); console.error('EXCEPTION', err);
  } finally {
    res.finishedAt = new Date().toISOString(); res.passed = failures.length === 0; res.failedSteps = failures;
    res.summary = { steps: res.steps.length, passedSteps: res.steps.filter((x) => x.ok).length, failedSteps: failures.length, consoleErrors: res.consoleErrors.length, pageErrors: res.pageErrors.length, consoleWarnings: res.consoleWarnings.length };
    fs.writeFileSync(path.join(__dirname, 'qa_sjtu_standalone_result.json'), JSON.stringify(res, null, 2) + '\n');
    console.log('RESULT', JSON.stringify(res.summary), '→ qa_sjtu_standalone_result.json');
    if (browser) await browser.close().catch(() => {});
    process.exit(failures.length ? 1 : 0);
  }
})();
