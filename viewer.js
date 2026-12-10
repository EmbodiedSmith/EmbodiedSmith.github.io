// Room stage: one room floating on the page, no frame. Drag to turn it, the walls nearest the viewer fade away.
// Markup: <div class="stage3d" data-base="rooms/" data-bar="stagebar"><canvas></canvas><p class="status"></p></div>
// and a bar with <button data-room="kitchen"> and <button data-view="iso|top"> (the bar may be hidden). build.py inlines this file.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';

const T = (zh, en) => `<span class="zh">${zh}</span><span class="en">${en}</span>`;
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);   // room GLBs are meshopt-compressed (tools/make_room_lo.py)
async function loadGLB(u) {
  let buf = null;
  try { const r = await fetch(u); if (r.ok) buf = await r.arrayBuffer(); } catch (e) { /* fall through */ }
  if (!buf) {                                   // hosts that cannot serve .glb: the same bytes as base64 text
    const r = await fetch(u + '.txt'); if (!r.ok) throw new Error('missing ' + u);
    const bin = atob((await r.text()).trim()), a = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) a[i] = bin.charCodeAt(i);
    buf = a.buffer;
  }
  return new Promise((res, rej) => loader.parse(buf, '', res, rej));
}

// Where the room's walls and ceiling really are. The model's bounding box is no guide: a backdrop outside a window
// or a lamp can stick out past a wall. Each wall is the innermost large flat surface near that side.
function wallPlanes(geom) {
  const pos = geom.attributes.position, idx = geom.index, b = geom.boundingBox, n = idx ? idx.count : pos.count;
  const bins = { xm: new Map(), xp: new Map(), zm: new Map(), zp: new Map(), yp: new Map() };
  const add = (k, c, area) => { const q = Math.round(c / 0.03); bins[k].set(q, (bins[k].get(q) || 0) + area); };
  const A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3(), N = new THREE.Vector3();
  for (let i = 0; i < n; i += 3) {
    A.fromBufferAttribute(pos, idx ? idx.getX(i) : i); B.fromBufferAttribute(pos, idx ? idx.getX(i + 1) : i + 1); C.fromBufferAttribute(pos, idx ? idx.getX(i + 2) : i + 2);
    N.crossVectors(B.clone().sub(A), C.clone().sub(A)); const area = N.length() / 2; if (area < 1e-5) continue;
    N.normalize();
    const cx = (A.x + B.x + C.x) / 3, cy = (A.y + B.y + C.y) / 3, cz = (A.z + B.z + C.z) / 3;
    if (Math.abs(N.x) > 0.97 && Math.abs(cx) > 0.6 * Math.max(-b.min.x, b.max.x)) add(cx < 0 ? 'xm' : 'xp', cx, area);
    if (Math.abs(N.z) > 0.97 && Math.abs(cz) > 0.6 * Math.max(-b.min.z, b.max.z)) add(cz < 0 ? 'zm' : 'zp', cz, area);
    if (Math.abs(N.y) > 0.97 && cy > 0.75 * b.max.y) add('yp', cy, area);
  }
  const plane = (k, fallback, inner) => {
    let top = 0; for (const a of bins[k].values()) top = Math.max(top, a);
    if (top < 2.5) return fallback;                                  // no real wall on this side (an open front)
    const big = [...bins[k]].filter(([, a]) => a > 0.45 * top).map(([q]) => q * 0.03);
    return inner(...big);
  };
  return { min: new THREE.Vector3(plane('xm', b.min.x, Math.max), -1e3, plane('zm', b.min.z, Math.max)),
    max: new THREE.Vector3(plane('xp', b.max.x, Math.min), plane('yp', b.max.y, Math.min), plane('zp', b.max.z, Math.min)) };
}

const DEG = Math.PI / 180, ISO = { yaw: -34 * DEG, pitch: 31 * DEG }, TOP = { yaw: 0, pitch: 89 * DEG };

function stage(root) {
  const canvas = root.querySelector('canvas'), status = root.querySelector('.status');
  const bar = document.getElementById(root.dataset.bar), base = root.dataset.base || 'rooms/';
  const say = (html) => { status.innerHTML = html; status.hidden = !html; };
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true }); }
  catch (e) { say(T('当前浏览器不支持 3D 显示。', 'This browser cannot display 3D content.')); return; }
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(20, 1, 0.5, 400);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Soft contact shadow, drawn once.
  const sc = document.createElement('canvas'); sc.width = sc.height = 256;
  const g = sc.getContext('2d'), grad = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  grad.addColorStop(0, 'rgba(20,20,30,.30)'); grad.addColorStop(0.55, 'rgba(20,20,30,.12)'); grad.addColorStop(1, 'rgba(20,20,30,0)');
  g.fillStyle = grad; g.fillRect(0, 0, 256, 256);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(sc), transparent: true, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2; shadow.position.y = -0.03; shadow.renderOrder = -1; scene.add(shadow);

  const hide = new THREE.Vector4(0, 0, 0, 0);            // how far each wall has faded: -x, +x, -z, +z
  const uni = { uMin: { value: new THREE.Vector3() }, uMax: { value: new THREE.Vector3() }, uHide: { value: hide } };
  const rooms = new Map();
  let current = null, R = 6, dist = 30, target = new THREE.Vector3(0, 1, 0);

  function build(gltf) {
    let src = null;
    gltf.scene.updateMatrixWorld(true);
    gltf.scene.traverse((o) => { if (o.isMesh && !src) src = o; });
    const geom = src.geometry; geom.applyMatrix4(src.matrixWorld); geom.computeBoundingBox();
    const b = geom.boundingBox, c = b.getCenter(new THREE.Vector3());
    geom.translate(-c.x, -b.min.y, -c.z); geom.computeBoundingBox();
    const map = src.material.map || src.material.emissiveMap;
    if (map) { map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = renderer.capabilities.getMaxAnisotropy(); }
    // Two passes instead of DoubleSide: thin panels carry a second skin a millimetre behind, facing the other way and
    // baked dark (es04's washers). From the overview's distance the two fight in the depth buffer, so backs sit deeper.
    const mat = new THREE.MeshBasicMaterial({ map, side: THREE.FrontSide });
    const back = new THREE.MeshBasicMaterial({ map, side: THREE.BackSide, polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 8 });
    mat.onBeforeCompile = back.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, uni);
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vW;')
        .replace('#include <project_vertex>', '#include <project_vertex>\nvW = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vW; uniform vec3 uMin, uMax; uniform vec4 uHide;')
        .replace('#include <map_fragment>', `
          float n = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));   // screen-door fade
          float e = 0.05;
          if (vW.y > uMax.y - e) discard;                                   // no ceiling: the room is a model seen from above
          if (vW.y < -0.02 && (vW.x < uMin.x || vW.x > uMax.x || vW.z < uMin.z || vW.z > uMax.z)) discard;
          if (vW.x < uMin.x + e && uHide.x > n) discard;
          if (vW.x > uMax.x - e && uHide.y > n) discard;
          if (vW.z < uMin.z + e && uHide.z > n) discard;
          if (vW.z > uMax.z - e && uHide.w > n) discard;
          #include <map_fragment>`);
    };
    return { mesh: new THREE.Group().add(new THREE.Mesh(geom, mat), new THREE.Mesh(geom, back)), map, box: geom.boundingBox.clone(), walls: wallPlanes(geom) };
  }

  function fit() {
    const w = root.clientWidth, h = root.clientHeight; if (!w || !h) return;
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const v = camera.fov * DEG / 2, hh = Math.atan(Math.tan(v) * camera.aspect);
    dist = R / Math.sin(Math.min(v, hh)) * (camera.aspect < 1.2 ? 1 : 0.84);
    // depth range hugging the room: with 0.5..400 a step at the room's distance was ~0.1 mm, and panels that carry a
    // second, dark skin that close behind (es04's washers) showed whichever triangle was drawn last
    camera.near = Math.max(0.5, dist - 2 * R); camera.far = dist + 2 * R;
    camera.updateProjectionMatrix(); dirty = true;
  }

  // view state: yaw around the room, pitch above the floor; both eased towards their goals
  const view = { ...ISO }, goal = { ...ISO };
  let dirty = true, auto = !reduce, t0 = performance.now(), vel = 0, visible = true, dragging = false;

  function show(room) {
    if (current) scene.remove(current.mesh);
    current = room; scene.add(room.mesh);
    uni.uMin.value.copy(room.walls.min); uni.uMax.value.copy(room.walls.max);
    const inner = new THREE.Box3(room.walls.min.clone().setY(0), room.walls.max.clone());
    const s = inner.getSize(new THREE.Vector3()), c = inner.getCenter(new THREE.Vector3());
    R = 0.5 * Math.hypot(s.x, s.z, s.y * 0.6); target.set(c.x, s.y * 0.36, c.z);
    shadow.position.set(c.x, -0.03, c.z); shadow.scale.set(s.x * 1.55, s.z * 1.55, 1);
    fit();
  }

  async function pick(id) {
    bar.querySelectorAll('[data-room]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.room === id)));
    if (!rooms.has(id)) {
      say(T('正在加载房间…', 'Loading the room…')); canvas.style.opacity = current ? '.35' : '0';
      rooms.set(id, loadGLB(`${base}${id}_lo.glb`).then(build));
    }
    let room;
    try { room = await rooms.get(id); } catch (e) { rooms.delete(id); say(T('该房间加载失败。', 'This room failed to load.')); return; }
    if (bar.querySelector(`[data-room="${id}"]`).getAttribute('aria-pressed') !== 'true') return;   // another room was chosen meanwhile
    say(''); show(room); canvas.style.opacity = '1';
    sharpen(id, room);
  }

  // The room on show gets its full model (<id>_hi.glb: all the triangles, 8192 atlas) where the GPU takes 8192 textures
  // and not on phones (memory). One at a time: an 8192 atlas with its mipmaps is ~350 MB on the GPU, so the full model
  // of the room you leave is freed and that room loads its light model again (from the HTTP cache) when you come back.
  const HI = renderer.capabilities.maxTextureSize >= 8192 && !matchMedia('(pointer: coarse)').matches;
  const pressed = (id) => bar.querySelector(`[data-room="${id}"]`).getAttribute('aria-pressed') === 'true';
  const free = (room) => { room.map?.dispose(); room.mesh.children.forEach((m) => m.material.dispose()); room.mesh.children[0].geometry.dispose(); };
  async function sharpen(id, room) {
    for (const [k, v] of rooms) {
      if (k === id) continue;
      const r = await v.catch(() => null);
      if (r?.hi && r !== current) { free(r); rooms.delete(k); }
    }
    if (!HI || room.hi || room.noHi) return;
    let full;
    try { full = build(await loadGLB(`${base}${id}_hi.glb`)); } catch (e) { room.noHi = true; return; }   // not baked: stay on _lo
    full.hi = true;
    if (!pressed(id) || current !== room) { free(full); return; }      // another room was chosen meanwhile
    rooms.set(id, Promise.resolve(full)); show(full); free(room);
  }

  function frame(now) {
    requestAnimationFrame(frame);
    if (!visible || !current) return;
    if (auto && !dragging) { goal.yaw = ISO.yaw + Math.sin((now - t0) / 5200) * 0.42; dirty = true; }
    if (!dragging && Math.abs(vel) > 1e-4) { goal.yaw += vel; vel *= 0.93; dirty = true; }
    const dy = goal.yaw - view.yaw, dp = goal.pitch - view.pitch;
    if (Math.abs(dy) + Math.abs(dp) > 1e-4) { view.yaw += dy * 0.14; view.pitch += dp * 0.14; dirty = true; }
    // walls between the viewer and the room fade out
    const cp = Math.cos(view.pitch), dx = Math.sin(view.yaw) * cp, dz = Math.cos(view.yaw) * cp, want = [-dx, dx, -dz, dz], k = ['x', 'y', 'z', 'w'];
    for (let i = 0; i < 4; i++) {
      const to = want[i] > 0.1 ? 1 : 0, d = to - hide[k[i]];
      if (Math.abs(d) > 0.002) { hide[k[i]] += d * 0.16; dirty = true; }
    }
    if (!dirty) return;
    dirty = false;
    camera.position.set(target.x + dist * dx, target.y + dist * Math.sin(view.pitch), target.z + dist * dz);
    camera.up.set(0, 1, 0); camera.lookAt(target);
    renderer.render(scene, camera);
  }

  // dragging: horizontal turns, vertical tilts. Touch scrolling of the page stays vertical (touch-action: pan-y).
  let px = 0, py = 0;
  canvas.addEventListener('pointerdown', (e) => { dragging = true; auto = false; vel = 0; px = e.clientX; py = e.clientY; canvas.setPointerCapture(e.pointerId); root.classList.add('used'); });
  canvas.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const mx = e.clientX - px, my = e.clientY - py; px = e.clientX; py = e.clientY;
    vel = -mx * 0.0065; goal.yaw += vel;
    if (e.pointerType !== 'touch') goal.pitch = Math.min(89 * DEG, Math.max(7 * DEG, goal.pitch + my * 0.005));
    view.yaw = goal.yaw; view.pitch = goal.pitch; dirty = true;
    setView(null);
  });
  const end = () => { dragging = false; };
  canvas.addEventListener('pointerup', end); canvas.addEventListener('pointercancel', end);
  canvas.addEventListener('keydown', (e) => {
    const step = { ArrowLeft: [-0.2, 0], ArrowRight: [0.2, 0], ArrowUp: [0, 0.12], ArrowDown: [0, -0.12] }[e.key];
    if (!step) return;
    e.preventDefault(); auto = false; goal.yaw += step[0]; goal.pitch = Math.min(89 * DEG, Math.max(7 * DEG, goal.pitch + step[1])); setView(null);
  });

  function setView(name) { bar.querySelectorAll('[data-view]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === name))); }
  bar.addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.room) pick(b.dataset.room);
    if (b.dataset.view) {
      auto = false; vel = 0; setView(b.dataset.view);
      const to = b.dataset.view === 'top' ? TOP : ISO;
      goal.yaw = to.yaw + Math.round((view.yaw - to.yaw) / (2 * Math.PI)) * 2 * Math.PI; goal.pitch = to.pitch;
    }
  });

  new ResizeObserver(fit).observe(root);
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; dirty = true; }, { rootMargin: '120px' }).observe(root);
  requestAnimationFrame(frame);
  const asked = new URLSearchParams(location.search).get('room');                 // ?room=cafe opens on that room
  const first = (asked && bar.querySelector(`[data-room="${CSS.escape(asked)}"]`)) || bar.querySelector('[data-room][aria-pressed="true"]') || bar.querySelector('[data-room]');
  if (root.dataset.lazy === undefined) pick(first.dataset.room);
  else { const io = new IntersectionObserver((es) => { if (es[0].isIntersecting) { io.disconnect(); pick(first.dataset.room); } }, { rootMargin: '700px' }); io.observe(root); }   // data-lazy: load the room when it is near
}

document.querySelectorAll('.stage3d').forEach(stage);
