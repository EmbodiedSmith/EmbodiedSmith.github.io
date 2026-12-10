// ---------------------------------------------------------------- scenery: what stands between and around the rooms
// An architect's site model with real planting and traffic. The rooms are the detailed pieces, laid out as a town grid by
// layout() in world.html (TOWN). Round them: a centrepiece, benches and planters on the square plaza, lamp posts along
// the loop road, trees on the sidewalks and in the corner parks, cars on the loop, a robot on its rounds of the plaza,
// and streets of buildings beyond the outer rows. Nothing stands in front of a room's open side. Models, all in ROOM_BASE:
//   world_props.glb      lamp, bench, fern_a, fern_b (scanned CC0, Poly Haven; tools/world_assets/props.py)
//   world_trees.glb      tree_slender, tree_olive, tree_jacaranda, tree_fir (scanned CC0, Poly Haven; tools/world_assets/trees.py)
//   world_cars.glb       car_suv, car_sedan, car_hatchback, car_van (CC0, mint.gg; tools/world_assets/mint_cars.py)
//   world_buildings.glb  bld_<name>, footprints listed in BUILDINGS below            (tools/world_assets/cad/buildings.py)
//   world_robot.glb      robot: PAL TIAGo, home pose, front = local +z (Apache-2.0, mujoco_menagerie; tools/world_assets/robot.py)
// Each asset root holds one mesh per part role (<root>_<role>: body, bark, leaf, wall ...); every role is drawn with
// tinted(light, dark) so the theme switch reaches it. Trees and cars carry their own colour maps; their tint multiplies them. The asset GLBs are meshopt-compressed. They arrive after the first
// picture; everything else is drawn here.
// build.py inlines this file into world.html, so it shares that script's scope (scene, rooms, TOWN, WORLD_R, SHADOW…).
const ROAD_W = 3.2;                                   // half the road: two lanes
// species: scale to the page, crown radius from the trunk at that scale (m, the model's p90 times s)
const SPECIES = {
  olive: { s: 0.75, reach: 3.4 }, slender: { s: 0.6, reach: 1.8 }, jacaranda: { s: 0.55, reach: 2.4 }, fir: { s: 0.7, reach: 1.1 },
};
const TREE_TINT = { bark: [0xffffff, 0x55534e], leaf: [0xffffff, 0x5a6157] };   // [role]: [light, dark], times the scan's maps
// footprints in metres (x, z) and height, as built by buildings.py; placement needs them before the model arrives
const BUILDINGS = [
  { name: 'apt_white', w: 19.2, d: 12.7, h: 14.5 }, { name: 'office', w: 18.6, d: 14.5, h: 12.6 }, { name: 'house', w: 10.6, d: 9.5, h: 9.5 },
  { name: 'apt_loggia', w: 21.2, d: 13.6, h: 15.7 }, { name: 'cottage', w: 8.2, d: 7.5, h: 6.6 }, { name: 'terrace', w: 21.4, d: 9.3, h: 9.6 },
  { name: 'l_block', w: 18.2, d: 16.2, h: 11.5 },
];
const CAR_TINT = { body: [0xffffff, 0x8f9298] };      // times the model's colour map and the car's paint
// cars are the one physically based thing in the world: glossy paint and glass need something to reflect
let _carEnv = null;                                   // a soft studio room (three's RoomEnvironment), made once on first use
const carEnv = () => _carEnv || (_carEnv = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture);
const CAR_PAINT = [0xffffff, 0xc3c8d0, 0x4a4f58, 0x3d5cff, 0x9aa4b6, 0xeee9df];   // per car, multiplied with the colour map
const BLD_TINT = {
  wall: [0xf1f3f8, 0x1b1c20], roof: [0xdfe2e8, 0x232428], slate: [0x4a4f58, 0x2c2e33], clad: [0x3a3d44, 0x121316],
  glass: [0x8e9bb0, 0x2a3140], frame: [0x3a3e46, 0x55585f],
};
const ROBOT_TINT = {
  body: [0xf1f3f8, 0x8a8d94], metal: [0xb9bdc5, 0x5d6067], dark: [0x2a2c31, 0x17181b], accent: [0x1f45ff, 0x6f86ff],
};
const ROBOT_SHADOW = 1.0;                              // blob size (m) under the robot: its base is 0.54 m across
const scenery = { group: new THREE.Group(), mats: [], theme: 'light', rovers: [], cars: [], spin: [], glow: [], live: false };
scene.add(scenery.group);
const hemi = new THREE.HemisphereLight(0xffffff, 0x9499a3, 2.2), sun = new THREE.DirectionalLight(0xffffff, 2.0);
sun.position.set(-7, 12, 6); scene.add(hemi, sun);
scene.fog = new THREE.Fog(0xffffff, 46, 130);

function tinted(light, dark, Mat = THREE.MeshLambertMaterial, opts = {}) {
  const m = new Mat(opts); m.userData.tint = { light, dark };
  m.color.set(scenery.theme === 'dark' ? dark : light); scenery.mats.push(m); return m;
}
function sceneryTheme(name, paper) {
  const dark = name === 'dark';
  scenery.theme = name;
  scenery.mats.forEach((m) => { m.color.set(m.userData.tint[name]); if (m.envMap) m.envMapIntensity = dark ? 0.35 : 1; });
  scene.fog.color.set(paper);
  hemi.intensity = dark ? 1.5 : 2.5; hemi.groundColor.set(dark ? 0x202227 : 0xd0d4dc); sun.intensity = dark ? 1.1 : 1.5;
  scenery.glow.forEach((g) => { g.visible = dark; });
}

// a point on a rounded square (corner centres at ±c, corner radius rad), s metres along it; and the heading there.
// s runs up the +x side (+z), round (c, c), along the +z side (-x), and so on.
function loopAt(c, rad, s) {
  const L = 2 * c, arc = rad * Math.PI / 2, seg = L + arc, per = 4 * seg;
  s = ((s % per) + per) % per;
  const k = Math.floor(s / seg), u = s - k * seg;
  let x, z, dx, dz;
  if (u < L) { x = c + rad; z = -c + u; dx = 0; dz = 1; }
  else { const f = (u - L) / rad; x = c + rad * Math.cos(f); z = c + rad * Math.sin(f); dx = -Math.sin(f); dz = Math.cos(f); }
  for (let i = 0; i < k; i++) { [x, z] = [-z, x]; [dx, dz] = [-dz, dx]; }   // a quarter turn per side
  return [x, z, dx, dz];
}
const loopLength = (c, rad) => 8 * c + 2 * Math.PI * rad;

function furnish() {
  const { P, R, C, Rc, F, gaps } = TOWN, G = scenery.group;
  const gu = ground.material.uniforms; gu.uRF.value = F; gu.uN.value = 1; gu.uRoad.value = R; gu.uRoadW.value = ROAD_W; gu.uRc.value = Rc;
  let seed = 20261209; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const xz = (x, z, y = 0) => new THREE.Vector3(x, y, z);
  const o = new THREE.Object3D();
  const inst = (geom, mat, list) => {            // list of { p, ry, s: [x, y, z] }
    const m = new THREE.InstancedMesh(geom, mat, list.length);
    list.forEach((it, i) => { o.position.copy(it.p); o.rotation.set(it.rx || 0, it.ry || 0, 0); o.scale.set(...it.s); o.updateMatrix(); m.setMatrixAt(i, o.matrix); });
    m.instanceMatrix.needsUpdate = true; G.add(m); return m;
  };
  const BOX = new THREE.BoxGeometry(1, 1, 1), CYL = new THREE.CylinderGeometry(1, 1, 1, 14), BALL = new THREE.IcosahedronGeometry(1, 1), FLAT = new THREE.PlaneGeometry(1, 1);
  const mBlock = tinted(0xf1f3f8, 0x17181b), mWood = tinted(0x3f4147, 0x74777e), mStone = tinted(0xe3e6ec, 0x202227), mShell = tinted(0xf8f9fc, 0xd9dce2);
  const mEdge = tinted(0x0a0a0b, 0xf4f5f7, THREE.LineBasicMaterial, { transparent: true, opacity: 0.16 });
  const mHot = tinted(0x1f45ff, 0x8fa2ff, THREE.MeshBasicMaterial), mBulb = tinted(0xffffff, 0xffe2ae, THREE.MeshBasicMaterial, { fog: false });
  const blob = (round) => new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, uniforms: { uA: SHADOW },
    vertexShader: `varying vec2 vU; varying float vD; void main() { vU = uv * 2.0 - 1.0; vec4 w = modelMatrix * instanceMatrix * vec4(position, 1.0); vD = distance(w.xyz, cameraPosition); gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `varying vec2 vU; varying float vD; uniform float uA;
      void main() { vec2 q = abs(vU); float a = ${round ? '1.0 - smoothstep(0.25, 1.0, length(q))' : '(1.0 - smoothstep(0.62, 1.0, q.x)) * (1.0 - smoothstep(0.62, 1.0, q.y))'};
        gl_FragColor = vec4(0.03, 0.03, 0.04, uA * a * (1.0 - smoothstep(46.0, 120.0, vD))); }`,
  });
  const shadows = (list, round) => { const m = inst(FLAT, blob(round), list.map((it) => ({ p: new THREE.Vector3(it.p.x, 0.011, it.p.z), rx: -Math.PI / 2, ry: 0, s: it.s }))); m.renderOrder = -1; return m; };

  // where things may not stand: in a room, in front of an open side, on the road, on the walking routes (see route())
  const roadD = (p) => { const qx = Math.abs(p.x) - C, qz = Math.abs(p.z) - C; return Math.hypot(Math.max(qx, 0), Math.max(qz, 0)) + Math.min(Math.max(qx, qz), 0) - Rc; };
  const inRoom = (p, m) => rooms.some((r) => { const l = r.group.worldToLocal(p.clone()); return Math.abs(l.x) < r.size.x / 2 + m && Math.abs(l.z) < r.size.z / 2 + m; });
  const facing = (p, m) => rooms.some((r) => { const l = r.group.worldToLocal(p.clone()); return Math.abs(l.x) < r.size.x / 2 + m && l.z > 0 && l.z < r.size.z / 2 + 5; });
  const onPath = (p) => { const ax = Math.abs(p.x), az = Math.abs(p.z);
    return (Math.abs(ax - az) < 2 && ax > P - 2 && ax < F + 1) || Math.abs(Math.max(ax, az) - (F - 1.5)) < 1.1; };
  const onPlaza = (p, m = 0) => Math.max(Math.abs(p.x), Math.abs(p.z)) < P + m;

  // ---- the plaza: a centrepiece on a plinth (a turning cloud of points inside three rings), benches facing it
  G.add(new THREE.Mesh(new THREE.CylinderGeometry(1.3, 1.42, 0.26, 56), mStone).translateY(0.13));
  G.add(new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.58, 0.46, 40), mStone).translateY(0.49));
  G.add(new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 0.5, 8), mWood).translateY(0.97));
  const core = new THREE.Group(); core.position.y = 2.02; G.add(core);
  { const n = 1100, pos = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { const y = 1 - 2 * (i + 0.5) / n, r = Math.sqrt(1 - y * y), a = i * 2.399963; pos.set([Math.cos(a) * r * 0.8, y * 0.8, Math.sin(a) * r * 0.8], i * 3); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const cloud = new THREE.Points(g, tinted(0x1f45ff, 0x9fb0ff, THREE.PointsMaterial, { size: 0.045, sizeAttenuation: true })); core.add(cloud); scenery.spin.push([cloud, 0, 0.32, 0]);
    const mLine = tinted(0x0a0a0b, 0xf4f5f7, THREE.LineBasicMaterial, { transparent: true, opacity: 0.6 });
    [[1.02, 0.5, 0.2, 0.21], [1.16, -0.9, 0.5, -0.16], [1.3, 1.35, -0.3, 0.12]].forEach(([r, tx, tz, w]) => {
      const pts = []; for (let i = 0; i < 96; i++) { const a = i / 96 * Math.PI * 2; pts.push(new THREE.Vector3(Math.cos(a) * r, 0, Math.sin(a) * r)); }
      const ring = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts), mLine), tilt = new THREE.Group();
      tilt.rotation.set(tx, 0, tz); tilt.add(ring); core.add(tilt); scenery.spin.push([ring, 0, w, 0]);
    }); }
  const round = [], rect = [], benches = [], pots = [], rims = [], ferns = [];
  const bench = (p, look) => { benches.push({ p, ry: Math.atan2(look.x - p.x, look.z - p.z), s: [1, 1, 1] }); rect.push({ p, s: [2.9, 1.3, 1] }); };
  const planter = (p, ry) => { pots.push({ p: p.clone().setY(0.2), ry, s: [0.92, 0.4, 0.5] }); rims.push({ p: p.clone().setY(0.41), ry, s: [0.98, 0.03, 0.56] });
    ferns.push({ p: p.clone().setY(0.4), ry: ry + rnd() * 3, s: [0.82, 0.9, 0.82] }); rect.push({ p, s: [1.7, 1.2, 1] }); };
  const BR = Math.min(3.6, P * 0.42);                  // benches on the diagonals round the centrepiece
  for (let i = 0; i < 4; i++) { const a = Math.PI / 4 + i * Math.PI / 2; bench(xz(Math.sin(a) * BR, Math.cos(a) * BR), xz(0, 0)); }
  for (const [sx, sz] of [[1, 1], [-1, 1], [-1, -1], [1, -1]]) {      // planters at the plaza's corners, either side of the way out
    planter(xz(sx * (P - 0.9), sz * (P - 2.7)), Math.PI / 2); planter(xz(sx * (P - 2.7), sz * (P - 0.9)), 0); }

  // ---- lamps: between the inner rooms on the plaza; along both kerbs of the loop; never in front of a room or on a walk
  const lamps = [], free = (p, m) => !inRoom(p, m) && !facing(p, 0.2) && !lamps.some((l) => l.distanceTo(p) < 5);
  gaps.filter((g) => g.front === P).forEach((g) => { const [n, t] = sideAxes(g.a); lamps.push(n.clone().multiplyScalar(P - 0.4).addScaledVector(t, g.u)); });
  for (const [off, step] of [[-(ROAD_W + 0.6), 12], [ROAD_W + 0.6, 4]]) {
    const rad = Rc + off, per = loopLength(C, rad); let last = -1e9;
    for (let s = 0; s < per; s += 1) { if (s - last < (off > 0 ? 10 : step)) continue;
      const [x, z] = loopAt(C, rad, s), p = xz(x, z); if (onPath(p) || !free(p, 0.35)) continue; lamps.push(p); last = s; }
  }
  const LAMP = 0.9, LAMP_Y = 3.27 * LAMP;                                  // the scanned post is 3.9 m; its lantern sits at 3.27 m
  lamps.forEach((p) => round.push({ p, s: [0.9, 0.9, 1] }));
  { // at night each lamp throws a pool of warm light on the ground and carries a small halo
    const pool = inst(FLAT, new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: `varying vec2 vU; varying float vD; void main() { vU = uv * 2.0 - 1.0; vec4 w = modelMatrix * instanceMatrix * vec4(position, 1.0); vD = distance(w.xyz, cameraPosition); gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: `varying vec2 vU; varying float vD; void main() { float a = pow(max(1.0 - length(vU), 0.0), 2.2); gl_FragColor = vec4(vec3(1.0, 0.8, 0.52) * a * 0.34 * (1.0 - smoothstep(46.0, 120.0, vD)), 1.0); }`,
    }), lamps.map((p) => ({ p: new THREE.Vector3(p.x, 0.014, p.z), rx: -Math.PI / 2, s: [7.5, 7.5, 1] })));
    const hc = document.createElement('canvas'); hc.width = hc.height = 64;
    const hx = hc.getContext('2d'), hg = hx.createRadialGradient(32, 32, 0, 32, 32, 32);
    hg.addColorStop(0, 'rgba(255,226,170,1)'); hg.addColorStop(0.25, 'rgba(255,200,130,.45)'); hg.addColorStop(1, 'rgba(255,190,120,0)');
    hx.fillStyle = hg; hx.fillRect(0, 0, 64, 64);
    const halo = new THREE.Points(new THREE.BufferGeometry().setFromPoints(lamps.map((p) => p.clone().setY(LAMP_Y))),
      new THREE.PointsMaterial({ map: new THREE.CanvasTexture(hc), size: 1.5, sizeAttenuation: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
    G.add(halo); scenery.glow.push(pool, halo);
    scenery.glow.forEach((g) => { g.visible = scenery.theme === 'dark'; });
  }

  // ---- corner parks: past each corner of the road, a bench either side of the walk across, facing it
  for (const [sx, sz] of [[1, 1], [-1, 1], [-1, -1], [1, -1]]) {
    const k = (C + (Rc + ROAD_W) / Math.SQRT2 + F - 1.5) / 2 + 0.4, mid = xz(sx * k, sz * k);
    for (const side of [-1, 1]) { const p = xz(mid.x + side * sx * 2.4, mid.z - side * sz * 2.4); if (!inRoom(p, 0.8)) bench(p, mid); }
  }
  inst(BOX, mStone, pots); inst(BOX, mStone, rims);

  // ---- the town beyond: along each side, rows of buildings pushed out until they clear the rooms and each other;
  // each side keeps to its own quarter (|along| < out), so the four sides meet at the diagonals
  const blocks = [], hitsRoom = (x, z, w, d, m) => rooms.some((r) => {
    const sw = Math.abs(r.front.x) > 0.5, hx = (sw ? r.size.z : r.size.x) / 2, hz = (sw ? r.size.x : r.size.z) / 2;
    return Math.abs(r.group.position.x - x) < hx + w / 2 + m && Math.abs(r.group.position.z - z) < hz + d / 2 + m; });
  const clear = (x, z, w, d) => !hitsRoom(x, z, w, d, 2.6) && !blocks.some((b) => Math.abs(b.x - x) < (b.w + w) / 2 + 2.4 && Math.abs(b.z - z) < (b.d + d) / 2 + 2.4);
  SIDE_A.forEach((a) => {
    const [n, t] = sideAxes(a), along = Math.abs(n.x) > 0.5;          // along: the side runs along z, so footprints turn
    for (let ring = 0; ring < 3; ring++) {
      const v0 = F + 9 + ring * 21;
      for (let u = -v0 - 6; u < v0 + 6;) {
        const ty = BUILDINGS[Math.floor(rnd() * BUILDINGS.length)];
        if (ring === 0 && ty.h > 12) continue;                                   // the tall ones stand back
        const turn = rnd() < 0.25, bw = turn ? ty.d : ty.w, bd = turn ? ty.w : ty.d;   // along the side, across it
        const uc = u + bw / 2; let placed = false;
        for (let v = v0 + bd / 2; v < v0 + bd / 2 + 18 && !placed; v += 0.5) {
          if (Math.abs(uc) + bw / 2 > v - bd / 2 + 3) break;                    // outside this side's quarter
          const c = n.clone().multiplyScalar(v).addScaledVector(t, uc), w = along ? bd : bw, d = along ? bw : bd;
          if (Math.abs(roadD(c)) < ROAD_W + Math.max(w, d) / 2 + 2 || !clear(c.x, c.z, w, d)) continue;
          blocks.push({ x: Math.round(c.x * 2) / 2, z: Math.round(c.z * 2) / 2, w, d, h: ty.h, t: ty, ry: a + Math.PI + (turn ? Math.PI / 2 : 0) }); placed = true;
        }
        u += placed ? bw + 2.6 + rnd() * 3 : 3;
      }
    }
  });
  blocks.forEach((b) => rect.push({ p: new THREE.Vector3(b.x, 0, b.z), s: [b.w + 3.2, b.d + 3.2, 1] }));
  const inBlock = (p, m = 1.2) => blocks.some((b) => Math.abs(b.x - p.x) < b.w / 2 + m && Math.abs(b.z - p.z) < b.d / 2 + m);

  // ---- trees: jacarandas behind the inner rooms and in the plaza's corner ways, slender trees on the kerbs,
  // olives, jacarandas and firs in the corner parks, groves among the buildings beyond
  const trees = [];
  const plant = (p, k, sp) => {
    const reach = SPECIES[sp].reach * k;
    if (onPlaza(p, 0.6) || Math.abs(roadD(p)) < ROAD_W + 0.5 || onPath(p) || inRoom(p, reach * 0.9) || facing(p, reach * 0.6) || inBlock(p)
      || lamps.some((l) => l.distanceTo(p) < 1.4) || benches.some((b) => b.p.distanceTo(p) < 1.8) || trees.some((t) => t.p.distanceTo(p) < (reach + t.reach) * 0.8)) return;
    trees.push({ p, k, sp, reach, ry: rnd() * Math.PI * 2 });
  };
  for (const [off, sp, step] of [[-(ROAD_W + 1.0), 'jacaranda', 2.5], [ROAD_W + 1.1, 'slender', 2.5]]) {
    const rad = Rc + off, per = loopLength(C, rad);
    for (let s = 0; s < per; s += step) { const [x, z] = loopAt(C, rad, s); plant(xz(x, z), 0.8 + rnd() * 0.3, sp); }
  }
  for (const [sx, sz] of [[1, 1], [-1, 1], [-1, -1], [1, -1]]) {           // the plaza's corner ways and the parks past the road
    for (let n = 0; n < 260; n++) { const x = sx * (P - 2 + rnd() * (F - P + 14)), z = sz * (P - 2 + rnd() * (F - P + 14)), u = rnd();
      plant(xz(x, z), 0.75 + rnd() * 0.4, Math.max(Math.abs(x), Math.abs(z)) < R ? 'jacaranda' : u < 0.45 ? 'olive' : u < 0.75 ? 'jacaranda' : 'fir'); }
  }
  const reachOut = F + 80;
  for (let n = 0; n < 2600 && trees.length < 340; n++) {
    const x = (rnd() * 2 - 1) * reachOut, z = (rnd() * 2 - 1) * reachOut, u = rnd();
    if (Math.hypot(x, z) > reachOut) continue;
    plant(xz(x, z), 0.85 + rnd() * 0.45, u < 0.5 ? 'olive' : u < 0.8 ? 'fir' : 'slender');
  }
  shadows(round, true); shadows(rect, false);
  shadows(trees.map((t) => ({ p: t.p, s: [t.reach * 2.3, t.reach * 2.3, 1] })), true);

  // one InstancedMesh per part role of each asset root, e.g. tree_olive_leaf
  const parts = (gltf, root) => { const out = {}; gltf.scene.getObjectByName(root)?.traverse((o) => {
    if (o.isMesh) out[o.name.slice(root.length + 1).replace(/_\d+$/, '')] = o; }); return out; };
  const instParts = (gltf, root, tint, list, opts = () => ({}), Mat = () => THREE.MeshLambertMaterial) => {
    const ms = [];
    Object.entries(parts(gltf, root)).forEach(([role, o]) => {
      const [l, d] = tint[role] || [0xcccccc, 0x333333];
      o.updateWorldMatrix(true, false);
      ms.push(Object.assign(inst(o.geometry.clone().applyMatrix4(o.matrixWorld), tinted(l, d, Mat(role), opts(role)), list), { role }));
    });
    return ms;
  };
  loadGLB(ROOM_BASE + 'world_trees.glb').then((gltf) => {
    Object.keys(SPECIES).forEach((sp) => {
      const mine = trees.filter((t) => t.sp === sp), s = SPECIES[sp].s;
      const src = parts(gltf, 'tree_' + sp);
      if (mine.length) instParts(gltf, 'tree_' + sp, TREE_TINT, mine.map((t) => ({ p: t.p, ry: t.ry, s: [t.k * s, t.k * s, t.k * s] })),
        (role) => ({ map: src[role].material.map, ...(role === 'leaf' && { alphaTest: 0.5, alphaToCoverage: true, side: THREE.DoubleSide }) }));
    });
    dirty = true;
  }).catch(() => {});

  loadGLB(ROOM_BASE + 'world_buildings.glb').then((gltf) => {
    const edges = [], v = new THREE.Vector3(), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), one = new THREE.Vector3(1, 1, 1);
    BUILDINGS.forEach((t) => {
      const mine = blocks.filter((b) => b.t === t);
      if (!mine.length) return;
      instParts(gltf, 'bld_' + t.name, BLD_TINT, mine.map((b) => ({ p: new THREE.Vector3(b.x, 0, b.z), ry: b.ry, s: [1, 1, 1] })),
        (role) => ({ side: role === 'glass' || role === 'frame' ? THREE.DoubleSide : THREE.FrontSide })).forEach((im) => {
        if (!['wall', 'roof', 'slate', 'clad'].includes(im.role)) return;
        const e = new THREE.EdgesGeometry(im.geometry, 25).attributes.position;     // hairlines on the outline, like a site model
        mine.forEach((b) => { m4.compose(new THREE.Vector3(b.x, 0, b.z), q.setFromAxisAngle(THREE.Object3D.DEFAULT_UP, b.ry), one);
          for (let i = 0; i < e.count; i++) { v.fromBufferAttribute(e, i).applyMatrix4(m4); edges.push(v.x, v.y, v.z); } });
      });
    });
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(edges, 3)); G.add(new THREE.LineSegments(g, mEdge));
    dirty = true;
  }).catch(() => {});

  // ---- the scanned props: lamp posts, benches, ferns
  loadGLB(ROOM_BASE + 'world_props.glb').then((gltf) => {
    gltf.scene.updateMatrixWorld(true);
    const put = (name, list, skin) => gltf.scene.getObjectByName(name)?.traverse((o) => {
      if (!o.isMesh) return;
      const g = o.geometry.clone().applyMatrix4(o.matrixWorld), map = o.material.map; if (map) map.anisotropy = 4;
      inst(g, skin(o.material, map), list);
    });
    const lit = (light, dark, opts = {}) => (src, map) => tinted(light, dark, THREE.MeshLambertMaterial, { map, side: THREE.DoubleSide, ...opts });
    const lampSkin = (src, map) => /glass/.test(src.name) ? new THREE.MeshBasicMaterial({ color: 0xfff4dc, transparent: true, opacity: 0.22, depthWrite: false, side: THREE.DoubleSide })
      : /bulb/.test(src.name) ? mBulb : lit(0xffffff, 0xa3a39c)(src, map);
    put('lamp', lamps.map((p) => ({ p, ry: Math.atan2(p.x, p.z), s: [LAMP, LAMP, LAMP] })), lampSkin);
    put('bench', benches, lit(0xffffff, 0x8f8f88));
    put('fern_a', ferns.filter((f, i) => i % 2 === 0), lit(0xffffff, 0x6f736c, { alphaTest: 0.5, alphaToCoverage: true }));
    put('fern_b', ferns.filter((f, i) => i % 2 === 1), lit(0xffffff, 0x6f736c, { alphaTest: 0.5, alphaToCoverage: true }));
    dirty = true;
  }).catch(() => {});

  // ---- a robot on its rounds of the plaza: a primitive cart until (or unless) the TIAGo model arrives
  const rover = () => { const g = new THREE.Group();
    g.add(new THREE.Mesh(BOX, mWood).translateY(0.1)); g.children[0].scale.set(0.5, 0.1, 0.7);
    g.add(new THREE.Mesh(BOX, mShell).translateY(0.27)); g.children[1].scale.set(0.44, 0.24, 0.62);
    g.add(new THREE.Mesh(CYL, mWood).translateY(0.53)); g.children[2].scale.set(0.014, 0.28, 0.014);
    g.add(new THREE.Mesh(BALL, mHot).translateY(0.7)); g.children[3].scale.setScalar(0.065);
    G.add(g); return g; };
  scenery.rovers.push({ g: rover(), r: P * 0.6, a0: 1.2, w: 0.42 / (P * 0.6) });
  scenery.roverShadow = inst(FLAT, blob(true), [{ p: new THREE.Vector3(), rx: -Math.PI / 2, s: [ROBOT_SHADOW, ROBOT_SHADOW, 1] }]);
  scenery.roverShadow.renderOrder = -1;
  loadGLB(ROOM_BASE + 'world_robot.glb').then((gltf) => {
    scenery.rovers.forEach(({ g }) => {
      g.clear();
      Object.entries(parts(gltf, 'robot')).forEach(([role, o]) => {
        const [l, d] = ROBOT_TINT[role] || [0xcccccc, 0x333333];
        o.updateWorldMatrix(true, false);
        g.add(new THREE.Mesh(o.geometry.clone().applyMatrix4(o.matrixWorld), tinted(l, d)));
      });
    });
    dirty = true;
  }).catch(() => {});

  // ---- cars: two lanes, each at one steady speed with even gaps, so nobody ever catches up
  const lanes = [{ o: ROAD_W / 2, v: 3.4 }, { o: -ROAD_W / 2, v: -2.8 }];       // offset from the centre line (m), speed (m/s; the sign is the direction)
  lanes.forEach((ln, li) => { const rad = Rc + ln.o, L = loopLength(C, rad), n = Math.max(3, Math.round(L / 26));
    for (let i = 0; i < n; i++) scenery.cars.push({ rad, v: ln.v, s0: (i + rnd() * 0.35) / n * L, type: (i + li * 2) % 4, paint: CAR_PAINT[(i * 5 + li * 3) % CAR_PAINT.length] }); });
  scenery.loopC = C;
  loadGLB(ROOM_BASE + 'world_cars.glb').then((gltf) => {
    const types = ['suv', 'sedan', 'hatchback', 'van'];
    scenery.carTypes = types.map((ty, ti) => {
      const mine = scenery.cars.filter((c) => c.type === ti);
      mine.forEach((c, j) => { c.j = j; });
      const box = new THREE.Box3().setFromObject(gltf.scene.getObjectByName('car_' + ty));
      const src = parts(gltf, 'car_' + ty).body.material;   // one textured mesh: colour and ORM maps
      if (src.map) src.map.anisotropy = 8;                  // the cars are mostly seen at a glancing angle
      const ms = instParts(gltf, 'car_' + ty, CAR_TINT, mine.map(() => ({ p: new THREE.Vector3(), s: [1, 1, 1] })),
        () => ({ envMap: carEnv(), map: src.map, roughnessMap: src.roughnessMap, metalnessMap: src.metalnessMap,
          roughness: src.roughness, metalness: src.metalness }), () => THREE.MeshStandardMaterial);
      ms.forEach((im) => mine.forEach((c, j) => im.setColorAt(j, new THREE.Color(c.paint))));
      const sh = inst(FLAT, blob(false), mine.map(() => ({ p: new THREE.Vector3(), s: [1, 1, 1] }))); sh.renderOrder = -1;
      return { ms, sh, L: box.max.x - box.min.x, W: box.max.z - box.min.z };
    });
    sceneryTick(performance.now()); dirty = true;
  }).catch(() => {});
  scenery.live = true; sceneryTick(performance.now(), 0);
}

const _rv = new THREE.Object3D(), _m = new THREE.Matrix4(), _sh = new THREE.Matrix4();
function sceneryTick(now) {
  if (!scenery.live) return;
  const t = reduce ? 0 : now / 1000;
  scenery.spin.forEach(([ob, , w]) => { ob.rotation.y = t * w; });
  scenery.rovers.forEach((rv, i) => {
    const a = rv.a0 + t * rv.w;
    rv.g.position.set(Math.sin(a) * rv.r, 0, Math.cos(a) * rv.r); rv.g.rotation.y = a + (rv.w > 0 ? Math.PI / 2 : -Math.PI / 2);
    _rv.position.set(rv.g.position.x, 0.012, rv.g.position.z); _rv.rotation.set(-Math.PI / 2, 0, 0); _rv.scale.set(ROBOT_SHADOW, ROBOT_SHADOW, 1); _rv.updateMatrix();
    scenery.roverShadow.setMatrixAt(i, _rv.matrix);
  });
  scenery.roverShadow.instanceMatrix.needsUpdate = true;
  if (scenery.carTypes) {
    scenery.cars.forEach((c) => {                  // a car's own +x is its nose; heading along the loop's tangent
      const [x, z, dx, dz] = loopAt(scenery.loopC, c.rad, c.s0 + t * c.v), sg = Math.sign(c.v), T = scenery.carTypes[c.type];
      _rv.position.set(x, 0, z); _rv.rotation.set(0, Math.atan2(-dz * sg, dx * sg), 0); _rv.scale.set(1, 1, 1); _rv.updateMatrix();
      T.ms.forEach((im) => im.setMatrixAt(c.j, _rv.matrix));
      _sh.makeRotationX(-Math.PI / 2).premultiply(new THREE.Matrix4().makeScale(T.L * 1.12, 1, T.W * 1.3)).setPosition(0, 0.012, 0);
      T.sh.setMatrixAt(c.j, _m.multiplyMatrices(_rv.matrix, _sh));
    });
    scenery.carTypes.forEach((T) => { T.ms.forEach((im) => { im.instanceMatrix.needsUpdate = true; }); T.sh.instanceMatrix.needsUpdate = true; });
  }
  if (!reduce) dirty = true;                       // the cars and the centrepiece keep moving, so keep drawing
}
