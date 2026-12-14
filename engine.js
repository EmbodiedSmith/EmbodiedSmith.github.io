// The home page engine section: a cloud of points, one stop per step in the list (two now: the engine, then environments). It starts as the engine, a ring of strands that keeps flowing round
// its own loop (step 00 in the list), and as you scroll it settles into each output in turn: a room (environments), arcs of motion
// (trajectories), a drum of test tiles (evaluation). In the dark theme the ring is drawn additively, so it glows.
// Markup: <section class="engine3"><div class="pin">… <canvas id="e3"> … <ol id="e3steps">.
// build.py inlines this file into the home page.
import * as THREE from 'three';

function engine3() {
  const root = document.querySelector('.engine3'), canvas = document.getElementById('e3'), steps = [...document.querySelectorAll('#e3steps button')];
  if (!root || !canvas) return;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false }); } catch (e) { canvas.parentElement.hidden = true; return; }
  renderer.setClearColor(0x000000, 0);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50), cloud = new THREE.Group();
  camera.position.set(0, 2.1, 8.8); camera.lookAt(0, -0.12, 0); scene.add(cloud);

  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, jit = (k) => (rnd() - 0.5) * k;
  // ---- the three shapes, as lists of x, y, z, accent
  function shape(build) {
    const out = [];
    const P = (x, y, z, h = 0) => out.push(x, y, z, h);
    const line = (a, b, n, h = 0, j = 0.006) => { for (let i = 0; i < n; i++) { const t = (i + rnd()) / n; P(a[0] + (b[0] - a[0]) * t + jit(j), a[1] + (b[1] - a[1]) * t + jit(j), a[2] + (b[2] - a[2]) * t + jit(j), h); } };
    const quad = (o, u, v, n, h = 0) => {            // an even sheet of about n points
      const lu = Math.hypot(...u), lv = Math.hypot(...v), nu = Math.max(2, Math.round(Math.sqrt(n * lu / lv))), nv = Math.max(2, Math.round(n / nu));
      for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) { const s = (i + 0.5) / nu, t = (j + 0.5) / nv; P(o[0] + u[0] * s + v[0] * t, o[1] + u[1] * s + v[1] * t, o[2] + u[2] * s + v[2] * t, h); }
    };
    const frame = (o, u, v, n, h = 0) => { const a = o, b = [o[0] + u[0], o[1] + u[1], o[2] + u[2]], c = [b[0] + v[0], b[1] + v[1], b[2] + v[2]], d = [o[0] + v[0], o[1] + v[1], o[2] + v[2]]; line(a, b, n, h); line(b, c, n, h); line(c, d, n, h); line(d, a, n, h); };
    const box = (c, s, n, h = 0, fill = 0) => {
      const [x0, y0, z0] = [c[0] - s[0] / 2, c[1], c[2] - s[2] / 2], [x1, y1, z1] = [c[0] + s[0] / 2, c[1] + s[1], c[2] + s[2] / 2];
      for (const y of [y0, y1]) frame([x0, y, z0], [s[0], 0, 0], [0, 0, s[2]], n, h);
      for (const [x, z] of [[x0, z0], [x1, z0], [x1, z1], [x0, z1]]) line([x, y0, z], [x, y1, z], n, h);
      if (fill) quad([x0, y1, z0], [s[0], 0, 0], [0, 0, s[2]], fill, h);
    };
    const ball = (c, r, n, h = 0) => { for (let i = 0; i < n; i++) { const y = 1 - 2 * rnd(), q = Math.sqrt(1 - y * y), a = rnd() * 6.2832; P(c[0] + Math.cos(a) * q * r, c[1] + y * r, c[2] + Math.sin(a) * q * r, h); } };
    build({ P, line, quad, frame, box, ball });
    return out;
  }
  const room = shape(({ line, quad, frame, box, ball }) => {
    const W = 3.0, D = 2.4, H = 1.55, y0 = -0.85, x0 = -W / 2, z0 = -D / 2;
    for (let i = 0; i <= 10; i++) line([x0 + i * W / 10, y0, z0], [x0 + i * W / 10, y0, z0 + D], 70);            // floor boards
    for (let i = 0; i <= 8; i++) line([x0, y0, z0 + i * D / 8], [x0 + W, y0, z0 + i * D / 8], 86);
    frame([x0, y0, z0], [W, 0, 0], [0, H, 0], 150); frame([x0, y0, z0], [0, 0, D], [0, H, 0], 130);                // two walls
    quad([x0, y0, z0], [W, 0, 0], [0, H, 0], 760); quad([x0, y0, z0], [0, 0, D], [0, H, 0], 600);
    frame([x0 + 1.5, y0 + 0.55, z0 + 0.01], [1.1, 0, 0], [0, 0.7, 0], 90, 1); line([x0 + 2.05, y0 + 0.55, z0 + 0.01], [x0 + 2.05, y0 + 1.25, z0 + 0.01], 50, 1);   // window
    box([0.25, y0 + 0.5, 0.25], [1.15, 0.04, 0.62], 70, 0, 520);                                                   // table and its legs
    for (const [x, z] of [[-0.27, -0.01], [0.77, -0.01], [0.77, 0.51], [-0.27, 0.51]]) line([x, y0, z], [x, y0 + 0.5, z], 34);
    for (const [x, z, s] of [[-0.05, -0.3, 1], [0.55, -0.3, 1], [-0.05, 0.8, -1], [0.55, 0.8, -1]]) {              // four chairs
      box([x, y0 + 0.3, z], [0.3, 0.03, 0.3], 22, 0, 60); frame([x - 0.15, y0 + 0.33, z - 0.15 * s], [0.3, 0, 0], [0, 0.36, 0], 24);
      for (const [dx, dz] of [[-0.14, -0.14], [0.14, -0.14], [0.14, 0.14], [-0.14, 0.14]]) line([x + dx, y0, z + dz], [x + dx, y0 + 0.3, z + dz], 12);
    }
    box([x0 + 0.16, y0, 0.2], [0.3, 1.25, 1.1], 60); for (let k = 1; k < 4; k++) frame([x0 + 0.01, y0 + k * 0.31, -0.35], [0.3, 0, 0], [0, 0, 1.1], 30);   // shelves
    box([-0.75, y0, z0 + 0.3], [1.0, 0.26, 0.44], 60, 0, 220); box([-0.75, y0 + 0.26, z0 + 0.12], [1.0, 0.3, 0.1], 40);   // sofa
    line([0.25, y0 + H, 0.25], [0.25, y0 + 1.05, 0.25], 40); ball([0.25, y0 + 0.98, 0.25], 0.09, 150, 1);                // pendant lamp
  });
  const traj = shape(({ P, line, ball }) => {
    for (let i = 0; i < 700; i++) { const a = rnd() * 6.2832; P(Math.cos(a) * 1.55, -0.85 + jit(0.01), Math.sin(a) * 1.55); }
    for (let i = 0; i < 420; i++) { const a = rnd() * 6.2832; P(Math.cos(a) * 1.05, -0.85 + jit(0.01), Math.sin(a) * 1.05); }
    const paths = [];
    for (let k = 0; k < 7; k++) {
      const a0 = -2.4 + jit(0.5), a1 = 0.5 + jit(1.6), up = 0.55 + rnd() * 0.75;
      const c = new THREE.CatmullRomCurve3([
        new THREE.Vector3(Math.cos(a0) * 1.25, -0.8, Math.sin(a0) * 1.25), new THREE.Vector3(jit(1.6), -0.2 + jit(0.3), jit(1.6)),
        new THREE.Vector3(jit(1.2), up, jit(1.2)), new THREE.Vector3(Math.cos(a1) * 0.9, 0.1 + jit(0.5), Math.sin(a1) * 0.9), new THREE.Vector3(Math.cos(a1) * 1.3, -0.55 + jit(0.3), Math.sin(a1) * 1.3)]);
      paths.push(c);
      const main = k === 0, n = main ? 1500 : 880;
      for (let i = 0; i < n; i++) { const p = c.getPoint(rnd()); P(p.x + jit(main ? 0.02 : 0.01), p.y + jit(main ? 0.02 : 0.01), p.z + jit(main ? 0.02 : 0.01), main ? 1 : 0); }
      for (const t of [0.25, 0.5, 0.75]) { const p = c.getPoint(t); ball([p.x, p.y, p.z], main ? 0.06 : 0.035, main ? 90 : 36, main ? 1 : 0); }
    }
    const e = paths[0].getPoint(1);                                           // where the kept run ends: a target
    for (let i = 0; i < 260; i++) { const a = rnd() * 6.2832; P(e.x + Math.cos(a) * 0.2, e.y + jit(0.01), e.z + Math.sin(a) * 0.2, 1); }
    ball([e.x, e.y, e.z], 0.07, 150, 1);
  });
  const drum = shape(({ P }) => {
    const R = 1.32, cols = 20, rows = 5, hh = 0.25, da = 6.2832 / cols * 0.74;
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const a0 = c / cols * 6.2832, y = (r - (rows - 1) / 2) * 0.36, pass = rnd() > 0.3, hot = pass && rnd() < 0.14 ? 1 : 0;
      const at = (s, t) => P(Math.cos(a0 + s * da) * R, y + (t - 0.5) * hh, Math.sin(a0 + s * da) * R, hot);
      if (pass) for (let i = 0; i < 9; i++) for (let j = 0; j < 9; j++) at((i + 0.5) / 9, (j + 0.5) / 9);     // passed: a filled tile
      else for (let i = 0; i < 28; i++) { const t = (Math.floor(i / 4) + 0.5) / 7, e = i % 4; at(e === 0 ? t : e === 1 ? 1 : e === 2 ? t : 0, e === 0 ? 0 : e === 1 ? t : e === 2 ? 1 : t); }   // failed: an outline
    }
    for (const y of [-1.02, 1.02]) for (let i = 0; i < 420; i++) { const a = rnd() * 6.2832; P(Math.cos(a) * R, y + jit(0.008), Math.sin(a) * R); }
  });

  // The engine. Not x, y, z here: angle round the ring, angle round its tube, distance from the tube's centre line.
  // The vertex shader turns these into a place, so the strands can keep flowing round the loop.
  const loop = shape(({ P }) => {
    const TAU = 6.2832;
    for (let k = 0; k < 112; k++) {                                            // strands coiled round the tube
      const th0 = rnd() * TAU, ph0 = rnd() * TAU, dth = 0.2 + rnd() * 0.3, dph = 2.4 + rnd() * 2.4, rho = 0.27 + rnd() * 0.09;
      const hot = (th0 > 3.5 && th0 < 4.25 && rnd() < 0.8) || rnd() < 0.03 ? 1 : 0;
      for (let i = 0; i < 66; i++) { const t = (i + rnd()) / 66; P(th0 + t * dth, ph0 + t * dph, rho + jit(0.004), hot); }
    }
    for (const [ph, rho, n] of [[1.2, 0.34, 560], [4.3, 0.33, 460], [2.9, 0.36, 340]]) for (let i = 0; i < n; i++) P(rnd() * TAU, ph + jit(0.03), rho, 0);   // rims
    for (let k = 0; k < 5; k++) {                                              // loose arcs outside the ring
      const th0 = rnd() * TAU, span = 1.4 + rnd() * 2.4, rho = 0.66 + rnd() * 0.3, ph = jit(0.3);
      for (let i = 0; i < 220; i++) P(th0 + rnd() * span, ph, rho + jit(0.006), 0);
    }
    for (let i = 0; i < 180; i++) P(rnd() * TAU, rnd() * TAU, 0.42 + rnd() * 0.4, rnd() < 0.1 ? 1 : 0);   // dust
  });

  // ---- one particle per slot; each slot has a place in every shape
  const N = innerWidth < 760 ? 6000 : 10500, shapes = [loop, room, traj, drum];
  const geom = new THREE.BufferGeometry(), seeds = new Float32Array(N);
  const acc = new Float32Array(N * 4);
  shapes.forEach((src, k) => {
    const M = src.length / 4, order = Array.from({ length: M }, (_, i) => i);
    for (let i = M - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; }
    const pos = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) { const q = order[i % M] * 4; pos.set([src[q], src[q + 1], src[q + 2]], i * 3); acc[i * 4 + k] = src[q + 3]; }
    geom.setAttribute(['position', 'aB', 'aC', 'aD'][k], new THREE.BufferAttribute(pos, 3));
  });
  for (let i = 0; i < N; i++) seeds[i] = rnd();
  geom.setAttribute('aAcc', new THREE.BufferAttribute(acc, 4)); geom.setAttribute('aSeed', new THREE.BufferAttribute(seeds, 1));
  const uni = { uS: { value: 0 }, uT: { value: 0 }, uPx: { value: 1 }, uAdd: { value: 0 }, uInk: { value: new THREE.Color() }, uHot: { value: new THREE.Color() } };
  const points = new THREE.Points(geom, new THREE.ShaderMaterial({
    uniforms: uni, transparent: true, depthWrite: false, depthTest: false,
    // colour arrives multiplied by its alpha; an alpha of 0 then adds light instead of covering (the ring in the dark theme,
    // where the canvas is filled with the page colour: see colours())
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor,
    vertexShader: `
      attribute vec3 aB, aC, aD; attribute vec4 aAcc; attribute float aSeed; uniform float uS, uT, uPx, uAdd; varying float vAcc, vFly, vRing, vSpark;
      float go(float t) { return smoothstep(aSeed * 0.45, aSeed * 0.45 + 0.55, t); }        // every point leaves at its own moment
      vec3 ring(vec3 q) {                                                                    // the engine, held at one attitude while it flows
        float th = q.x + uT * 0.2, ph = q.y + uT * 0.55 * (1.0 - smoothstep(0.5, 0.62, q.z));
        float r = 1.08 + q.z * cos(ph);
        vec3 p = vec3(r * cos(th), q.z * sin(ph), r * sin(th));
        float c = cos(0.78), s = sin(0.78); p = vec3(p.x, p.y * c - p.z * s, p.y * s + p.z * c);      // tipped toward the viewer
        c = cos(0.26); s = sin(0.26); return vec3(p.x * c - p.y * s, p.x * s + p.y * c - 0.22, p.z);   // and rolled a little
      }
      void main() {
        float m1 = go(clamp(uS, 0.0, 1.0)), m2 = go(clamp(uS - 1.0, 0.0, 1.0)), m3 = go(clamp(uS - 2.0, 0.0, 1.0));
        vec3 out3 = mix(mix(aB, aC, m2), aD, m3);                                            // the outputs turn with the cloud
        vec3 p = mix(ring(position), (modelMatrix * vec4(out3, 1.0)).xyz, m1);
        float fly = sin(3.14159 * m1) + sin(3.14159 * m2) + sin(3.14159 * m3);               // in flight between two shapes: swirl outwards
        float a = aSeed * 62.8 + uT * 0.6;
        p += fly * 0.42 * vec3(sin(a), cos(a * 1.3 + 1.0), sin(a * 0.7 + 2.0));
        p += 0.006 * vec3(sin(uT * 1.3 + aSeed * 90.0), cos(uT * 1.1 + aSeed * 70.0), sin(uT * 0.9 + aSeed * 50.0));
        vAcc = mix(mix(mix(aAcc.x, aAcc.y, m1), aAcc.z, m2), aAcc.w, m3); vFly = fly; vRing = 1.0 - m1;
        vSpark = uAdd * step(0.988, fract(aSeed * 13.7)) * (0.6 + 0.4 * sin(uT * 3.0 + aSeed * 100.0));   // a few bright nodes
        vec4 mv = viewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        gl_PointSize = max(uPx * mix(0.024 + 0.012 * vAcc, 0.03 + 0.008 * uAdd + 0.1 * vSpark, vRing) / -mv.z, 1.6);
      }`,
    fragmentShader: `
      uniform vec3 uInk, uHot; uniform float uAdd; varying float vAcc, vFly, vRing, vSpark;
      void main() { float d = length(gl_PointCoord - 0.5);
        float dot = (1.0 - smoothstep(0.32, 0.5, d)) * mix(0.82, 0.5, clamp(vFly, 0.0, 1.0));
        float glow = exp(-d * d * 18.0) * mix(mix(0.8, 0.42, uAdd), 1.0, vSpark);
        float a = mix(dot, glow, vRing); if (a < 0.02) discard;
        gl_FragColor = vec4(mix(uInk, uHot, clamp(vAcc, 0.0, 1.0)) * a, a * (1.0 - uAdd * vRing)); }`,
  }));
  points.frustumCulled = false; cloud.add(points);

  const colours = () => { const css = getComputedStyle(document.documentElement);
    uni.uInk.value.set(css.getPropertyValue('--ink').trim() || '#0e0e0e'); uni.uHot.value.set(css.getPropertyValue('--hot-ink').trim() || '#1f45ff');
    const k = uni.uInk.value; uni.uAdd.value = (k.r + k.g + k.b) / 3 > 0.4 ? 1 : 0;                            // light ink means a dark page
    // Added light needs something to add to: Chrome drops colour that has no alpha on a see-through canvas. So on a
    // dark page the canvas is filled with the page's own colour; on a light page it stays see-through.
    if (uni.uAdd.value) renderer.setClearColor(css.getPropertyValue('--paper').trim() || '#0c0c0c', 1); else renderer.setClearColor(0x000000, 0);
    dirty = true; };
  document.addEventListener('es-theme', () => requestAnimationFrame(colours));

  const stops = steps.length, last = stops - 1;   // one stop per step in the list; the shapes past the last step are built but never reached
  let dirty = true, visible = true, s = 0, target = 0, turn = 0, W = 0, H = 0, picked = -2;
  const q = new URLSearchParams(location.search).get('e3'), held = q === null ? null : Math.min(last, Math.max(0, +q || 0));   // ?e3=2 holds the third shape (for checking)
  if (held !== null) { target = s = held; }
  function fit() {
    const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h || (w === W && h === H)) return;
    W = w; H = h; renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); renderer.setSize(w, h, false);
    camera.aspect = w / h; camera.fov = w / h < 0.9 ? 38 : 30; camera.updateProjectionMatrix();
    uni.uPx.value = renderer.getDrawingBufferSize(new THREE.Vector2()).y / (2 * Math.tan(camera.fov * Math.PI / 360)); dirty = true;
  }
  new ResizeObserver(fit).observe(canvas);
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; }, { rootMargin: '80px' }).observe(root);
  const mark = (i) => { if (i === picked) return; picked = i; steps.forEach((b, k) => b.setAttribute('aria-pressed', String(k === i))); };
  const span = () => Math.max(root.offsetHeight - innerHeight, 1);
  steps.forEach((b, i) => b.addEventListener('click', () => {
    if (reduce || span() < 40) { target = i; mark(i); return; }                 // not pinned: just show that shape
    scrollTo({ top: root.getBoundingClientRect().top + scrollY + span() * (i + 0.3) / stops, behavior: 'smooth' });
  }));
  const ss = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

  function frame(now) {
    requestAnimationFrame(frame);
    if (!visible || document.hidden) return;
    fit();
    const pinned = !reduce && span() > 40 && held === null;
    if (pinned) {                                                              // scroll through the section: one stop per step, one turn
      const p = Math.min(1, Math.max(0, -root.getBoundingClientRect().top / span())), f = p * stops, i = Math.min(last, Math.floor(f));
      target = i < last ? i + ss(0.58, 0.98, f - i) : last; turn = p * Math.PI * 2;
      mark(Math.round(target));                                                 // step 00 is the engine itself
    }
    if (Math.abs(target - s) > 1e-4) { s += (target - s) * (reduce ? 1 : 0.12); dirty = true; }
    if (!reduce) dirty = true;
    if (!dirty) return;
    dirty = false;
    const t = reduce ? 0 : now / 1000;
    uni.uS.value = s; uni.uT.value = t;
    cloud.rotation.y = 0.62 + turn + t * 0.16;
    renderer.render(scene, camera);
  }
  colours(); fit(); mark(held === null ? 0 : Math.round(held)); requestAnimationFrame(frame);
}
engine3();
