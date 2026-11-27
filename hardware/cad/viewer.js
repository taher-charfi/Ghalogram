/* Visionneuse 3D WebGL autonome (aucune dépendance) — Ghalogram, équipe Orbis.
   Repère : X avant, Y gauche, Z haut. Unités : mm. */
(function () {
  'use strict';

  // ---------- petites maths 4x4 (colonne-major, compatibles WebGL)
  const M = {
    ident() { return new Float32Array([1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]); },
    mul(a, b) {
      const o = new Float32Array(16);
      for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
        o[c*4+r] = a[r]*b[c*4] + a[4+r]*b[c*4+1] + a[8+r]*b[c*4+2] + a[12+r]*b[c*4+3];
      }
      return o;
    },
    trans(x, y, z) { const m = M.ident(); m[12] = x; m[13] = y; m[14] = z; return m; },
    rotZ(a) { const c = Math.cos(a), s = Math.sin(a); const m = M.ident(); m[0] = c; m[1] = s; m[4] = -s; m[5] = c; return m; },
    persp(fovy, asp, n, f) {
      const t = 1 / Math.tan(fovy / 2); const m = new Float32Array(16);
      m[0] = t / asp; m[5] = t; m[10] = (f + n) / (n - f); m[11] = -1; m[14] = 2 * f * n / (n - f); return m;
    },
    lookAt(eye, tgt, up) {
      let zx = eye[0]-tgt[0], zy = eye[1]-tgt[1], zz = eye[2]-tgt[2];
      let l = Math.hypot(zx, zy, zz); zx/=l; zy/=l; zz/=l;
      let xx = up[1]*zz - up[2]*zy, xy = up[2]*zx - up[0]*zz, xz = up[0]*zy - up[1]*zx;
      l = Math.hypot(xx, xy, xz) || 1; xx/=l; xy/=l; xz/=l;
      const yx = zy*xz - zz*xy, yy = zz*xx - zx*xz, yz = zx*xy - zy*xx;
      return new Float32Array([xx, yx, zx, 0, xy, yy, zy, 0, xz, yz, zz, 0,
        -(xx*eye[0]+xy*eye[1]+xz*eye[2]), -(yx*eye[0]+yy*eye[1]+yz*eye[2]), -(zx*eye[0]+zy*eye[1]+zz*eye[2]), 1]);
    }
  };

  const VS = `attribute vec3 p; attribute vec3 n; uniform mat4 mvp; uniform mat4 model;
    varying vec3 vn; varying vec3 vp;
    void main(){ vn = mat3(model) * n; vp = (model * vec4(p,1.0)).xyz; gl_Position = mvp * vec4(p,1.0); }`;
  const FS = `precision mediump float; varying vec3 vn; varying vec3 vp; uniform vec3 col; uniform vec3 eye; uniform float alpha;
    void main(){
      vec3 N = normalize(vn); vec3 V = normalize(eye - vp);
      vec3 L1 = normalize(vec3(0.5, 0.6, 1.0)); vec3 L2 = normalize(vec3(-0.7, -0.3, 0.4));
      float d = max(dot(N, L1), 0.0) * 0.75 + max(dot(N, L2), 0.0) * 0.3;
      float hemi = 0.5 + 0.5 * N.z;
      float spec = pow(max(dot(normalize(L1 + V), N), 0.0), 40.0) * 0.18;
      vec3 c = col * (0.28 + 0.2 * hemi + d) + spec;
      gl_FragColor = vec4(c, alpha); }`;
  const GVS = `attribute vec3 p; uniform mat4 mvp; void main(){ gl_Position = mvp * vec4(p,1.0); }`;
  const GFS = `precision mediump float; uniform vec4 col; void main(){ gl_FragColor = col; }`;

  function b64(s) { const b = atob(s); const a = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) a[i] = b.charCodeAt(i); return a; }
  function hex(c) { return [parseInt(c.slice(1,3),16)/255, parseInt(c.slice(3,5),16)/255, parseInt(c.slice(5,7),16)/255]; }

  function decodeMesh(m) {
    const q = new Int16Array(b64(m.pos).buffer);
    const idx = m.itype === 'u16' ? new Uint16Array(b64(m.idx).buffer) : new Uint32Array(b64(m.idx).buffer);
    const nt = idx.length / 3; const pos = new Float32Array(nt * 9); const nor = new Float32Array(nt * 9);
    for (let t = 0; t < nt; t++) {
      const a = idx[t*3], b = idx[t*3+1], c = idx[t*3+2];
      const ax = q[a*3]*0.05, ay = q[a*3+1]*0.05, az = q[a*3+2]*0.05;
      const bx = q[b*3]*0.05, by = q[b*3+1]*0.05, bz = q[b*3+2]*0.05;
      const cx = q[c*3]*0.05, cy = q[c*3+1]*0.05, cz = q[c*3+2]*0.05;
      let nx = (by-ay)*(cz-az)-(bz-az)*(cy-ay), ny = (bz-az)*(cx-ax)-(bx-ax)*(cz-az), nz = (bx-ax)*(cy-ay)-(by-ay)*(cx-ax);
      const l = Math.hypot(nx, ny, nz) || 1; nx/=l; ny/=l; nz/=l;
      const o = t * 9;
      pos.set([ax,ay,az,bx,by,bz,cx,cy,cz], o);
      nor.set([nx,ny,nz,nx,ny,nz,nx,ny,nz], o);
    }
    return { pos, nor, count: nt * 3 };
  }

  function compile(gl, vs, fs) {
    const mk = (t, s) => { const sh = gl.createShader(t); gl.shaderSource(sh, s); gl.compileShader(sh); return sh; };
    const p = gl.createProgram(); gl.attachShader(p, mk(gl.VERTEX_SHADER, vs)); gl.attachShader(p, mk(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p); return p;
  }

  window.GhaloViewer = function (opts) {
    const root = typeof opts.el === 'string' ? document.getElementById(opts.el) : opts.el;
    const parts = opts.parts; const hinge = opts.hinge || null;
    root.classList.add('gv');
    root.innerHTML = `<div class="gv-wrap"><canvas class="gv-canvas"></canvas>
      <div class="gv-overlay"><span class="gv-hint">glisser : tourner · molette : zoom · clic droit / Maj : déplacer</span></div>
      <div class="gv-toolbar">
        <button data-view="iso">Iso</button><button data-view="side">Côté</button><button data-view="top">Dessus</button><button data-view="front">Face</button>${opts.simple ? '' : '<button data-view="head">Tête</button><button data-view="grip">Poignée</button>'}
        ${(opts.presets || []).map((pr, i) => '<button data-preset="' + i + '">' + pr.label + '</button>').join('')}
        <label${opts.simple ? ' style="display:none"' : ''}>Éclaté <input type="range" class="gv-explode" min="0" max="100" value="0"></label>
        ${hinge ? (opts.yawModes ? '<span class="gv-modes">Tête : <button data-yaw="0">0° balayage</button><button data-yaw="90">90° gauche</button><button data-yaw="-90">90° droite</button></span>' : '<label class="gv-mode"><input type="checkbox" class="gv-yaw"> Mode marche (tête à 90°)</label>') : ''}
        ${(opts.toggles || []).map((t, i) => '<label><input type="checkbox" class="gv-tog" data-i="' + i + '"> ' + t.label + '</label>').join('')}
      </div></div>
      <div class="gv-legend"></div>`;
    const canvas = root.querySelector('canvas');
    const gl = canvas.getContext('webgl', { antialias: true, alpha: false, preserveDrawingBuffer: true });
    if (!gl) { root.innerHTML = '<p class="gv-nogl">WebGL indisponible dans ce navigateur.</p>'; return; }
    const prog = compile(gl, VS, FS), gprog = compile(gl, GVS, GFS);
    const loc = { p: gl.getAttribLocation(prog, 'p'), n: gl.getAttribLocation(prog, 'n'), mvp: gl.getUniformLocation(prog, 'mvp'),
      model: gl.getUniformLocation(prog, 'model'), col: gl.getUniformLocation(prog, 'col'), eye: gl.getUniformLocation(prog, 'eye'), alpha: gl.getUniformLocation(prog, 'alpha') };
    const gloc = { p: gl.getAttribLocation(gprog, 'p'), mvp: gl.getUniformLocation(gprog, 'mvp'), col: gl.getUniformLocation(gprog, 'col') };

    // ---------- buffers
    let bb = [1e9, -1e9, 1e9, -1e9, 1e9, -1e9];
    const items = parts.map(p => {
      const m = decodeMesh(p.mesh);
      const vb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, vb); gl.bufferData(gl.ARRAY_BUFFER, m.pos, gl.STATIC_DRAW);
      const nb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, nb); gl.bufferData(gl.ARRAY_BUFFER, m.nor, gl.STATIC_DRAW);
      const b = p.bbox; bb = [Math.min(bb[0], b[0]), Math.max(bb[1], b[1]), Math.min(bb[2], b[2]), Math.max(bb[3], b[3]), Math.min(bb[4], b[4]), Math.max(bb[5], b[5])];
      return { p, vb, nb, count: m.count, color: hex(p.color), visible: true, explode: p.explode || [0, 0, 0], group: p.group };
    });
    const center = [(bb[0]+bb[1])/2, (bb[2]+bb[3])/2, (bb[4]+bb[5])/2];
    const size = Math.max(bb[1]-bb[0], bb[3]-bb[2], bb[5]-bb[4]);

    // grille au sol
    const gz = bb[4] - 30; const gl_lines = []; const ext = Math.ceil(size / 200) * 100 + 200; const step = 100;
    for (let v = -ext; v <= ext; v += step) { gl_lines.push(center[0]+v, center[1]-ext, gz, center[0]+v, center[1]+ext, gz, center[0]-ext, center[1]+v, gz, center[0]+ext, center[1]+v, gz); }
    const gbuf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, gbuf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(gl_lines), gl.STATIC_DRAW);
    const gcount = gl_lines.length / 3;
    // axes (X rouge, Y vert, Z bleu) — 100 mm
    const abuf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, abuf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0,0,0, 100,0,0, 0,0,0, 0,100,0, 0,0,0, 0,0,100]), gl.STATIC_DRAW);

    // ---------- caméra orbitale
    const cam = { az: 0.6, el: 0.42, dist: size * 1.25, tgt: center.slice(), fov: 0.6 };
    const views = {
      iso: () => { cam.az = 0.6; cam.el = 0.42; cam.dist = size * (opts.isoDist || 1.1); cam.tgt = center.slice(); },
      side: () => { cam.az = Math.PI / 2; cam.el = 0.0; cam.dist = size * 1.3; cam.tgt = center.slice(); },
      top: () => { cam.az = Math.PI / 2; cam.el = 1.55; cam.dist = size * 1.3; cam.tgt = center.slice(); },
      front: () => { cam.az = 0.0; cam.el = 0.15; cam.dist = size * 1.1; cam.tgt = center.slice(); },
      head: () => { cam.az = 0.7; cam.el = 0.4; cam.dist = opts.headDist || Math.max(220, size * 0.22); cam.tgt = opts.headTarget || [bb[1] - 60, 0, 0]; },
      grip: () => { cam.az = 0.9; cam.el = 0.35; cam.dist = Math.max(260, size * 0.4); cam.tgt = opts.gripTarget || [-60, 0, -20]; }
    };
    if (opts.view && views[opts.view]) views[opts.view]();
    if (opts.cam) { Object.assign(cam, opts.cam); if (opts.cam.tgt) cam.tgt = opts.cam.tgt.slice(); }
    let explode = opts.explode || 0, yaw = opts.yaw || 0, yawTarget = yaw;
    root.querySelector('.gv-explode').value = Math.round(explode * 100);
    const hidden = opts.hidden || [];
    items.forEach(it => { if (hidden.includes(it.p.key)) it.visible = false; });

    function eyePos() {
      return [cam.tgt[0] + cam.dist * Math.cos(cam.el) * Math.cos(cam.az), cam.tgt[1] + cam.dist * Math.cos(cam.el) * Math.sin(cam.az), cam.tgt[2] + cam.dist * Math.sin(cam.el)];
    }

    function resize() {
      const w = root.clientWidth || 800; const h = Math.round(w * (opts.aspect || 0.5));
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      if (canvas.width !== w * dpr || canvas.height !== h * dpr) { canvas.width = w * dpr; canvas.height = h * dpr; canvas.style.width = w + 'px'; canvas.style.height = h + 'px'; }
    }

    function draw() {
      resize();
      gl.viewport(0, 0, canvas.width, canvas.height);
      const dark = document.documentElement.getAttribute('data-theme') === 'dark' || (window.matchMedia('(prefers-color-scheme: dark)').matches && document.documentElement.getAttribute('data-theme') !== 'light');
      dark ? gl.clearColor(0.11, 0.12, 0.14, 1) : gl.clearColor(0.965, 0.968, 0.975, 1);
      gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const eye = eyePos();
      const proj = M.persp(cam.fov, canvas.width / canvas.height, size * 0.01, size * 10);
      const view = M.lookAt(eye, cam.tgt, [0, 0, 1]);
      const vp = M.mul(proj, view);

      // grille + axes
      gl.useProgram(gprog); gl.uniformMatrix4fv(gloc.mvp, false, vp);
      gl.bindBuffer(gl.ARRAY_BUFFER, gbuf); gl.enableVertexAttribArray(gloc.p); gl.vertexAttribPointer(gloc.p, 3, gl.FLOAT, false, 0, 0);
      gl.uniform4f(gloc.col, dark ? 0.3 : 0.78, dark ? 0.32 : 0.8, dark ? 0.36 : 0.84, 1); gl.drawArrays(gl.LINES, 0, gcount);
      gl.bindBuffer(gl.ARRAY_BUFFER, abuf); gl.vertexAttribPointer(gloc.p, 3, gl.FLOAT, false, 0, 0);
      gl.uniform4f(gloc.col, 0.85, 0.25, 0.25, 1); gl.drawArrays(gl.LINES, 0, 2);
      gl.uniform4f(gloc.col, 0.2, 0.65, 0.3, 1); gl.drawArrays(gl.LINES, 2, 2);
      gl.uniform4f(gloc.col, 0.25, 0.4, 0.9, 1); gl.drawArrays(gl.LINES, 4, 2);

      gl.useProgram(prog); gl.uniform3fv(loc.eye, eye);
      const yawM = hinge ? M.mul(M.trans(hinge[0], hinge[1], hinge[2]), M.mul(M.rotZ(yaw), M.trans(-hinge[0], -hinge[1], -hinge[2]))) : null;
      const isG = i => i.p.kind === 'human' || i.p.ghost; const order = items.filter(i => !isG(i)).concat(items.filter(isG));
      for (const it of order) {
        if (!it.visible) continue;
        const ghost = isG(it);
        if (ghost) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); }
        const cu = it.cur || [0, 0, 0];
        let model = M.trans(it.explode[0] * explode + cu[0], it.explode[1] * explode + cu[1], it.explode[2] * explode + cu[2]);
        if (yawM && it.group === 'head') model = M.mul(model, yawM);
        gl.uniformMatrix4fv(loc.model, false, model);
        gl.uniformMatrix4fv(loc.mvp, false, M.mul(vp, model));
        gl.uniform3fv(loc.col, it.color); gl.uniform1f(loc.alpha, ghost ? (it.p.kind === 'human' ? 0.38 : 0.22) : 1.0);
        gl.bindBuffer(gl.ARRAY_BUFFER, it.vb); gl.enableVertexAttribArray(loc.p); gl.vertexAttribPointer(loc.p, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, it.nb); gl.enableVertexAttribArray(loc.n); gl.vertexAttribPointer(loc.n, 3, gl.FLOAT, false, 0, 0);
        gl.drawArrays(gl.TRIANGLES, 0, it.count);
        if (ghost) { gl.disable(gl.BLEND); gl.depthMask(true); }
      }
    }
    let raf = null; const req = () => { if (!raf) raf = requestAnimationFrame(() => { raf = null; if (Math.abs(yaw - yawTarget) > 1e-3) { yaw += (yawTarget - yaw) * 0.18; req(); } else yaw = yawTarget; draw(); }); };

    // ---------- interactions
    let drag = null;
    canvas.addEventListener('contextmenu', e => e.preventDefault());
    canvas.addEventListener('pointerdown', e => { drag = { x: e.clientX, y: e.clientY, b: e.button, shift: e.shiftKey }; canvas.setPointerCapture(e.pointerId); });
    canvas.addEventListener('pointerup', () => { drag = null; });
    canvas.addEventListener('pointermove', e => {
      if (!drag) return; const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY;
      if (drag.b === 2 || drag.shift) {
        const s = cam.dist * 0.0018; const ca = Math.cos(cam.az), sa = Math.sin(cam.az);
        cam.tgt[0] += (dx * sa) * s; cam.tgt[1] += (-dx * ca) * s; cam.tgt[2] += dy * s;
      } else { cam.az -= dx * 0.008; cam.el = Math.max(-1.5, Math.min(1.5, cam.el + dy * 0.008)); }
      req();
    });
    canvas.addEventListener('wheel', e => { e.preventDefault(); cam.dist *= Math.exp(e.deltaY * 0.0012); cam.dist = Math.max(size * 0.05, Math.min(size * 6, cam.dist)); req(); }, { passive: false });
    // tactile : pincement
    let pinch = null;
    canvas.addEventListener('touchstart', e => { if (e.touches.length === 2) pinch = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY); }, { passive: true });
    canvas.addEventListener('touchmove', e => { if (e.touches.length === 2 && pinch) { const d = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY); cam.dist *= pinch / d; pinch = d; req(); } }, { passive: true });
    root.querySelectorAll('[data-view]').forEach(b => b.addEventListener('click', () => { views[b.dataset.view](); req(); }));
    root.querySelector('.gv-explode').addEventListener('input', e => { explode = e.target.value / 100; req(); });
    const yawBox = root.querySelector('.gv-yaw'); if (yawBox) yawBox.addEventListener('change', e => { yawTarget = e.target.checked ? Math.PI / 2 : 0; req(); });
    function setYaw(deg) { yawTarget = deg * Math.PI / 180; if (opts.yawShow) { const all = [].concat(...Object.values(opts.yawShow)); items.forEach(it => { if (all.includes(it.p.key)) { it.visible = (opts.yawShow[String(deg)] || []).includes(it.p.key); if (it.cb) it.cb.checked = it.visible; } }); } req(); }
    root.querySelectorAll('[data-yaw]').forEach(b => b.addEventListener('click', () => setYaw(+b.dataset.yaw)));
    root.querySelectorAll('[data-preset]').forEach(b => b.addEventListener('click', () => { const c = opts.presets[+b.dataset.preset].cam; Object.assign(cam, c); if (c.tgt) cam.tgt = c.tgt.slice(); req(); }));
    root.querySelectorAll('.gv-tog').forEach(c => c.addEventListener('change', () => { const t = opts.toggles[+c.dataset.i];
      items.forEach((it, i) => { if (!t.keys.includes(it.p.key)) return; if (t.show) { it.visible = c.checked; if (it.cb) it.cb.checked = c.checked; } else if (t.opaque) { it.p.ghost = !c.checked; } else it.off = c.checked ? t.offset : null; });
      if (t.yaw !== undefined && c.checked) yawTarget = t.yaw * Math.PI / 180; offAnim(); }));
    function offAnim() { let moving = false; items.forEach(it => { const tgt = it.off || [0, 0, 0]; it.cur = it.cur || [0, 0, 0]; for (let k = 0; k < 3; k++) { const d = tgt[k] - it.cur[k]; if (Math.abs(d) > 0.05) { it.cur[k] += d * 0.2; moving = true; } else it.cur[k] = tgt[k]; } }); req(); if (moving) requestAnimationFrame(offAnim); }

    // ---------- légende
    const leg = root.querySelector('.gv-legend');
    const groups = {};
    items.forEach((it, i) => { const k = it.p.kind || 'print'; (groups[k] = groups[k] || []).push([it, i]); });
    const names = { cable: 'Câbles et fils', print: 'Pièces imprimées', buy: 'Pièces achetées / fournies', future: 'Emplacements réservés (vides)', human: 'Opérateur (silhouette)' };
    for (const k of ['cable', 'print', 'buy', 'future', 'human']) {
      if (!groups[k]) continue;
      const h = document.createElement('div'); h.className = 'gv-lh'; h.textContent = names[k]; leg.appendChild(h);
      for (const [it] of groups[k]) {
        const row = document.createElement('label'); row.className = 'gv-row';
        row.innerHTML = `<input type="checkbox" ${it.visible ? 'checked' : ''}><span class="gv-sw" style="background:${it.p.color}"></span><span class="gv-name">${it.p.label}</span><span class="gv-mass">${it.p.mass ? Math.round(it.p.mass) + ' g' : ''}</span>`;
        it.cb = row.querySelector('input');
        row.querySelector('input').addEventListener('change', e => { it.visible = e.target.checked; req(); });
        row.addEventListener('mouseenter', () => { it.color = it.color.map(c => Math.min(1, c * 1.5 + 0.15)); req(); });
        row.addEventListener('mouseleave', () => { it.color = hex(it.p.color); req(); });
        leg.appendChild(row);
      }
    }
    const all = document.createElement('div'); all.className = 'gv-all';
    all.innerHTML = '<button data-all="1">Tout afficher</button><button data-all="0">Tout masquer</button>';
    all.querySelectorAll('button').forEach(b => b.addEventListener('click', () => { const v = b.dataset.all === '1'; items.forEach(it => it.visible = v); leg.querySelectorAll('input').forEach(i => i.checked = v); req(); }));
    leg.appendChild(all);

    window.addEventListener('resize', req);
    if (window.matchMedia) window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', req);
    req();
    return { redraw: req, setView: v => { views[v] && views[v](); req(); } };
  };
})();
