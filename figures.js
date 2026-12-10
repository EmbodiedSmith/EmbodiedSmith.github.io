// Particle figures for the three embodiments, in the same hand as the home page's "One engine" cloud: each
// <canvas class="pfig" data-fig="arm|bimanual|mobile"> gets a small cloud of points that turns slowly.
// Plain 2D canvas, no library. The robots are generic shapes of our own: links, joints, a two-finger gripper.
// build.py inlines this file into the Envs page.
(() => {
  const canvases = [...document.querySelectorAll('canvas.pfig')];
  if (!canvases.length) return;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, jit = (k) => (rnd() - 0.5) * k;
  const TAU = Math.PI * 2;

  function cloud(build) {
    const out = [];
    const P = (x, y, z, h = 0) => out.push(x, y, z, h);
    const line = (a, b, n, h = 0, j = 0.004) => { for (let i = 0; i < n; i++) { const t = (i + rnd()) / n; P(a[0] + (b[0] - a[0]) * t + jit(j), a[1] + (b[1] - a[1]) * t + jit(j), a[2] + (b[2] - a[2]) * t + jit(j), h); } };
    const ball = (c, r, n, h = 0) => { for (let i = 0; i < n; i++) { const y = 1 - 2 * rnd(), q = Math.sqrt(1 - y * y), a = rnd() * TAU; P(c[0] + Math.cos(a) * q * r, c[1] + y * r, c[2] + Math.sin(a) * q * r, h); } };
    const tube = (a, b, r, n, h = 0) => {                         // points on a cylinder round the segment a-b
      const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], L = Math.hypot(...d) || 1, u = d.map((v) => v / L);
      const s = Math.abs(u[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0];
      let e = [u[1] * s[2] - u[2] * s[1], u[2] * s[0] - u[0] * s[2], u[0] * s[1] - u[1] * s[0]]; const el = Math.hypot(...e); e = e.map((v) => v / el);
      const f = [u[1] * e[2] - u[2] * e[1], u[2] * e[0] - u[0] * e[2], u[0] * e[1] - u[1] * e[0]];
      for (let i = 0; i < n; i++) { const t = rnd(), g = rnd() * TAU, c = Math.cos(g) * r, w = Math.sin(g) * r; P(a[0] + d[0] * t + e[0] * c + f[0] * w, a[1] + d[1] * t + e[1] * c + f[1] * w, a[2] + d[2] * t + e[2] * c + f[2] * w, h); }
    };
    const disc = (c, r, n, h = 0, rim = 0.5) => { for (let i = 0; i < n; i++) { const a = rnd() * TAU, q = rnd() < rim ? r : Math.sqrt(rnd()) * r; P(c[0] + Math.cos(a) * q, c[1], c[2] + Math.sin(a) * q, h); } };
    const wheel = (c, r, n) => { for (let i = 0; i < n; i++) { const a = rnd() * TAU, q = rnd() < 0.7 ? r : rnd() * r; P(c[0] + Math.cos(a) * q, c[1] + Math.sin(a) * q, c[2] + jit(0.03)); } };
    const box = (c, s, n, h = 0, fill = 0) => {                   // c is the centre of the bottom face
      const [x0, y0, z0, x1, y1, z1] = [c[0] - s[0] / 2, c[1], c[2] - s[2] / 2, c[0] + s[0] / 2, c[1] + s[1], c[2] + s[2] / 2];
      for (const y of [y0, y1]) { line([x0, y, z0], [x1, y, z0], n, h); line([x1, y, z0], [x1, y, z1], n, h); line([x1, y, z1], [x0, y, z1], n, h); line([x0, y, z1], [x0, y, z0], n, h); }
      for (const [x, z] of [[x0, z0], [x1, z0], [x1, z1], [x0, z1]]) line([x, y0, z], [x, y1, z], n, h);
      for (let i = 0; i < fill; i++) P(x0 + rnd() * s[0], y1, z0 + rnd() * s[2], h);
    };
    const arm = (pts, r = 0.042) => {                             // links and joints, then a two-finger gripper past the last point
      for (let i = 0; i < pts.length - 1; i++) { tube(pts[i], pts[i + 1], r, 150); ball(pts[i + 1], r * 1.5, 50); }
      const a = pts[pts.length - 2], b = pts[pts.length - 1], d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], L = Math.hypot(...d), u = d.map((v) => v / L);
      const s = Math.abs(u[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0]; let e = [u[1] * s[2] - u[2] * s[1], u[2] * s[0] - u[0] * s[2], u[0] * s[1] - u[1] * s[0]]; const el = Math.hypot(...e); e = e.map((v) => v / el);
      for (const k of [-1, 1]) { const p = [b[0] + e[0] * 0.06 * k, b[1] + e[1] * 0.06 * k, b[2] + e[2] * 0.06 * k]; line(b, p, 14); line(p, [p[0] + u[0] * 0.11, p[1] + u[1] * 0.11, p[2] + u[2] * 0.11], 22); }
    };
    build({ P, line, ball, tube, disc, wheel, box, arm });
    return new Float32Array(out);
  }

  const FIG = {
    arm: () => cloud(({ line, ball, tube, disc, box, arm }) => {  // one arm bolted to a table, reaching for a cube
      box([0, -0.05, 0], [1.3, 0.05, 0.8], 46, 0, 260);
      for (const [x, z] of [[-0.6, -0.35], [0.6, -0.35], [0.6, 0.35], [-0.6, 0.35]]) line([x, -0.05, z], [x, -0.5, z], 26);
      tube([-0.36, 0, 0], [-0.36, 0.1, 0], 0.11, 120); disc([-0.36, 0.1, 0], 0.11, 60);
      arm([[-0.36, 0.1, 0], [-0.36, 0.42, 0], [-0.1, 0.8, 0.04], [0.28, 0.62, 0.06], [0.36, 0.34, 0.06]]);
      box([0.36, 0, 0.06], [0.11, 0.11, 0.11], 16, 1, 40);
      disc([0.1, 0.002, -0.22], 0.1, 70, 1, 1);
    }),
    bimanual: () => cloud(({ line, ball, tube, disc, box, arm }) => {   // a column with two arms carrying one box between them
      tube([0, -0.5, 0], [0, -0.42, 0], 0.2, 150); disc([0, -0.42, 0], 0.2, 70);
      tube([0, -0.42, 0], [0, 0.42, 0], 0.06, 260);
      tube([-0.24, 0.42, 0], [0.24, 0.42, 0], 0.05, 150); ball([-0.24, 0.42, 0], 0.07, 50); ball([0.24, 0.42, 0], 0.07, 50);
      box([0, 0.5, 0], [0.2, 0.09, 0.1], 14); ball([-0.05, 0.545, 0.05], 0.022, 16, 1); ball([0.05, 0.545, 0.05], 0.022, 16, 1);
      arm([[-0.24, 0.42, 0], [-0.44, 0.14, 0.14], [-0.3, 0.0, 0.42], [-0.23, 0.0, 0.52]]);
      arm([[0.24, 0.42, 0], [0.44, 0.14, 0.14], [0.3, 0.0, 0.42], [0.23, 0.0, 0.52]]);
      box([0, -0.1, 0.6], [0.4, 0.2, 0.22], 26, 1, 70);
    }),
    mobile: () => cloud(({ P, line, ball, tube, disc, wheel, box, arm }) => {   // a wheeled base with an arm, and the path it drove
      box([0, -0.4, 0], [0.62, 0.2, 0.44], 34, 0, 150);
      for (const [x, z] of [[-0.22, -0.25], [0.22, -0.25], [0.22, 0.25], [-0.22, 0.25]]) wheel([x, -0.41, z], 0.09, 70);
      tube([-0.12, -0.2, 0], [-0.12, 0.26, 0], 0.055, 200);
      arm([[-0.12, 0.26, 0], [0.04, 0.56, 0.02], [0.36, 0.44, 0.04], [0.47, 0.2, 0.04]]);
      ball([0.47, 0.03, 0.04], 0.05, 60, 1);
      for (let i = 0; i < 26; i++) { const t = i / 25, x = -0.35 - t * 0.7, z = Math.sin(t * 2.6) * 0.36; disc([x, -0.5, z], 0.014, 7, 1, 0); }   // where it came from
      disc([0, -0.5, 0], 1.08, 220, 0, 1);
    }),
  };

  let ink = '#0e0e0e', hot = '#1f45ff';
  const colours = () => { const css = getComputedStyle(document.documentElement); ink = css.getPropertyValue('--ink').trim() || ink; hot = css.getPropertyValue('--hot-ink').trim() || hot; items.forEach((it) => { it.dirty = true; }); };
  const items = canvases.map((canvas) => {
    const make = FIG[canvas.dataset.fig]; if (!make) return null;
    const it = { canvas, ctx: canvas.getContext('2d'), pts: make(), seen: false, dirty: true, w: 0, h: 0, turn: +canvas.dataset.turn || 0 };
    new IntersectionObserver((es) => { it.seen = es[0].isIntersecting; it.dirty = true; }, { rootMargin: '60px' }).observe(canvas);
    return it;
  }).filter(Boolean);
  document.addEventListener('es-theme', () => requestAnimationFrame(colours));

  function draw(it, t) {
    const { canvas, ctx, pts } = it, dpr = Math.min(devicePixelRatio || 1, 2), w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
    if (!w || !h) return;
    if (w !== it.w || h !== it.h) { canvas.width = it.w = w; canvas.height = it.h = h; }
    ctx.clearRect(0, 0, w, h);
    const a = it.turn + t * 0.28, ca = Math.cos(a), sa = Math.sin(a), ce = Math.cos(0.3), se = Math.sin(0.3);
    const unit = Math.min(w / 2.5, h / 1.22), r = Math.max(1, 1.05 * dpr), D = 6;
    for (const pass of [0, 1]) {
      ctx.fillStyle = pass ? hot : ink; ctx.globalAlpha = pass ? 0.95 : 0.78; ctx.beginPath();
      for (let i = 0; i < pts.length; i += 4) {
        if ((pts[i + 3] > 0.5) !== !!pass) continue;
        const x = pts[i] * ca + pts[i + 2] * sa, z = -pts[i] * sa + pts[i + 2] * ca, y = pts[i + 1] * ce - z * se, zv = pts[i + 1] * se + z * ce, k = D / (D - zv);
        const sx = w / 2 + x * k * unit, sy = h * 0.5 - (y + 0.02) * k * unit, q = r * k * (pass ? 1.25 : 1);
        ctx.moveTo(sx + q, sy); ctx.arc(sx, sy, q, 0, TAU);
      }
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }
  function frame(now) {
    requestAnimationFrame(frame);
    if (document.hidden) return;
    for (const it of items) { if (!it.seen || (reduce && !it.dirty)) continue; it.dirty = false; draw(it, reduce ? 0 : now / 1000); }
  }
  new ResizeObserver(() => items.forEach((it) => { it.dirty = true; })).observe(document.documentElement);
  colours(); requestAnimationFrame(frame);
})();
