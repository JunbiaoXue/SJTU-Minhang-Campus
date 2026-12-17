/* ═══════════════════════════════════════════════════════════════
   方寸交大 · A CAMPUS IN MINIATURE — SJTU Minhang Campus diorama viewer
   Offline Three.js r170 viewer. Single GLB, no textures, no network.
   Works from a local HTTP server (index.html) or as the standalone
   file:// HTML with the model + engine embedded.
   ═══════════════════════════════════════════════════════════════ */

import * as THREE from 'three';
import { OrbitControls } from './vendor/three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from './vendor/three/examples/jsm/loaders/GLTFLoader.js';

const STANDALONE = (typeof window.__SJTU_STANDALONE__ === 'object' && window.__SJTU_STANDALONE__)
  ? window.__SJTU_STANDALONE__
  : null;

const META = {
  key: 'sjtu',
  title: '方寸交大',
  tagline: '微缩沙盘',
  place: '上海交通大学 · 闵行校区',
  coords: '31.027° N · 121.432° E',
  scaleNote: '1 unit ≈ 100 m',
  file: './models/SJTU_Minhang_Campus_Diorama.glb',
  bytes: 28937560,
  treeLabel: '≈950 棵 · 6 个合并网格',
};

/* Manual orbit-target tweaks keyed by preset id. Camera position, look
   direction and vertical FOV always come from presets.json. */
const PRESET_TARGET_TWEAKS = {};

class ViewerError extends Error {
  constructor(code, message) { super(message || code); this.name = 'ViewerError'; this.code = code; }
}

const state = {
  presetId: 'p01',
  autoRotate: false,
  trees: true,
  interacting: false,
  loading: false,
  ready: false,
  tween: null,
};

const quality = { pixelRatio: 1, autoReduced: false, lowMs: 0, warnedSlow: false };
const perf = { fps: null, frames: 0, windowStart: 0, wasContinuous: false, lastUi: 0 };

let presets = null;
let renderer = null, scene = null, camera = null, controls = null;
let runtime = null, gpuName = 'WebGL 2';
let needsRender = true, perfPanelOpen = false, toastTimer = 0;
let ui = null;

const raycaster = new THREE.Raycaster();
const tmpMat = new THREE.Matrix4();
const clock = new THREE.Clock();
const TIMING = { start: typeof performance !== 'undefined' ? performance.now() : 0, marks: [] };
function mark(name) { TIMING.marks.push([name, Math.round(performance.now() - TIMING.start)]); }

const $ = (id) => document.getElementById(id);
const fmtInt = (n) => Number(n || 0).toLocaleString('en-US');
function fmtTri(n) {
  n = Number(n) || 0;
  if (n >= 1e6) return (n / 1e6).toFixed(2) + 'M';
  if (n >= 1e3) return Math.round(n / 1e3) + 'K';
  return String(Math.round(n));
}
const fmtMB = (b) => (b / 1e6).toFixed(1);
function nextPaint() { return new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0))); }
function toError(err, fallback) { if (err instanceof Error) return err; if (err && err.message) return new Error(err.message); return new Error(fallback || '未知错误'); }
function triCount(geo) {
  if (!geo) return 0;
  if (geo.index) return Math.floor(geo.index.count / 3);
  const p = geo.getAttribute && geo.getAttribute('position');
  return p ? Math.floor(p.count / 3) : 0;
}

/* ───────────────────────── DOM / overlay ───────────────────────── */

function cacheUi() {
  ui = {};
  ['scene', 'topbar', 'campus-title', 'campus-tag', 'campus-place', 'campus-coords', 'campus-meta-note',
    'preset-count', 'preset-list', 'preset-scroll', 'veg-detail', 'veg-state', 'toggle-veg',
    'btn-reset', 'btn-autorotate', 'btn-perf', 'btn-help', 'btn-full', 'stat-pill', 'stat-text', 'toast',
    'help-dialog', 'perf-panel', 'perf-fps', 'perf-calls', 'perf-tris', 'perf-dpr', 'perf-res', 'perf-gpu',
    'perf-veg-stats', 'loading', 'loading-title-main', 'loading-title-tag', 'loading-detail', 'loading-stage',
    'loading-bar', 'loading-percent', 'loading-bytes', 'loading-progress', 'fatal', 'fatal-title', 'fatal-message',
    'fatal-hints', 'fatal-retry'].forEach((id) => { ui[id.replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = $(id); });
}

function showToast(message, ms = 2400) {
  clearTimeout(toastTimer);
  ui.toast.textContent = message;
  ui.toast.classList.add('is-visible');
  toastTimer = window.setTimeout(() => ui.toast.classList.remove('is-visible'), ms);
}

function setLoadingStage(text) { if (ui.loadingStage.textContent !== text) ui.loadingStage.textContent = text; }
function setLoadingProgress(fraction, loadedBytes, totalBytes) {
  const f = Math.max(0, Math.min(1, Number(fraction) || 0));
  const pct = Math.round(f * 100);
  ui.loadingBar.style.width = (f * 100).toFixed(1) + '%';
  ui.loadingPercent.textContent = pct + '%';
  ui.loadingProgress.setAttribute('aria-valuenow', String(pct));
  if (totalBytes) ui.loadingBytes.textContent = `${fmtMB(loadedBytes || 0)} / ${fmtMB(totalBytes)} MB`;
}
function finishLoading() {
  setLoadingStage('沙盘已就绪');
  ui.loadingPercent.textContent = '100%';
  ui.loadingBar.style.width = '100%';
  ui.loading.classList.add('is-hidden');
  ui.loading.setAttribute('aria-hidden', 'true');
  document.body.dataset.ready = 'true';
  document.body.classList.remove('is-loading');
}
function showFatal(title, message, hints) {
  ui.fatalTitle.textContent = title || '未能打开沙盘';
  ui.fatalMessage.textContent = message || '场景没有成功载入。';
  ui.fatalHints.replaceChildren();
  (hints || []).forEach((h) => { const li = document.createElement('li'); li.textContent = h; ui.fatalHints.appendChild(li); });
  ui.fatal.hidden = false;
  ui.loading.classList.add('is-hidden');
}

/* ───────────────────────── renderer / studio scene ───────────────────────── */

function createRenderer() {
  let r;
  try {
    r = new THREE.WebGLRenderer({ canvas: ui.scene, antialias: true, alpha: true, powerPreference: 'high-performance', stencil: false });
  } catch (err) { throw new ViewerError('WEBGL', '无法创建 WebGL 上下文。'); }
  if (!r || !r.getContext()) throw new ViewerError('WEBGL', '无法创建 WebGL 上下文。');
  quality.pixelRatio = Math.min(window.devicePixelRatio || 1, 1.75);
  r.outputColorSpace = THREE.SRGBColorSpace;
  r.toneMapping = THREE.ACESFilmicToneMapping;
  r.toneMappingExposure = 0.88;
  r.shadowMap.enabled = false;
  r.setClearColor(0x000000, 0);
  try {
    const gl = r.getContext();
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    gpuName = String((ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) || gl.getParameter(gl.RENDERER) || 'WebGL 2');
  } catch (err) { gpuName = 'WebGL 2'; }
  return r;
}

/**
 * Neutral-warm photo studio IBL: dark charcoal room, three soft boxes (warm key
 * overhead-left, large cool fill right, warm amber strip behind) on a float
 * equirect texture → PMREM. Gives walnut / brass / clearcoat materials rich
 * reflections without washing out terracotta roofs.
 */
function buildStudioEnvironment() {
  const W = 256, H = 128;
  const data = new Float32Array(W * H * 4);
  const blobs = [
    { dir: new THREE.Vector3(-0.42, 0.78, 0.46).normalize(), col: [1.0, 0.86, 0.68], power: 14.0, sigma: 0.24 },
    { dir: new THREE.Vector3(-0.28, 0.92, 0.26).normalize(), col: [1.0, 0.92, 0.80], power: 9.0, sigma: 0.09 },
    { dir: new THREE.Vector3(0.78, 0.42, 0.46).normalize(), col: [0.72, 0.82, 1.0], power: 3.4, sigma: 0.38 },
    { dir: new THREE.Vector3(0.15, 0.34, -0.93).normalize(), col: [1.0, 0.72, 0.46], power: 4.6, sigma: 0.22 },
  ];
  for (let y = 0; y < H; y++) {
    const v = (y + 0.5) / H;
    const theta = (v - 0.5) * Math.PI;
    const sy = Math.sin(theta), ct = Math.cos(theta);
    for (let x = 0; x < W; x++) {
      const u = (x + 0.5) / W;
      const phi = (u - 0.5) * Math.PI * 2;
      const dx = ct * Math.cos(phi), dz = ct * Math.sin(phi);
      // base room: dim warm skyline, charcoal floor
      const up = Math.max(0, sy);
      const down = Math.max(0, -sy);
      let r = 0.085 - up * 0.035 + down * 0.012;
      let g = 0.074 - up * 0.031 + down * 0.010;
      let b = 0.064 - up * 0.026 + down * 0.008;
      // soft horizon glow (warm bounce)
      const hz = Math.exp(-(sy * sy) / (0.085 * 0.085));
      r += hz * 0.26; g += hz * 0.205; b += hz * 0.145;
      for (const bl of blobs) {
        const dot = Math.max(-1, Math.min(1, dx * bl.dir.x + sy * bl.dir.y + dz * bl.dir.z));
        const ang = Math.acos(dot);
        const k = bl.power * Math.exp(-(ang * ang) / (2 * bl.sigma * bl.sigma));
        r += bl.col[0] * k; g += bl.col[1] * k; b += bl.col[2] * k;
      }
      const i = (y * W + x) * 4;
      data[i] = r; data[i + 1] = g; data[i + 2] = b; data[i + 3] = 1;
    }
  }
  const tex = new THREE.DataTexture(data, W, H, THREE.RGBAFormat, THREE.FloatType);
  tex.mapping = THREE.EquirectangularReflectionMapping;
  tex.colorSpace = THREE.LinearSRGBColorSpace;
  tex.minFilter = THREE.LinearFilter; tex.magFilter = THREE.LinearFilter; tex.generateMipmaps = false;
  tex.needsUpdate = true;
  return tex;
}

function setupScene() {
  scene = new THREE.Scene();
  scene.background = null;
  scene.fog = null;
  camera = new THREE.PerspectiveCamera(32.65, 1, 0.05, 400);
  camera.position.fromArray(presets[0].position);

  const hemi = new THREE.HemisphereLight(0xfff1dd, 0x17130f, 0.32);
  scene.add(hemi);
  const key = new THREE.DirectionalLight(0xffe7cb, 2.1);
  key.position.set(-9, 17, 11);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0xb7cbe6, 0.34);
  fill.position.set(12, 8, -9);
  scene.add(fill);
  const amber = new THREE.DirectionalLight(0xffb56e, 0.26);
  amber.position.set(4, 5, 14);
  scene.add(amber);

  try {
    const tex = buildStudioEnvironment();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const target = pmrem.fromEquirectangular(tex);
    scene.environment = target.texture;
    scene.environmentIntensity = 0.5;
    tex.dispose(); pmrem.dispose();
  } catch (err) { /* direct lights still work without IBL */ }

  const shadow = buildContactShadow();
  scene.add(shadow);
}

/** Soft contact shadow under the walnut plinth — grounds the diorama against the dark studio backdrop. */
function buildContactShadow() {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 384;
  const g = c.getContext('2d');
  g.clearRect(0, 0, 512, 384);
  const blobs = [
    { x: 256, y: 204, rx: 248, ry: 186, a: 0.30, mid: 0.62 },
    { x: 256, y: 198, rx: 182, ry: 126, a: 0.62, mid: 0.8 },
    { x: 262, y: 190, rx: 156, ry: 106, a: 0.55, mid: 0.9 },
  ];
  for (const b of blobs) {
    g.save(); g.translate(b.x, b.y); g.scale(1, b.ry / b.rx);
    const gr = g.createRadialGradient(0, 0, b.rx * 0.35, 0, 0, b.rx);
    gr.addColorStop(0, `rgba(0,0,0,${b.a})`); gr.addColorStop(b.mid, `rgba(0,0,0,${b.a * 0.62})`); gr.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = gr; g.beginPath(); g.arc(0, 0, b.rx, 0, Math.PI * 2); g.fill(); g.restore();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.minFilter = THREE.LinearFilter; tex.magFilter = THREE.LinearFilter;
  const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, toneMapped: false, opacity: 0.92 });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(46, 34), mat);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(0, -1.397, 0.06);
  mesh.name = 'studio_contact_shadow';
  mesh.renderOrder = -1;
  mesh.userData.studio = true;
  return mesh;
}

function setupControls() {
  controls = new OrbitControls(camera, ui.scene);
  controls.enableDamping = true;
  controls.dampingFactor = 0.078;
  controls.rotateSpeed = 0.62;
  controls.zoomSpeed = 0.85;
  controls.panSpeed = 0.82;
  controls.screenSpacePanning = true;
  controls.minDistance = 0.9;
  controls.maxDistance = 150;
  controls.minPolarAngle = 0.02;
  controls.maxPolarAngle = Math.PI * 0.64;
  controls.autoRotate = false;
  controls.autoRotateSpeed = 0.5;
  controls.target.fromArray(presets[0].target);
  controls.addEventListener('start', onControlStart);
  controls.addEventListener('end', onControlEnd);

  // OrbitControls r170 already maps right-drag and Shift/Ctrl/Meta + left-drag
  // to PAN; no custom mouseButtons remap is needed.
  ui.scene.addEventListener('dblclick', (e) => {
    if (!runtime || state.loading) return;
    const rect = ui.scene.getBoundingClientRect();
    focusAtNdc(new THREE.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1));
  });
  window.addEventListener('resize', updateSize, { passive: true });
}

function onControlStart() {
  state.interacting = true;
  document.body.classList.add('is-dragging');
  if (state.tween) state.tween = null;
  if (state.presetId !== null) { state.presetId = null; updatePresetActive(); }
  needsRender = true;
}
function onControlEnd() { state.interacting = false; document.body.classList.remove('is-dragging'); needsRender = true; }

function updateSize() {
  if (!renderer || !camera) return;
  const w = Math.max(1, window.innerWidth), h = Math.max(1, window.innerHeight);
  renderer.setPixelRatio(quality.pixelRatio);
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  needsRender = true;
  if (perfPanelOpen) updatePerfReadouts();
}

/* ───────────────────────── loading ───────────────────────── */

async function loadPresets() {
  if (STANDALONE) {
    if (!STANDALONE.presets) throw new ViewerError('PRESETS', '内嵌的观景台数据缺失。');
    return STANDALONE.presets;
  }
  let res;
  try { res = await fetch('./presets.json', { cache: 'no-store' }); } catch (err) { throw new ViewerError('PRESETS', '读取 presets.json 失败。'); }
  if (!res.ok) throw new ViewerError('PRESETS', `读取 presets.json 失败（HTTP ${res.status}）。`);
  return res.json();
}

async function decodeBase64Chunked(text, onProgress) {
  const s = text.trim();
  if (!s.length) throw new ViewerError('EMBED', '内嵌模型数据为空。');
  let padding = s.endsWith('==') ? 2 : (s.endsWith('=') ? 1 : 0);
  const byteLength = Math.floor(s.length / 4) * 3 - padding;
  const out = new Uint8Array(byteLength);
  const CHUNK = 4 * 1024 * 1024;
  let written = 0;
  for (let at = 0; at < s.length; at += CHUNK) {
    const bin = atob(s.slice(at, Math.min(s.length, at + CHUNK)));
    for (let i = 0; i < bin.length; i++) out[written++] = bin.charCodeAt(i);
    if (onProgress) onProgress(written / byteLength);
    await new Promise((r) => setTimeout(r, 0));
  }
  return out.buffer;
}

function loadLocal(onFraction) {
  const loader = new GLTFLoader();
  return new Promise((resolve, reject) => {
    try {
      loader.load(META.file, (g) => resolve(g), (evt) => {
        const total = (evt && evt.total) ? evt.total : META.bytes;
        const loaded = evt && evt.loaded ? evt.loaded : 0;
        onFraction(Math.min(0.82, (loaded / total) * 0.82), loaded, total);
      }, (err) => reject(new ViewerError('MODEL', toError(err, '模型文件载入失败').message || '模型文件载入失败')));
    } catch (err) { reject(toError(err, '模型文件载入失败')); }
  });
}

async function loadStandalone(onFraction) {
  setLoadingStage('读取内嵌沙盘模型');
  const el = document.getElementById(STANDALONE.modelId || 'glb-sjtu');
  if (!el) throw new ViewerError('EMBED', '内嵌模型数据缺失，请重新生成单文件查看器。');
  const base64 = el.textContent || '';
  const buffer = await decodeBase64Chunked(base64, (f) => onFraction(0.04 + f * 0.30, f * META.bytes, META.bytes));
  el.textContent = ''; el.remove();
  setLoadingStage('解析展台、建筑与文字网格…');
  onFraction(0.36, META.bytes, META.bytes);
  await nextPaint();
  const loader = new GLTFLoader();
  return new Promise((resolve, reject) => {
    try { loader.parse(buffer, '', resolve, (err) => reject(toError(err, '内嵌 GLB 解析失败'))); }
    catch (err) { reject(toError(err, '内嵌 GLB 解析失败')); }
  });
}

/**
 * Prepare the diorama:
 *  - hide the exported Blender studio floor, replace with a contact shadow;
 *  - drop the 58 "GN Instance" children which are exact duplicates of their
 *    parent mesh (same world bbox, 427,552 redundant triangles = 41% of the
 *    file's 1,044,619) — zero visual change, big GPU saving;
 *  - collect the 5 canopy meshes + trunk mesh into the "树木" toggle;
 *  - keep every other mesh for raycasts and rendering.
 */
function prepareDiorama(gltf) {
  const root = gltf.scene;
  root.updateMatrixWorld(true);
  const nativeTriangles = (() => { let t = 0; root.traverse((o) => { if (o.isMesh) t += triCount(o.geometry); }); return t; })();

  // materials: keep Blender PBR + clearcoat values as exported. Clearcoat and
  // metals rely on the studio IBL; only clamp degenerate extremes.
  const seen = new Set();
  root.traverse((o) => {
    if (!o.isMesh) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    for (const m of mats) {
      if (!m || seen.has(m)) continue; seen.add(m);
      if (m.isMeshPhysicalMaterial || m.isMeshStandardMaterial) {
        if (m.metalness > 0.92) m.metalness = 0.92;
        if (m.roughness < 0.05) m.roughness = 0.05;
        if (m.emissiveIntensity > 2) m.emissiveIntensity = 2;
      }
    }
  });

  let removedDupNodes = 0, removedDupTriangles = 0, hiddenStudioFloor = false;
  const dupNodes = [];
  root.traverse((o) => { if (/^GN[_ ]Instance/.test(o.name) && o.parent && o.parent.isMesh && o.isMesh) dupNodes.push(o); });
  for (const d of dupNodes) {
    const parentTris = triCount(d.parent.geometry), ownTris = triCount(d.geometry);
    if (parentTris === ownTris) {
      removedDupNodes++; removedDupTriangles += ownTris;
      d.parent.remove(d);
    }
  }

  const treeMeshes = [];
  root.traverse((o) => {
    if (!o.isMesh) return;
    if (o.name === '摄影棚_无缝地面') { o.visible = false; hiddenStudioFloor = true; o.userData.studioFloor = true; return; }
    if (/^(树冠_|树干_)/.test(o.name)) { treeMeshes.push(o); o.userData.tree = true; }
  });
  let treeTriangles = 0;
  for (const m of treeMeshes) treeTriangles += triCount(m.geometry);

  const targets = [];
  let meshCount = 0, staticTriangles = 0;
  root.traverse((o) => {
    if (!o.isMesh) return;
    if (o.name === '摄影棚_无缝地面') return;
    let isTree = false, p = o;
    while (p) { if (p.userData && p.userData.tree) isTree = true; p = p.parent; }
    if (!isTree) { targets.push(o); meshCount++; staticTriangles += triCount(o.geometry); }
  });
  const renderedTriangles = staticTriangles + treeTriangles;

  const stats = {
    nativeTriangles, removedDupNodes, removedDupTriangles,
    renderedTriangles, treeTriangles, staticTriangles,
    treeMeshes: treeMeshes.length, meshTargets: targets.length, hiddenStudioFloor,
    materials: 69, nodes: 771, meshes: 764, images: 0,
  };
  try {
    console.info(`[SJTU 3D] native ${fmtTri(nativeTriangles)} tris · dropped ${removedDupNodes} duplicate GN Instance children (−${fmtTri(removedDupTriangles)} tris) · rendering ${fmtTri(renderedTriangles)} tris · ${treeMeshes.length} tree meshes (${fmtTri(treeTriangles)} tris)`);
  } catch (err) { /* optional */ }

  return { root, targets, treeMeshes, stats, views: new Map() };
}

async function bootScene() {
  state.loading = true;
  state.ready = false;
  document.body.removeAttribute('data-ready');
  document.body.classList.add('is-loading');
  let gltf;
  const onFraction = (fraction, loaded, total) => setLoadingProgress(fraction, loaded, total || META.bytes);
  try {
    if (STANDALONE) {
      gltf = await loadStandalone((f, loaded, total) => onFraction(0.02 + f * 0.92, loaded, total));
      setLoadingStage('整理展台、灯光与树木…');
      onFraction(0.9, META.bytes, META.bytes);
    } else {
      setLoadingStage('下载沙盘模型 · 本地');
      gltf = await loadLocal((fraction, loaded, total) => onFraction(fraction, loaded, total));
      setLoadingStage('整理展台、灯光与树木…');
      onFraction(0.88, META.bytes, META.bytes);
    }
    ui.loadingDetail.textContent = '正在布置棚拍灯光、接触阴影与观景台…';
    await nextPaint();
    mark('gltf-parsed');
    runtime = prepareDiorama(gltf);
    scene.add(runtime.root);
    mark('prepared');
    activate();
    setLoadingStage('沙盘已就绪');
    onFraction(1, META.bytes, META.bytes);
    await nextPaint();
    finishLoading();
    mark('finished');
    state.loading = false;
    state.ready = true;
    document.body.classList.remove('is-loading');
    state.ready = true;
    document.body.dataset.ready = 'true';
    try { window.dispatchEvent(new CustomEvent('sjtu-ready', { detail: { preset: state.presetId } })); } catch (err) { /* optional */ }
  } catch (err) {
    state.loading = false;
    state.ready = false;
    document.body.classList.remove('is-loading');
    const e = toError(err, '未知错误');
    showFatal(
      e.code === 'WEBGL' ? '此浏览器无法启用 WebGL' : '沙盘模型没有成功载入',
      e.code === 'WEBGL' ? '3D 场景需要 WebGL 2。请换用新版 Chrome / Safari / Edge，并确认浏览器的「硬件加速」已打开。' : `读取微缩沙盘模型时遇到问题：${e.message || '未知错误'}`,
      ['使用最新版 Chrome、Safari 或 Edge，并打开浏览器「硬件加速」后重试。', '确认 3D_Viewer/models/SJTU_Minhang_Campus_Diorama.glb 仍在原位置。', '也可以回到 SJTU-Minhang-Campus 文件夹，双击「打开交大3D查看器.command」。']
    );
  }
}

function activate() {
  document.title = '方寸交大 · 上海交通大学闵行校区 3D 微缩沙盘 · A CAMPUS IN MINIATURE';
  ui.campusTitle.textContent = META.title;
  ui.campusTag.textContent = META.tagline;
  ui.campusPlace.textContent = META.place + ' · 微缩立体沙盘（非测绘）';
  ui.campusCoords.textContent = META.coords;
  if (ui.campusMetaNote) ui.campusMetaNote.textContent = META.scaleNote;
  ui.vegDetail.textContent = META.treeLabel;
  buildPresetList();
  state.presetId = 'p01';
  state.tween = null;
  flushOrbitInertia();
  applyPresetView('p01', { immediate: true });
  syncTreesUi();
  updateAutoRotateUi();
  updateStatsUI();
  needsRender = true;
}

/* ───────────────────────── presets & camera ───────────────────────── */

function buildPresetList() {
  ui.presetList.replaceChildren();
  presets.forEach((p) => {
    const li = document.createElement('li');
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'preset-btn'; btn.dataset.presetId = p.id;
    btn.title = p.name || p.label; btn.setAttribute('aria-pressed', 'false');
    const num = document.createElement('span'); num.className = 'preset-num'; num.textContent = String(p.id).replace(/^p/i, '').padStart(2, '0');
    const label = document.createElement('span'); label.className = 'preset-label'; label.textContent = p.label;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 12 12'); svg.setAttribute('fill', 'none'); svg.setAttribute('aria-hidden', 'true'); svg.classList.add('preset-arrow');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', 'M2.5 6h7M6.2 2.7 9.5 6l-3.3 3.3'); path.setAttribute('stroke', 'currentColor'); path.setAttribute('stroke-width', '1.2'); path.setAttribute('stroke-linecap', 'round'); path.setAttribute('stroke-linejoin', 'round');
    svg.appendChild(path);
    btn.append(num, label, svg); li.appendChild(btn); ui.presetList.appendChild(li);
  });
  updatePresetActive();
}

function updatePresetActive() {
  if (!ui) return;
  let active = null;
  ui.presetList.querySelectorAll('.preset-btn').forEach((b) => {
    const on = b.dataset.presetId === state.presetId;
    b.classList.toggle('is-active', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    if (on) { b.setAttribute('aria-current', 'true'); active = b; } else b.removeAttribute('aria-current');
  });
  if (active) { try { active.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } catch (err) { /* optional */ } }
  ui.presetCount.textContent = state.presetId === null ? '自由视角' : `${presets.length} 景`;
}

function presetFromId(id) { return presets.find((p) => p.id === id) || null; }

function getPresetView(preset) {
  if (!runtime) return null;
  let v = runtime.views.get(preset.id);
  if (v) return v;
  const pos = new THREE.Vector3().fromArray(preset.position);
  const raw = new THREE.Vector3().fromArray(preset.target);
  let target = raw.clone();
  const tweak = PRESET_TARGET_TWEAKS[preset.id];
  if (tweak) target.fromArray(tweak);
  else {
    const dir = raw.clone().sub(pos); const rawDist = dir.length();
    if (rawDist > 1e-4) {
      dir.normalize();
      raycaster.set(pos, dir); raycaster.near = 0; raycaster.far = rawDist * 1.08 + 0.01;
      let hits = null;
      try { hits = raycaster.intersectObjects(runtime.targets, false); } catch (err) { hits = null; }
      if (hits && hits.length) target.copy(hits[0].point);
    }
  }
  v = { position: pos, target, fov: Number(preset.fov) || 32.65, rawTarget: raw };
  runtime.views.set(preset.id, v);
  return v;
}

function flushOrbitInertia() {
  if (!controls) return;
  if (controls._sphericalDelta && controls._sphericalDelta.set) controls._sphericalDelta.set(0, 0, 0);
  if (controls._panOffset && controls._panOffset.set) controls._panOffset.set(0, 0, 0);
  if (typeof controls._scale === 'number') controls._scale = 1;
}

function applyPresetView(id, opts = {}) {
  const preset = presetFromId(id); if (!preset) return;
  const v = getPresetView(preset);
  flushOrbitInertia();
  camera.position.copy(v.position);
  controls.target.copy(v.target);
  camera.fov = v.fov;
  camera.updateProjectionMatrix();
  controls.update();
  needsRender = true;
  if (opts.immediate) { state.presetId = id; updatePresetActive(); }
}

function startViewTween(view, duration, presetId) {
  flushOrbitInertia();
  state.tween = {
    fromPos: camera.position.clone(), fromTarget: controls.target.clone(), fromFov: camera.fov,
    toPos: view.position.clone(), toTarget: view.target.clone(), toFov: view.fov,
    started: performance.now(), duration,
  };
  if (presetId !== undefined) { state.presetId = presetId; updatePresetActive(); }
  needsRender = true;
}

function selectPreset(id) {
  if (!state.ready || state.loading) return false;
  const preset = presetFromId(id); if (!preset) return false;
  startViewTween(getPresetView(preset), 1000, id);
  return true;
}

function resetView(announce = false) {
  if (!state.ready || state.loading) return false;
  const preset = presetFromId('p01'); if (!preset) return false;
  startViewTween(getPresetView(preset), 850, 'p01');
  if (announce) showToast('已回到「方寸全景」', 1600);
  return true;
}

function focusAtNdc(ndc) {
  if (!runtime || !state.ready) return;
  raycaster.setFromCamera(ndc, camera);
  raycaster.near = 0; raycaster.far = Infinity;
  let hits = null;
  try { hits = raycaster.intersectObjects(runtime.targets.concat(runtime.treeMeshes), false); } catch (err) { hits = null; }
  let point = null;
  if (hits && hits.length) point = hits[0].point.clone();
  else {
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -0.08);
    const p = new THREE.Vector3();
    if (raycaster.ray.intersectPlane(plane, p)) point = p;
  }
  if (!point) return;
  const dir = camera.position.clone().sub(controls.target); const dist = Math.max(0.01, dir.length()); dir.normalize();
  const newDist = Math.max(1.1, Math.min(dist * 0.58, 8.5));
  const newPos = point.clone().addScaledVector(dir, newDist);
  if (newPos.y < -0.9) newPos.y = -0.9;
  const newTarget = point.clone();
  if (newTarget.y < -0.2) newTarget.y = -0.2;
  startViewTween({ position: newPos, target: newTarget, fov: camera.fov }, 680, null);
  state.presetId = null; updatePresetActive();
}

/* ───────────────────────── toggles / perf ───────────────────────── */

function setAutoRotate(on, announce = true) {
  state.autoRotate = !!on; updateAutoRotateUi(); needsRender = true;
  if (announce) showToast(state.autoRotate ? '自动旋转 · 开启　按 Space 可随时关闭' : '自动旋转 · 已关闭', 1800);
}
function updateAutoRotateUi() { if (ui) ui.btnAutorotate.setAttribute('aria-pressed', state.autoRotate ? 'true' : 'false'); }

function setTrees(on, announce = true) {
  state.trees = !!on;
  if (runtime) for (const m of runtime.treeMeshes) m.visible = state.trees;
  syncTreesUi(); needsRender = true; updateStatsUI();
  if (announce) {
    if (!state.trees && runtime) showToast(`树木已隐藏 · 少画 ${fmtTri(runtime.stats.treeTriangles)} 三角面（5 组树冠 + 树干）`, 2400);
    else showToast('树木已显示', 1500);
  }
}
function syncTreesUi() {
  if (!ui) return;
  ui.toggleVeg.checked = !!state.trees;
  ui.vegState.textContent = state.trees ? '显示' : '隐藏';
}

function togglePerfPanel(force) {
  perfPanelOpen = typeof force === 'boolean' ? force : !perfPanelOpen;
  ui.perfPanel.hidden = !perfPanelOpen;
  ui.btnPerf.setAttribute('aria-expanded', perfPanelOpen ? 'true' : 'false');
  if (perfPanelOpen) updatePerfReadouts();
}

function updateStatsUI() {
  if (!ui || !runtime) return;
  const tri = state.trees ? runtime.stats.renderedTriangles : runtime.stats.staticTriangles;
  ui.statText.textContent = `SJTU 微缩沙盘 · ${fmtTri(tri)} 三角面`;
  if (perfPanelOpen) updatePerfReadouts();
}

function updatePerfReadouts() {
  if (!ui || !runtime || !renderer) return;
  const info = renderer.info;
  ui.perfFps.textContent = perf.fps == null ? '—' : String(Math.round(perf.fps));
  ui.perfCalls.textContent = fmtInt(info.render.calls);
  ui.perfTris.textContent = fmtTri(state.trees ? runtime.stats.renderedTriangles : runtime.stats.staticTriangles) + ' / ' + fmtTri(info.render.triangles);
  ui.perfDpr.textContent = quality.pixelRatio.toFixed(2) + '×';
  ui.perfRes.textContent = `${renderer.domElement.width} × ${renderer.domElement.height}`;
  ui.perfGpu.textContent = gpuName; ui.perfGpu.title = gpuName;
  ui.perfVegStats.textContent = state.trees ? `${runtime.stats.treeMeshes} 个树木网格 · ${fmtTri(runtime.stats.treeTriangles)} 面` : `已隐藏 · −${fmtTri(runtime.stats.treeTriangles)} 面`;
  ui.perfVegStats.style.color = state.trees ? '' : 'var(--text-dim)';
}

function measurePerf(now, rendered) {
  if (!rendered) return;
  const continuous = !!(state.autoRotate || state.tween || state.interacting);
  if (continuous && !perf.wasContinuous) { perf.frames = 0; perf.windowStart = now; quality.lowMs = 0; }
  perf.wasContinuous = continuous;
  if (continuous) {
    perf.frames++;
    const span = now - perf.windowStart;
    if (span >= 700) {
      const fps = (perf.frames * 1000) / span;
      perf.fps = fps; perf.frames = 0; perf.windowStart = now;
      if (fps < 24) quality.lowMs += span; else quality.lowMs = Math.max(0, quality.lowMs - span * 0.5);
      if (quality.lowMs >= 2800) {
        if (quality.pixelRatio > 1.01) {
          quality.pixelRatio = Math.min(quality.pixelRatio, 1.0); quality.autoReduced = true; quality.lowMs = 0;
          updateSize(); showToast('帧率偏低：已自动降低渲染精度。关闭「树木」可再省约 12 万三角面。', 3200);
        } else if (!quality.warnedSlow) { quality.warnedSlow = true; showToast('帧率偏低：可点击左下「树木」开关隐藏树冠与树干，进一步提速。', 3200); }
      }
    }
  } else { perf.windowStart = now; perf.frames = 0; }
  if (perfPanelOpen && now - perf.lastUi > 400) { perf.lastUi = now; updatePerfReadouts(); }
}

function tick() {
  if (!renderer || !camera || !controls) return;
  const now = performance.now();
  const dt = Math.min(0.1, clock.getDelta());
  if (state.tween) {
    const tw = state.tween;
    const t = Math.max(0, Math.min(1, (now - tw.started) / tw.duration));
    const e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    camera.position.lerpVectors(tw.fromPos, tw.toPos, e);
    controls.target.lerpVectors(tw.fromTarget, tw.toTarget, e);
    camera.fov = tw.fromFov + (tw.toFov - tw.fromFov) * e;
    camera.updateProjectionMatrix();
    needsRender = true;
    if (t >= 1) state.tween = null;
  }
  controls.autoRotate = !!(state.autoRotate && !state.tween && !state.interacting);
  const changed = controls.update(dt);
  if (changed) needsRender = true;
  // Don't let the orbit dip below the studio floor.
  if (state.ready && camera.position.y < -1.05) { camera.position.y = -1.05; controls.update(0); needsRender = true; }
  let rendered = false;
  if (needsRender) {
    needsRender = false;
    try { renderer.render(scene, camera); rendered = true; } catch (err) { showToast('渲染遇到问题，请刷新页面重试。', 3500); }
  }
  measurePerf(now, rendered);
  if (rendered && perfPanelOpen && now - perf.lastUi > 400) { perf.lastUi = now; updatePerfReadouts(); }
}

/* ───────────────────────── UI binding ───────────────────────── */

function bindUi() {
  ui.presetList.addEventListener('click', (e) => {
    const btn = e.target.closest ? e.target.closest('.preset-btn') : null;
    if (!btn) return;
    if (e.detail > 0) btn.blur();
    selectPreset(btn.dataset.presetId);
  });
  ui.btnReset.addEventListener('click', (e) => { if (e.detail > 0) ui.btnReset.blur(); resetView(true); });
  ui.btnAutorotate.addEventListener('click', (e) => { if (e.detail > 0) ui.btnAutorotate.blur(); setAutoRotate(!state.autoRotate, true); });
  ui.toggleVeg.addEventListener('change', () => setTrees(ui.toggleVeg.checked, true));
  ui.btnPerf.addEventListener('click', (e) => { if (e.detail > 0) ui.btnPerf.blur(); togglePerfPanel(); });
  ui.statPill.addEventListener('click', (e) => { if (e.detail > 0) ui.statPill.blur(); togglePerfPanel(); });
  ui.btnHelp.addEventListener('click', (e) => {
    if (e.detail > 0) ui.btnHelp.blur();
    if (perfPanelOpen) togglePerfPanel(false);
    if (typeof ui.helpDialog.showModal === 'function') { try { ui.helpDialog.showModal(); } catch (err) { /* open */ } }
    else ui.helpDialog.setAttribute('open', '');
  });
  ui.helpDialog.addEventListener('click', (e) => { if (e.target === ui.helpDialog) ui.helpDialog.close(); });
  ui.btnFull.addEventListener('click', (e) => { if (e.detail > 0) ui.btnFull.blur(); toggleFullscreen(); });
  document.addEventListener('fullscreenchange', () => {
    const on = !!document.fullscreenElement;
    ui.btnFull.setAttribute('aria-pressed', on ? 'true' : 'false');
    const label = ui.btnFull.querySelector('span'); if (label) label.textContent = on ? '退出全屏' : '全屏';
    window.setTimeout(updateSize, 30);
  });
  document.addEventListener('keydown', onKeyDown);
  ui.scene.addEventListener('pointerdown', () => { if (perfPanelOpen) togglePerfPanel(false); }, true);
  ui.fatalRetry.addEventListener('click', () => window.location.reload());
}

function onKeyDown(e) {
  if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
  if (document.querySelector('dialog[open]')) return;
  const t = e.target;
  if (t && t.closest && t.closest('input, textarea, select, [contenteditable="true"]')) return;
  if (e.key === 'Escape') { if (perfPanelOpen) { togglePerfPanel(false); return; } }
  if (e.repeat) return;
  if (e.key === 'r' || e.key === 'R') { e.preventDefault(); resetView(true); }
  else if (e.code === 'Space' || e.key === ' ') {
    if (t && t.closest && t.closest('button, a, [role="button"], [role="tab"]')) return;
    e.preventDefault(); setAutoRotate(!state.autoRotate, true);
  }
}

async function toggleFullscreen() {
  try {
    if (!document.fullscreenElement) {
      if (document.documentElement.requestFullscreen) await document.documentElement.requestFullscreen();
      else showToast('此浏览器不支持全屏，可直接放大窗口。', 2000);
    } else if (document.exitFullscreen) await document.exitFullscreen();
  } catch (err) { showToast('浏览器没有允许全屏，可直接把窗口拉大。', 2200); }
}

function handleAsyncError() { showToast('刚才的操作没有完成，请再试一次。', 2400); }

/* ───────────────────────── integration hook ───────────────────────── */

function installHook() {
  window.__SJTU_VIEWER__ = {
    get ready() { return !!(state.ready && !state.loading); },
    get presetId() { return state.presetId; },
    get autoRotate() { return state.autoRotate; },
    get trees() { return state.trees; },
    getState() {
      return {
        presetId: state.presetId, autoRotate: state.autoRotate, trees: state.trees,
        ready: state.ready, loading: state.loading, tweening: !!state.tween,
        position: camera ? camera.position.toArray() : null, quaternion: camera ? camera.quaternion.toArray() : null,
        target: controls ? controls.target.toArray() : null, fov: camera ? camera.fov : null,
        pixelRatio: quality.pixelRatio, autoReduced: quality.autoReduced, fps: perf.fps,
        stats: runtime ? runtime.stats : null,
        render: renderer ? { calls: renderer.info.render.calls, triangles: renderer.info.render.triangles } : null,
        timings: TIMING.marks.slice(),
      };
    },
    getCamera() { return camera ? { position: camera.position.toArray(), target: controls.target.toArray(), fov: camera.fov, quaternion: camera.quaternion.toArray() } : null; },
    selectPreset(id) { return selectPreset(id); },
    resetView() { return resetView(false); },
    setAutoRotate(on) { setAutoRotate(!!on, false); },
    setTrees(on) { setTrees(!!on, false); },
  };
}

/* ───────────────────────── boot ───────────────────────── */

async function boot() {
  cacheUi(); bindUi(); installHook(); mark('ui-bound');
  try { renderer = createRenderer(); } catch (err) {
    showFatal('此浏览器无法启用 WebGL', '3D 沙盘需要 WebGL 2。请换用新版 Chrome / Safari / Edge，并确认浏览器的「硬件加速」已打开。', ['使用最新版 Chrome、Safari 或 Edge 重新打开本页。', '在浏览器设置中打开「使用图形加速 / 硬件加速」后重试。', '也可以回到 SJTU-Minhang-Campus 文件夹，双击「打开交大3D查看器.command」。']);
    return;
  }
  mark('renderer-ready');
  try {
    const loadedPresets = await loadPresets();
    presets = Array.isArray(loadedPresets) ? loadedPresets : loadedPresets.sjtu;
    if (!Array.isArray(presets) || !presets.length) throw new ViewerError('PRESETS', '观景台数据为空。');
  } catch (err) {
    showFatal('观景台数据没有找到', (err && err.message) || '读取 presets.json 失败。', ['确认 presets.json 与 index.html 位于同一个文件夹。', '若通过单文件查看器打开，请重新运行 python3 make_standalone.py 生成。']);
    return;
  }
  mark('presets-loaded');
  setupScene(); setupControls(); updateSize();
  mark('scene-ready');
  clock.start();
  renderer.setAnimationLoop(tick);
  await bootScene();
  mark('boot-done');
}

boot().catch((err) => {
  try { if (ui && ui.fatal) showFatal('查看器启动时遇到问题', (err && err.message) || String(err), ['刷新页面后再试一次。', '如果仍无法打开，请换用新版 Chrome 或 Safari。']); } catch (e) { /* noop */ }
});
