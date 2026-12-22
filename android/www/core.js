/* AutoThaum: распознавание поля, выравнивание фото и поиск кратчайших схем. Работает в Web Worker и в Node (для проверки). */
"use strict";
var IN_NODE = typeof module !== "undefined" && typeof require !== "undefined";
if (!IN_NODE && typeof importScripts !== "undefined") importScripts("data.js");
var D_ = IN_NODE ? require("./data.js") : DATA;

// ------------------------------------------------------------------ геометрия
var HEX_DRAW = 14, HEX_R = 18, REF_W = 288, REF_H = 290;
var NEIGH = [[1, 0], [1, -1], [0, -1], [-1, 0], [-1, 1], [0, 1]];
var PARCH = [218, 166, 90];
var key = function (q, r) { return q + "," + r; };
function ringOf(q, r) { return Math.max(Math.abs(q), Math.abs(r), Math.abs(q + r)); }
function hexCells(R) {
  var o = [];
  for (var q = -R; q <= R; q++) for (var r = Math.max(-R, -q - R); r <= Math.min(R, -q + R); r++) o.push([q, r]);
  return o;
}
function hexCenter(cx, cy, s, q, r) { var R = HEX_R * s; return [cx + 1.5 * R * q, cy + Math.sqrt(3) * R * (r + q / 2)]; }

function parchAt(d, i) {
  var R = d[i], G = d[i + 1], B = d[i + 2];
  return R > 165 && R < 252 && G > 120 && G < 218 && B > 55 && B < 155 && R - B > 55;
}

/* Самое большое пятно пергамента: клетки 4x4. */
function parchBlob(img, test) {
  var k = 4, W = img.w, H = img.h, hh = Math.floor(H / k), ww = Math.floor(W / k), d = img.data;
  var g = new Uint8Array(hh * ww), x, y;
  for (y = 0; y < hh; y++) for (x = 0; x < ww; x++) {
    var n = 0;
    for (var j = 0; j < k; j++) for (var i = 0; i < k; i++) if (test(d, ((y * k + j) * W + x * k + i) * 4)) n++;
    g[y * ww + x] = n > 8 ? 1 : 0;
  }
  var best = null, st = new Int32Array(hh * ww);
  for (var p0 = 0; p0 < g.length; p0++) {
    if (!g[p0]) continue;
    var top = 0, pts = [];
    st[top++] = p0; g[p0] = 0;
    while (top) {
      var p = st[--top]; pts.push(p);
      var px = p % ww;
      if (p + ww < g.length && g[p + ww]) { g[p + ww] = 0; st[top++] = p + ww; }
      if (p >= ww && g[p - ww]) { g[p - ww] = 0; st[top++] = p - ww; }
      if (px + 1 < ww && g[p + 1]) { g[p + 1] = 0; st[top++] = p + 1; }
      if (px > 0 && g[p - 1]) { g[p - 1] = 0; st[top++] = p - 1; }
    }
    if (!best || pts.length > best.length) best = pts;
  }
  return { pts: best || [], hh: hh, ww: ww, k: k };
}

function findBoard(img) {
  var b = parchBlob(img, parchAt), hh = b.hh, ww = b.ww, k = b.k;
  if (b.pts.length < 200) throw new Error("Не найден пергамент с полем исследования");
  var cs = new Int32Array(ww), rs = new Int32Array(hh);
  b.pts.forEach(function (p) { cs[p % ww]++; rs[Math.floor(p / ww)]++; });
  var c0 = 1e9, c1 = -1, r0 = 1e9, r1 = -1, i;
  for (i = 0; i < ww; i++) if (cs[i] > hh * 0.15) { c0 = Math.min(c0, i); c1 = i; }
  for (i = 0; i < hh; i++) if (rs[i] > ww * 0.15) { r0 = Math.min(r0, i); r1 = i; }
  if (c1 < 0 || r1 < 0) throw new Error("Не найден пергамент с полем исследования");
  var x0 = c0 * k, x1 = (c1 + 1) * k, y0 = r0 * k, y1 = (r1 + 1) * k;
  return { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, s: ((x1 - x0) / REF_W + (y1 - y0) / REF_H) / 2, box: [x0, y0, x1, y1] };
}

function toGray(img) {
  var d = img.data, g = new Float32Array(img.w * img.h);
  for (var i = 0, j = 0; i < g.length; i++, j += 4) g[i] = d[j] * 0.3 + d[j + 1] * 0.59 + d[j + 2] * 0.11;
  return { w: img.w, h: img.h, g: g };
}
function sample(G, x, y) {
  x = Math.min(Math.max(x, 0), G.w - 1.001); y = Math.min(Math.max(y, 0), G.h - 1.001);
  var x0 = x | 0, y0 = y | 0, fx = x - x0, fy = y - y0, p = y0 * G.w + x0, g = G.g;
  return (g[p] * (1 - fx) + g[p + 1] * fx) * (1 - fy) + (g[p + G.w] * (1 - fx) + g[p + G.w + 1] * fx) * fy;
}
var EDGE = [];
for (var e_ = 0; e_ < 6; e_++) { var t_ = (30 + 60 * e_) * Math.PI / 180; EDGE.push([Math.cos(t_), Math.sin(t_)]); }
var D3 = [-0.7, 0, 0.7];
function edgeStrength(G, x, y, R) {
  var ap = R * Math.sqrt(3) / 2, inner = 0, out = [], i;
  for (i = 0; i < 6; i++) inner += sample(G, x + 0.55 * R * EDGE[i][0], y + 0.55 * R * EDGE[i][1]);
  inner /= 6;
  for (i = 0; i < 6; i++) {
    var ex = x + ap * EDGE[i][0], ey = y + ap * EDGE[i][1], v = 1e9;
    for (var a = 0; a < 3; a++) for (var b = 0; b < 3; b++) v = Math.min(v, sample(G, ex + D3[a], ey + D3[b]));
    out.push(inner - v);
  }
  return out;
}
function latticeScore(G, cells, cx, cy, s) {
  var tot = 0;
  for (var i = 0; i < cells.length; i++) {
    var p = hexCenter(cx, cy, s, cells[i][0], cells[i][1]), e = edgeStrength(G, p[0], p[1], HEX_DRAW * s);
    for (var j = 0; j < 6; j++) tot += Math.min(e[j], 40);
  }
  return tot;
}
function refineBoard(G, cx, cy, s) {
  var cells = hexCells(2), best = [-1e9, cx, cy], dx, dy, v;
  for (dx = -8; dx < 9; dx += 2) for (dy = -8; dy < 9; dy += 2) {
    v = latticeScore(G, cells, cx + dx, cy + dy, s);
    if (v > best[0]) best = [v, cx + dx, cy + dy];
  }
  var bx = best[1], by = best[2];
  for (dx = -1.5; dx <= 1.5; dx += 0.5) for (dy = -1.5; dy <= 1.5; dy += 0.5) {
    v = latticeScore(G, cells, bx + dx, by + dy, s);
    if (v > best[0]) best = [v, bx + dx, by + dy];
  }
  return [best[1], best[2]];
}

// ------------------------------------------------------------------ классификатор
var BW = D_.size, PAD = 2, WW = BW + 2 * PAD, MIN_AMP = 0.40, ICON_SCORE = 0.58;
function b64bytes(s) {
  if (IN_NODE) return new Uint8Array(Buffer.from(s, "base64"));
  var t = atob(s), a = new Uint8Array(t.length);
  for (var i = 0; i < a.length; i++) a[i] = t.charCodeAt(i);
  return a;
}
var TPL = null;
function templates() {
  if (TPL) return TPL;
  var raw = b64bytes(D_.tpl), ms = b64bytes(D_.masks), n = BW * BW, masks = [], i, k;
  for (i = 0; i < ms.length / n; i++) { var idx = []; for (k = 0; k < n; k++) if (ms[i * n + k]) idx.push(k); masks.push(idx); }
  TPL = { masks: masks, list: D_.names.map(function (name, t) {
    var px = [], c = [];
    masks[D_.maskId[t]].forEach(function (p) {
      var o = (t * n + p) * 4, al = raw[o + 3] / 255;
      if (al > 0.004) { px.push(p); c.push(raw[o], raw[o + 1], raw[o + 2], al); }
    });
    return { name: name, mask: D_.maskId[t], px: Int32Array.from(px), c: Float32Array.from(c) };
  }) };
  return TPL;
}

var roundEven = function (v) { var r = Math.round(v); return Math.abs(v % 1) === 0.5 && r % 2 ? r - 1 : r; };
function lanczos(x) { if (x === 0) return 1; if (Math.abs(x) >= 3) return 0; var p = Math.PI * x; return 3 * Math.sin(p) * Math.sin(p / 3) / (p * p); }
function weights(n, size) {
  var sc = n / size, fs = Math.max(sc, 1), sup = 3 * fs, out = [];
  for (var i = 0; i < size; i++) {
    var c = (i + 0.5) * sc, a = Math.max(0, Math.floor(c - sup + 0.5)), b = Math.min(n, Math.floor(c + sup + 0.5)), w = [], t = 0;
    for (var j = a; j < b; j++) { var v = lanczos((j + 0.5 - c) / fs); w.push(v); t += v; }
    out.push([a, w.map(function (v) { return v / t; })]);
  }
  return out;
}
/* Квадрат size*s вокруг (x,y), приведённый к size x size (как Lanczos в Pillow). */
function cropIcon(img, x, y, s, size) {
  var h = size * s / 2, x0 = roundEven(x - h), y0 = roundEven(y - h), w = roundEven(x + h) - x0, hh = roundEven(y + h) - y0;
  var wx = weights(w, size), wy = weights(hh, size), tmp = new Float32Array(hh * size * 3), out = new Float32Array(size * size * 3), d = img.data;
  var i, j, k, c, p;
  var clamp = function (v) { return v < 0 ? 0 : v > 255 ? 255 : Math.round(v); };
  for (j = 0; j < hh; j++) {
    var yy = y0 + j; if (yy < 0 || yy >= img.h) continue;
    for (i = 0; i < size; i++) {
      var a = wx[i][0], ws = wx[i][1], r0 = 0, r1 = 0, r2 = 0;
      for (k = 0; k < ws.length; k++) {
        var xx = x0 + a + k; if (xx < 0 || xx >= img.w) continue;
        p = (yy * img.w + xx) * 4; r0 += d[p] * ws[k]; r1 += d[p + 1] * ws[k]; r2 += d[p + 2] * ws[k];
      }
      p = (j * size + i) * 3; tmp[p] = clamp(r0); tmp[p + 1] = clamp(r1); tmp[p + 2] = clamp(r2);
    }
  }
  for (j = 0; j < size; j++) for (i = 0; i < size; i++) for (c = 0; c < 3; c++) {
    var v = 0, q = wy[j];
    for (k = 0; k < q[1].length; k++) v += tmp[((q[0] + k) * size + i) * 3 + c] * q[1][k];
    out[(j * size + i) * 3 + c] = clamp(v);
  }
  return out;
}
var CORNER = [];
(function () { for (var y = 0; y < BW; y++) for (var x = 0; x < BW; x++) if (Math.hypot(x - (BW - 1) / 2, y - (BW - 1) / 2) > 16.5) CORNER.push((y + PAD) * WW + x + PAD); })();
function median(a) { a.sort(function (x, y) { return x - y; }); var m = a.length >> 1; return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; }

/* Шестиугольный контур пустой клетки или круглое кольцо Vacuos. */
function hexness(w, bg) {
  var g = new Float32Array(WW * WW), best = -9, G = { w: WW, h: WW, g: g }, c = (WW - 1) / 2;
  for (var i = 0; i < g.length; i++) g[i] = (bg[0] - w[i * 3]) * 0.3 + (bg[1] - w[i * 3 + 1]) * 0.59 + (bg[2] - w[i * 3 + 2]) * 0.11;
  for (var ox = -1; ox < 2; ox++) for (var oy = -1; oy < 2; oy++) {
    var at = function (r, t) { var s = 0; for (var k = 0; k < 6; k++) { var a = t + k * Math.PI / 3; s += sample(G, c + ox + r * Math.cos(a), c + oy + r * Math.sin(a)); } return s / 6; };
    best = Math.max(best, (at(12.1, Math.PI / 6) + at(14, 0) - at(12.1, 0) - at(14.2, Math.PI / 6)) / 2);
  }
  return best;
}
function classify(w) {
  var T = templates(), bg = [0, 1, 2].map(function (c) { return median(CORNER.map(function (p) { return w[p * 3 + c]; })); });
  var D = new Float32Array(WW * WW * 3), E = new Float32Array(WW * WW), i, c;
  for (i = 0; i < E.length; i++) { var e = 0; for (c = 0; c < 3; c++) { var v = D[i * 3 + c] = w[i * 3 + c] - bg[c]; e += v * v; } E[i] = e; }
  var off = [], dn = [];
  for (var dy = 0; dy <= 2 * PAD; dy++) for (var dx = 0; dx <= 2 * PAD; dx++) off.push(dy * WW + dx);
  T.masks.forEach(function (m) {
    dn.push(off.map(function (o) { var t = 0; for (var k = 0; k < m.length; k++) { var p = m[k]; t += E[((p / BW) | 0) * WW + p % BW + o]; } return Math.sqrt(t) + 1e-6; }));
  });
  var r = { "": -1 };
  T.list.forEach(function (t) {
    var n = t.px.length, v = new Float32Array(n * 3), pos = new Int32Array(n), t2 = 1e-6, k, best = -1, amp = 0;
    for (k = 0; k < n; k++) {
      var al = t.c[k * 4 + 3], p = t.px[k]; pos[k] = (((p / BW) | 0) * WW + p % BW) * 3;
      for (var c = 0; c < 3; c++) { var q = v[k * 3 + c] = (t.c[k * 4 + c] - bg[c]) * al; t2 += q * q; }
    }
    var tn = Math.sqrt(t2);
    for (var o = 0; o < off.length; o++) {
      var num = 0, f = off[o] * 3;
      for (k = 0; k < n; k++) { var z = pos[k] + f, j = k * 3; num += v[j] * D[z] + v[j + 1] * D[z + 1] + v[j + 2] * D[z + 2]; }
      var sc = num / (tn * dn[t.mask][o]);
      if (sc > best) { best = sc; amp = num / t2; }
    }
    if (!t.name || amp >= MIN_AMP) r[t.name] = Math.max(r[t.name] === undefined ? -1 : r[t.name], best);
  });
  if (r.Vacuos !== undefined && r.Vacuos - r[""] - 0.003 * hexness(w, bg) < 0.215) delete r.Vacuos;
  return Object.keys(r).map(function (k) { return [k, r[k]]; }).sort(function (a, b) { return b[1] - a[1]; });
}

function readBoard(img, G, cx, cy, s, box, contour) {
  var cells = {};
  hexCells(6).forEach(function (c) {
    var p = hexCenter(cx, cy, s, c[0], c[1]), x = p[0], y = p[1];
    if (!(box[0] + 14 * s < x && x < box[2] - 14 * s && box[1] + 14 * s < y && y < box[3] - 14 * s)) return;
    var dark = edgeStrength(G, x, y, HEX_DRAW * s).filter(function (v) { return v > contour; }).length;
    var o = classify(cropIcon(img, x, y, s, WW)), name = o[0][0], sc = o[0][1], icon = !!name && sc >= ICON_SCORE;
    cells[key(c[0], c[1])] = { exists: icon || dark >= 5 || (!name && sc >= 0.6), aspect: icon ? name : null, score: icon ? sc : null, q: c[0], r: c[1] };
  });
  var ring = {}, R = 0, k;
  for (k in cells) if (cells[k].exists) { var z = ringOf(cells[k].q, cells[k].r); ring[z] = (ring[z] || 0) + 1; }
  for (k = 1; k < 8; k++) { if ((ring[k] || 0) >= 3 * k) R = k; else break; }
  var out = {};
  hexCells(R).forEach(function (c) {
    var v = cells[key(c[0], c[1])];
    out[key(c[0], c[1])] = { exists: !!v && v.exists, aspect: v ? v.aspect : null, score: v ? v.score : null };
  });
  return { radius: R, cells: out };
}

function analyze(img) {
  var b = findBoard(img), G = toGray(img), c = refineBoard(G, b.cx, b.cy, b.s);
  var r = readBoard(img, G, c[0], c[1], b.s, b.box, 10);
  r.center = c; r.s = b.s;
  try { r.inventory = readInventory(img, c[0], c[1], b.s); } catch (e) { r.inventory = []; }
  return r;
}

// ------------------------------------------------------------------ список аспектов и их количество (как в recognize.py)
var SN = 30, SPAD = 2, SLOT0 = [-302.2, -69.5], SLOT_PITCH = [32.1, 32.5], SMASK = [], SL = null;
(function () {
  for (var y = 0; y < SN; y++) for (var x = 0; x < SN; x++) {
    var dx = x - (SN - 1) / 2, dy = y - (SN - 1) / 2;
    SMASK.push(Math.hypot(dx, dy) <= 13.5 && !(dx > -1 && dy > 3));       // круг без угла с числом
  }
})();
function unitVec(v) { var n = 0, i; for (i = 0; i < v.length; i++) n += v[i] * v[i]; n = Math.sqrt(n); if (n > 1e-6) for (i = 0; i < v.length; i++) v[i] /= n; return v; }
/* a: Float32Array w*w*3, окно 30x30 со сдвигом (ox,oy) -> нормированный вектор по маске */
function slotVec(a, w, ox, oy) {
  var v = [], m = [0, 0, 0], cnt = 0, x, y, c, k = 0;
  for (y = 0; y < SN; y++) for (x = 0; x < SN; x++, k++) if (SMASK[k]) { var p = ((y + oy) * w + x + ox) * 3; for (c = 0; c < 3; c++) m[c] += a[p + c]; cnt++; }
  for (c = 0; c < 3; c++) m[c] /= cnt;
  k = 0;
  for (y = 0; y < SN; y++) for (x = 0; x < SN; x++, k++) if (SMASK[k]) { var q = ((y + oy) * w + x + ox) * 3; for (c = 0; c < 3; c++) v.push(a[q + c] - m[c]); }
  return unitVec(v);
}
function slotTemplates() {
  if (SL) return SL;
  var raw = b64bytes(D_.slotTpl), n = D_.slotNames.length, M = [];
  for (var i = 0; i < n; i++) M.push(slotVec(Float32Array.from(raw.subarray(i * SN * SN * 3, (i + 1) * SN * SN * 3)), SN, 0, 0));
  SL = { M: M, names: D_.slotNames, bright: D_.slotBright, dim: D_.slotDim };
  return SL;
}
function percentile(arr, q) {
  var a = Array.from(arr).sort(function (x, y) { return x - y; }), pos = (a.length - 1) * q / 100, lo = Math.floor(pos), hi = Math.ceil(pos);
  return a[lo] + (a[hi] - a[lo]) * (pos - lo);
}
function cellBright(cell) {     // 97-й процентиль средней яркости по маске (центр ячейки)
  var w = SN + 2 * SPAD, out = [], k = 0;
  for (var y = 0; y < SN; y++) for (var x = 0; x < SN; x++, k++) if (SMASK[k]) { var p = ((y + SPAD) * w + x + SPAD) * 3; out.push((cell[p] + cell[p + 1] + cell[p + 2]) / 3); }
  return out;
}
function classifySlot(cell) {
  var T = slotTemplates(), w = SN + 2 * SPAD, V = [], best = {}, idx = {};
  for (var dy = 0; dy <= 2 * SPAD; dy++) for (var dx = 0; dx <= 2 * SPAD; dx++) V.push(slotVec(cell, w, dx, dy));
  T.M.forEach(function (m, k) {
    var sc = -2;
    V.forEach(function (v) { var s = 0; for (var i = 0; i < v.length; i++) s += m[i] * v[i]; if (s > sc) sc = s; });
    var n = T.names[k];
    if (best[n] === undefined || sc > best[n]) { best[n] = sc; idx[n] = k; }
  });
  var order = Object.keys(best).map(function (n) { return [n, best[n]]; }).sort(function (a, b) { return b[1] - a[1]; });
  return { order: order, idx: idx };
}
function emptySlot(cell) {
  var w = SN + 2 * SPAD, mx = 0, k = 0;
  for (var y = 0; y < SN; y++) for (var x = 0; x < SN; x++, k++) if (SMASK[k]) { var p = ((y + SPAD) * w + x + SPAD) * 3; mx = Math.max(mx, cell[p], cell[p + 1], cell[p + 2]); }
  return mx < 82;
}
function isDim(cell, k) {
  var T = slotTemplates(), ratio = percentile(cellBright(cell), 97) / Math.max(T.bright[k], 1);
  return T.dim[k] ? ratio < 1.35 : ratio < 0.65;
}
function dropTop(white, H, W) {
  var m = new Uint8Array(H * W), i, ch = true;
  for (i = 0; i < W; i++) m[i] = white[i];
  while (ch) {
    ch = false;
    for (var y = 0; y < H; y++) for (var x = 0; x < W; x++) {
      var p = y * W + x;
      if (m[p] || !white[p]) continue;
      if ((y > 0 && m[p - W]) || (y < H - 1 && m[p + W]) || (x > 0 && m[p - 1]) || (x < W - 1 && m[p + 1])) { m[p] = 1; ch = true; }
    }
  }
  var out = new Uint8Array(H * W); for (i = 0; i < H * W; i++) out[i] = white[i] && !m[i] ? 1 : 0;
  return out;
}
/* Глифы числа в правом нижнем углу ячейки (справа налево), как glyphs_of_slot2. */
function glyphsOfSlot(img, x, y, s, wide) {
  var x0 = roundEven(x - 4 * s), x1 = roundEven(x + 17 * s), y0, y1;
  if (wide === "strip") { y0 = roundEven(y + 3 * s); y1 = roundEven(y + 17 * s); }
  else if (wide) { y0 = roundEven(y + 4 * s); y1 = roundEven(y + 17 * s); }
  else { y0 = roundEven(y + 6 * s); y1 = roundEven(y + 15 * s); }
  var W = x1 - x0, H = y1 - y0, white = new Uint8Array(W * H), d = img.data, i, j;
  for (j = 0; j < H; j++) for (i = 0; i < W; i++) {
    var xx = x0 + i, yy = y0 + j;
    if (xx < 0 || yy < 0 || xx >= img.w || yy >= img.h) continue;
    var p = (yy * img.w + xx) * 4;
    white[j * W + i] = Math.min(d[p], d[p + 1], d[p + 2]) > 200 ? 1 : 0;
  }
  if (wide === "strip") white = dropTop(white, H, W);
  var hb = roundEven(7 * s) + 1;
  if (wide && H > hb) {
    var cnt = [], rw = roundEven(8 * s);
    for (j = 0; j < H; j++) {
      var tot = 0, right = 0;
      for (i = 0; i < W; i++) { tot += white[j * W + i]; if (i >= W - rw) right += white[j * W + i]; }
      cnt.push(wide === "strip" ? right * 1000 - tot : tot);
    }
    var r0 = 0, bs = -Infinity;
    for (var r = 0; r + hb <= H; r++) { var sm = 0; for (j = r; j < r + hb; j++) sm += cnt[j]; if (sm > bs) { bs = sm; r0 = r; } }
    white = white.slice(r0 * W, (r0 + hb) * W); H = hb;
  }
  var cols = [];
  for (i = 0; i < W; i++) { for (j = 0; j < H; j++) if (white[j * W + i]) { cols.push(i); break; } }
  if (!cols.length) return { gl: [], unc: false };
  var groups = [], cur = [cols[0]];
  for (i = 1; i < cols.length; i++) { if (cols[i] - cur[cur.length - 1] <= 1) cur.push(cols[i]); else { groups.push(cur); cur = [cols[i]]; } }
  groups.push(cur);
  var res = [], lastLeft = null, unc = false;
  for (var g = groups.length - 1; g >= 0; g--) {
    var a = groups[g][0], b = groups[g][groups[g].length - 1], w = b - a + 1, rows = [];
    for (j = 0; j < H; j++) { for (i = a; i <= b; i++) if (white[j * W + i]) { rows.push(j); break; } }
    var h = rows[rows.length - 1] - rows[0] + 1;
    if (h < 5 * s - 0.6 || w > 6 * s + 1) {
      if (res.length) { if (lastLeft - b <= 3 * s + 1) unc = true; break; }
      continue;
    }
    if (lastLeft === null) { if (b < W - 1 - 7 * s) return { gl: [], unc: false }; }
    else if (lastLeft - b > 3 * s + 1) break;
    var blk = { w: w, h: h, px: new Uint8Array(w * h) };
    for (j = 0; j < h; j++) for (i = 0; i < w; i++) blk.px[j * w + i] = white[(rows[0] + j) * W + a + i];
    res.push(blk); lastLeft = a;
    if (res.length === 4) break;
  }
  return { gl: res.reverse(), unc: unc };
}
/* Pillow BILINEAR для 8-битной картинки: треугольный фильтр, сначала по горизонтали, потом по вертикали. */
function triW(n, size) {
  var sc = n / size, fs = Math.max(sc, 1), sup = fs, out = [];
  for (var i = 0; i < size; i++) {
    var c = (i + 0.5) * sc, a = Math.max(0, Math.floor(c - sup + 0.5)), b = Math.min(n, Math.floor(c + sup + 0.5)), w = [], t = 0;
    for (var j = a; j < b; j++) { var x = Math.abs((j - c + 0.5) / fs), v = x < 1 ? 1 - x : 0; w.push(v); t += v; }
    out.push([a, w.map(function (v) { return t ? v / t : 0; })]);
  }
  return out;
}
function glyphFeat(blk) {
  var W = blk.w, H = blk.h, src = new Float32Array(W * H), i, j, k;
  for (i = 0; i < W * H; i++) src[i] = blk.px[i] * 255;
  var clamp = function (v) { return v < 0 ? 0 : v > 255 ? 255 : Math.round(v); };
  var mid = src, mw = W;
  if (W !== 5) {
    var wx = triW(W, 5); mid = new Float32Array(5 * H); mw = 5;
    for (j = 0; j < H; j++) for (i = 0; i < 5; i++) { var v = 0; for (k = 0; k < wx[i][1].length; k++) v += src[j * W + wx[i][0] + k] * wx[i][1][k]; mid[j * 5 + i] = clamp(v); }
  }
  var out = mid;
  if (H !== 7) {
    var wy = triW(H, 7); out = new Float32Array(mw * 7);
    for (j = 0; j < 7; j++) for (i = 0; i < mw; i++) { var u = 0; for (k = 0; k < wy[j][1].length; k++) u += mid[(wy[j][0] + k) * mw + i] * wy[j][1][k]; out[j * mw + i] = clamp(u); }
  }
  var f = []; for (i = 0; i < 35; i++) f.push(out[i] / 255);
  return { f: f, ratio: W / Math.max(H, 1) };
}
function readDigits(gl, thr) {
  thr = thr || 4.0;
  var out = "";
  for (var g = gl.length - 1; g >= 0; g--) {
    var ft = glyphFeat(gl[g]), best = null, bd = 1e9;
    Object.keys(D_.digits).forEach(function (dg) {
      D_.digits[dg].forEach(function (smp) {
        var dist = 3 * Math.abs(smp[1] - ft.ratio);
        for (var i = 0; i < 35; i++) dist += Math.abs(smp[0][i] - ft.f[i]);
        if (dist < bd) { bd = dist; best = dg; }
      });
    });
    if (best === null || bd > thr) break;
    out = best + out;
  }
  return out;
}
function readInventory(img, cx, cy, s) {
  var out = [], isNum = function (t) { return /^[0-9]+$/.test(t); };
  for (var col = 0; col < 5; col++) for (var row = 0; row < 5; row++) {
    var x = cx + (SLOT0[0] + SLOT_PITCH[0] * col) * s, y = cy + (SLOT0[1] + SLOT_PITCH[1] * row) * s;
    var cell = cropIcon(img, x, y, s, SN + 2 * SPAD), dim = emptySlot(cell), cl = classifySlot(cell), top = cl.order[0];
    if (dim && top[1] < 0.75) continue;
    if (top[1] < 0.55) continue;                     // незнакомый значок: не приписывать его число чужому
    var r = glyphsOfSlot(img, x, y, s, false), txt = r.gl.length ? readDigits(r.gl) : "", unc = r.unc;
    if (!isNum(txt) || unc) {
      var modes = [true, "strip"];
      for (var m = 0; m < 2; m++) {
        var r2 = glyphsOfSlot(img, x, y, s, modes[m]), t2 = r2.gl.length ? readDigits(r2.gl) : "";
        if (isNum(t2) && !r2.unc && t2.length === r2.gl.length) { txt = t2; unc = false; break; }
      }
    }
    var cnt = isNum(txt) && !unc ? parseInt(txt, 10) : (isDim(cell, cl.idx[top[0]]) ? 0 : null);
    out.push({ col: col, row: row, name: top[0], score: top[1], count: cnt });
  }
  return out;
}

// ------------------------------------------------------------------ фото с камеры
/* Проективное преобразование: 4 точки from -> to. */
function homography(from, to) {
  var A = [], i, j, k;
  for (i = 0; i < 4; i++) {
    var x = from[i][0], y = from[i][1], u = to[i][0], v = to[i][1];
    A.push([x, y, 1, 0, 0, 0, -u * x, -u * y, u], [0, 0, 0, x, y, 1, -v * x, -v * y, v]);
  }
  for (i = 0; i < 8; i++) {
    var p = i;
    for (j = i + 1; j < 8; j++) if (Math.abs(A[j][i]) > Math.abs(A[p][i])) p = j;
    var t = A[i]; A[i] = A[p]; A[p] = t;
    if (Math.abs(A[i][i]) < 1e-12) throw new Error("Углы поля стоят неверно");
    for (j = 0; j < 8; j++) if (j !== i) { var f = A[j][i] / A[i][i]; for (k = i; k < 9; k++) A[j][k] -= f * A[i][k]; }
  }
  var h = A.map(function (r, i) { return r[8] / r[i]; });
  return function (x, y) { var w = h[6] * x + h[7] * y + 1; return [(h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w]; };
}
/* Примерные углы пергамента на фото (или null). */
function guessCorners(img) {
  var loose = function (d, i) { var R = d[i], G = d[i + 1], B = d[i + 2]; return R > 95 && R - B > R * 0.26 && G > B * 1.12 && R >= G && G > R * 0.6; };
  var b = parchBlob(img, loose);
  if (b.pts.length < 0.04 * b.hh * b.ww) return null;
  var ex = [[1e9], [1e9], [1e9], [1e9]];      // левый верх, правый верх, правый низ, левый низ
  b.pts.forEach(function (p) {
    var x = p % b.ww, y = Math.floor(p / b.ww);
    [x + y, y - x, -x - y, x - y].forEach(function (v, i) { if (v < ex[i][0]) ex[i] = [v, x, y]; });
  });
  return ex.map(function (e, i) { return [(e[1] + (i === 1 || i === 2 ? 1 : 0)) * b.k, (e[2] + (i > 1 ? 1 : 0)) * b.k]; });
}
/* Вырезает поле по четырём углам и приводит к стандартному виду; map: точка результата -> точка фото. */
function warp(img, map, w, h) {
  var out = new Uint8ClampedArray(w * h * 4), d = img.data, W = img.w, H = img.h;
  var a = map(w / 2, h / 2), b = map(w / 2 + 1, h / 2), step = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(1, Math.min(4, Math.ceil(step)));
  for (var y = 0; y < h; y++) for (var x = 0; x < w; x++) {
    var r = 0, g = 0, bl = 0;
    for (var j = 0; j < n; j++) for (var i = 0; i < n; i++) {
      var p = map(x + (i + 0.5) / n - 0.5, y + (j + 0.5) / n - 0.5), px = Math.min(Math.max(p[0], 0), W - 1.001), py = Math.min(Math.max(p[1], 0), H - 1.001);
      var x0 = px | 0, y0 = py | 0, fx = px - x0, fy = py - y0, o = (y0 * W + x0) * 4, o2 = o + W * 4;
      var w0 = (1 - fx) * (1 - fy), w1 = fx * (1 - fy), w2 = (1 - fx) * fy, w3 = fx * fy;
      r += d[o] * w0 + d[o + 4] * w1 + d[o2] * w2 + d[o2 + 4] * w3;
      g += d[o + 1] * w0 + d[o + 5] * w1 + d[o2 + 1] * w2 + d[o2 + 5] * w3;
      bl += d[o + 2] * w0 + d[o + 6] * w1 + d[o2 + 2] * w2 + d[o2 + 6] * w3;
    }
    var q = (y * w + x) * 4, m = n * n;
    out[q] = r / m; out[q + 1] = g / m; out[q + 2] = bl / m; out[q + 3] = 255;
  }
  return { w: w, h: h, data: out };
}
/* Приводит цвет бумаги к игровому, по участкам: убирает цветовой сдвиг и неровную яркость фото. */
function balance(img) {
  var N = 5, w = img.w, h = img.h, d = img.data, grid = [], x, y, c;
  for (var gy = 0; gy < N; gy++) for (var gx = 0; gx < N; gx++) {
    var xs = [[], [], []];
    for (y = Math.floor(h * gy / N); y < h * (gy + 1) / N; y += 2) for (x = Math.floor(w * gx / N); x < w * (gx + 1) / N; x += 2) {
      var p = (y * w + x) * 4; for (c = 0; c < 3; c++) xs[c].push(d[p + c]);
    }
    grid.push(xs.map(function (a) { return Math.max(median(a), 8); }));
  }
  var mid = [0, 1, 2].map(function (c) { return median(grid.map(function (g) { return g[c]; })); });
  grid.forEach(function (g) { for (var c = 0; c < 3; c++) g[c] = Math.min(Math.max(g[c], mid[c] * 0.6), mid[c] * 1.5); });
  for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
    var fx = Math.min(Math.max(x / w * N - 0.5, 0), N - 1.001), fy = Math.min(Math.max(y / h * N - 0.5, 0), N - 1.001), ix = fx | 0, iy = fy | 0, q = (y * w + x) * 4;
    fx -= ix; fy -= iy;
    for (c = 0; c < 3; c++) {
      var v = (grid[iy * N + ix][c] * (1 - fx) + grid[iy * N + ix + 1][c] * fx) * (1 - fy) + (grid[iy * N + N + ix][c] * (1 - fx) + grid[iy * N + N + ix + 1][c] * fx) * fy;
      d[q + c] = d[q + c] * PARCH[c] / v;
    }
  }
  return img;
}
var PS = 1.5, PM = 24;                       // масштаб и поля выровненного снимка
function analyzePhoto(img, corners) {
  var w = Math.round(REF_W * PS) + 2 * PM, h = Math.round(REF_H * PS) + 2 * PM, box = [PM, PM, w - PM, h - PM];
  var dst = [[PM, PM], [w - PM, PM], [w - PM, h - PM], [PM, h - PM]];
  var H = homography(dst, corners), flat = balance(warp(img, H, w, h)), G = toGray(flat), cells = hexCells(3);
  // уточнение: куда на выровненном снимке попали клетки (углы человек ставит неточно)
  var blur = { w: w, h: h, g: new Float32Array(w * h) }, x, y, i, j;
  for (y = 2; y < h - 2; y++) for (x = 2; x < w - 2; x++) { var t = 0; for (j = -2; j < 3; j++) for (i = -2; i < 3; i++) t += G.g[(y + j) * w + x + i]; blur.g[y * w + x] = t / 25; }
  var score = function (S, q, list) {
    var M = homography(dst, q), tot = 0, R = HEX_DRAW * PS, ap = R * Math.sqrt(3) / 2;
    for (var a = 0; a < list.length; a++) {
      var p = hexCenter(w / 2, h / 2, PS, list[a][0], list[a][1]), inn = 0, e = [];
      for (var b = 0; b < 6; b++) {
        var m = M(p[0] + 0.55 * R * EDGE[b][0], p[1] + 0.55 * R * EDGE[b][1]); inn += sample(S, m[0], m[1]);
        for (var u = -1; u < 2; u++) { var z = M(p[0] + ap * EDGE[b][0] - u * 6 * EDGE[b][1], p[1] + ap * EDGE[b][1] + u * 6 * EDGE[b][0]); e.push(sample(S, z[0], z[1])); }
      }
      inn /= 6;
      for (b = 0; b < 18; b++) tot += Math.max(-10, Math.min(inn - e[b], 30));
    }
    return tot;
  };
  var moved = function (dx, dy, sx, sy) { return dst.map(function (p) { return [(p[0] - w / 2) * sx + w / 2 + dx, (p[1] - h / 2) * sy + h / 2 + dy]; }); };
  var best = dst, bv = -1e9, near = hexCells(2);
  [0.92, 0.96, 1, 1.04, 1.08].forEach(function (sx) { [0.92, 0.96, 1, 1.04, 1.08].forEach(function (sy) {
    for (var dx = -15; dx <= 15; dx += 3) for (var dy = -15; dy <= 15; dy += 3) { var q = moved(dx, dy, sx, sy), v = score(blur, q, near) - 0.3 * (Math.abs(dx) + Math.abs(dy)); if (v > bv) { bv = v; best = q; } }
  }); });
  [[blur, 6], [blur, 3], [G, 2], [G, 1], [G, 0.5]].forEach(function (st) {
    bv = score(st[0], best, cells);
    for (var pass = 0; pass < 6; pass++) {
      var up = false;
      for (var c = 0; c < 4; c++) for (var ax = 0; ax < 2; ax++) for (var sg = -1; sg < 2; sg += 2) {
        var q = best.map(function (p) { return p.slice(); }); q[c][ax] += sg * st[1];
        var v = score(st[0], q, cells); if (v > bv) { bv = v; best = q; up = true; }
      }
      for (ax = 0; ax < 2; ax++) for (sg = -1; sg < 2; sg += 2) {
        q = best.map(function (p) { p = p.slice(); p[ax] += sg * st[1]; return p; });
        v = score(st[0], q, cells); if (v > bv) { bv = v; best = q; up = true; }
      }
      if (!up) break;
    }
  });
  var M2 = homography(dst, best), fin = balance(warp(img, function (x, y) { var p = M2(x, y); return H(p[0], p[1]); }, w, h));
  var r = readBoard(fin, toGray(fin), w / 2, h / 2, PS, box, 7);
  r.flat = fin;
  return r;
}

// ------------------------------------------------------------------ правила и поиск
var NAMES = D_.all, AI = {}, K = NAMES.length;
NAMES.forEach(function (a, i) { AI[a] = i; });
function linked(a, b, same) {
  if (a === b) return !!same;
  var x = D_.recipes[a], y = D_.recipes[b];
  return !!(x && x.indexOf(b) >= 0) || !!(y && y.indexOf(a) >= 0);
}
function relations(same) { return NAMES.map(function (a) { var o = []; NAMES.forEach(function (b, j) { if (linked(a, b, same)) o.push(j); }); return Int32Array.from(o); }); }
function rngOf(seed) { return function () { seed = seed + 0x6D2B79F5 | 0; var t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
var INF = 1 << 29;
var STEP = 1024, PEN = 8;     // цена клетки и наибольший штраф за аспект, которого мало: длина всегда важнее запаса
/* Штраф за аспект по запасу {аспект: число|null}: чем больше аспекта, тем охотнее он идёт в схему. */
function stockPenalty(stock) {
  stock = stock || {};
  var top = 0, out = {};
  Object.keys(stock).forEach(function (a) { var n = stock[a]; if (n !== null && n >= 0 && n > top) top = n; });
  NAMES.forEach(function (a) {
    var n = stock[a];
    out[a] = top <= 0 ? 0 : (n === undefined || n === null || n < 0) ? PEN / 2 : roundEven(PEN * (1 - Math.log1p(n) / Math.log1p(top)));
  });
  return out;
}

function setup(cells, fixed, same, stock) {
  var P = { cells: cells, C: cells.length, rel: relations(same), same: same, term: [] }, ci = {};
  cells.forEach(function (c, i) { ci[c] = i; });
  P.ci = ci;
  P.nb = cells.map(function (c) { var q = c.split(",").map(Number), o = []; NEIGH.forEach(function (d) { var i = ci[key(q[0] + d[0], q[1] + d[1])]; if (i !== undefined) o.push(i); }); return o; });
  var pen = stockPenalty(stock);
  P.w = new Int32Array(P.C * K);
  for (var i0 = 0; i0 < P.C; i0++) NAMES.forEach(function (a, k) { P.w[i0 * K + k] = STEP + pen[a]; });
  AVOID.forEach(function (a) { if (AI[a] !== undefined) for (var i = 0; i < P.C; i++) P.w[i * K + AI[a]] = INF; });      // не открытые игроком аспекты
  Object.keys(fixed).sort().forEach(function (c) { var i = ci[c]; P.w.fill(INF, i * K, i * K + K); P.w[i * K + AI[fixed[c]]] = 0; P.term.push(i * K + AI[fixed[c]]); });
  return P;
}
function table(P, w) {
  var n = P.term.length - 1, size = P.C * K, D = new Array(1 << n);
  for (var S = 1; S < 1 << n; S++) {
    var X = new Int32Array(size).fill(INF), v, i;
    if (!(S & S - 1)) X[P.term[31 - Math.clz32(S)]] = 0;
    else {
      var low = S & -S;
      for (var sub = S - 1 & S; sub; sub = sub - 1 & S) if (sub & low) {
        var A = D[sub], B = D[S ^ sub];
        for (v = 0; v < size; v++) { var t = A[v] + B[v] - w[v]; if (A[v] < INF && B[v] < INF && t < X[v]) X[v] = t; }
      }
    }
    // Дейкстра по корзинам (стоимости целые)
    var lev = [];
    for (v = 0; v < size; v++) if (X[v] < INF) (lev[X[v]] || (lev[X[v]] = [])).push(v);
    for (var d = 0; d < lev.length; d++) {
      var L = lev[d]; if (!L) continue;
      for (i = 0; i < L.length; i++) {
        v = L[i]; if (X[v] !== d) continue;
        var nb = P.nb[(v / K) | 0], rel = P.rel[v % K];
        for (var a = 0; a < nb.length; a++) for (var b = 0; b < rel.length; b++) {
          var u = nb[a] * K + rel[b], c = d + w[u];
          if (c < X[u]) { X[u] = c; (lev[c] || (lev[c] = [])).push(u); }
        }
      }
    }
    D[S] = X;
  }
  return D;
}
function trace(P, D, w, rnd) {
  var used = new Set(), st = [[(1 << P.term.length - 1) - 1, P.term[P.term.length - 1]]];
  while (st.length) {
    var t = st.pop(), S = t[0], v = t[1], X = D[S], d = X[v], o = [];
    used.add(v);
    if (!(S & S - 1) && P.term[31 - Math.clz32(S)] === v) continue;
    P.nb[(v / K) | 0].forEach(function (n) { P.rel[v % K].forEach(function (b) { if (X[n * K + b] + w[v] === d) o.push([[S, n * K + b]]); }); });
    for (var sub = S - 1 & S; sub; sub = sub - 1 & S) if (sub > (S ^ sub) && D[sub][v] + D[S ^ sub][v] - w[v] === d) o.push([[sub, v], [S ^ sub, v]]);
    o[Math.floor(rnd() * o.length)].forEach(function (x) { st.push(x); });
    if (used.size > P.C * 2) break;
  }
  return used;
}
function solveShortest(cells, fixed, same, want, limit, stock) {
  var P = setup(cells, fixed, same, stock), n = P.term.length;
  if (n < 2 || n > 10) return { sols: [], proven: false };
  var t0 = Date.now(), rnd = rngOf(1), heap = [], seen = new Set(), best = null, sols = new Map();
  var len = function (lb) { return Math.floor(lb / STEP); };
  var push = function (ban) {
    var id = ban.slice().sort(function (a, b) { return a - b; }).join(); if (seen.has(id)) return; seen.add(id);
    var w = P.w.slice(); ban.forEach(function (v) { w[v] = INF; });
    var D = table(P, w), lb = D[D.length - 1][P.term[n - 1]];
    if (lb < INF && (best === null || len(lb) === len(best))) heap.push({ lb: lb, ban: ban, D: D, w: w });
  };
  push([]);
  while (heap.length && sols.size < want) {
    if (Date.now() - t0 > limit || heap.length > 60) return { sols: finish(sols, fixed, want, same), proven: best !== null };
    var m = 0; for (var i = 1; i < heap.length; i++) if (heap[i].lb < heap[m].lb) m = i;
    var h = heap.splice(m, 1)[0], clash = null, fresh = [];
    if (best !== null && len(h.lb) > len(best)) break;
    for (var tr = 0; tr < 60; tr++) {
      var by = {}, bad = null, lay = {}, used = trace(P, h.D, h.w, rnd);
      used.forEach(function (v) { var c = (v / K) | 0; if (by[c] !== undefined) bad = [by[c], v]; by[c] = v; lay[P.cells[c]] = NAMES[v % K]; });
      if (bad) { clash = bad; continue; }
      if (best === null) best = h.lb;
      var id = Object.keys(lay).sort().map(function (c) { return c + lay[c]; }).join();
      if (!sols.has(id)) { sols.set(id, { lb: h.lb, lay: lay, id: id }); fresh.push(used); }
      if (sols.size >= want * 3) break;
    }
    if (!fresh.length && clash) { push(h.ban.concat(clash[0])); push(h.ban.concat(clash[1])); }
    // другие схемы той же длины: по очереди запрещаем аспекты найденной
    fresh.slice(0, 2).forEach(function (used) {
      if (sols.size >= want) return;
      Array.from(used).sort(function (a, b) { return a - b; }).forEach(function (v) {
        if (!fixed[P.cells[(v / K) | 0]] && Date.now() - t0 < limit / 2) push(h.ban.concat(v));
      });
    });
  }
  return { sols: finish(sols, fixed, want, same), proven: true };
}
function finish(sols, fixed, want, same) {
  return Array.from(sols.values()).sort(function (a, b) { return a.lb - b.lb || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0); }).slice(0, want).map(function (s) {
    var lay = s.lay;
    var edges = [], placed = {};
    Object.keys(lay).forEach(function (c) {
      if (!fixed[c]) placed[c] = lay[c];
      var q = c.split(",").map(Number);
      NEIGH.slice(0, 3).forEach(function (d) { var n = key(q[0] + d[0], q[1] + d[1]); if (lay[n] && linked(lay[c], lay[n], same)) edges.push([c, n]); });
    });
    return { placed: placed, edges: edges, cost: Object.keys(placed).length };
  });
}
/* Запасной подбор, если точный поиск не уложился во время: случайные деревья, остаются самые короткие. */
function solveGreedy(cells, fixed, same, want, limit) {
  var P = setup(cells, fixed, same), t0 = Date.now(), rnd = rngOf(7), best = INF, sols = new Map();
  for (var it = 0; it < 3000 && Date.now() - t0 < limit; it++) {
    var tree = {}, left = P.term.slice(), v = left.splice(Math.floor(rnd() * left.length), 1)[0], ok = true, cost = 0;
    tree[(v / K) | 0] = v;
    while (left.length && ok) {
      var dist = new Float64Array(P.C * K).fill(1e9), prev = new Int32Array(P.C * K).fill(-1), done = new Uint8Array(P.C * K), open = [], goal = null, i;
      for (var c in tree) { dist[tree[c]] = 0; open.push(tree[c]); }
      while (open.length && !goal) {
        var m = 0; for (i = 1; i < open.length; i++) if (dist[open[i]] < dist[open[m]]) m = i;
        v = open[m]; open[m] = open[open.length - 1]; open.pop(); if (done[v]) continue; done[v] = 1;
        var nb = P.nb[(v / K) | 0], rel = P.rel[v % K];
        for (var a = 0; a < nb.length && !goal; a++) {
          if (tree[nb[a]] !== undefined) continue;
          for (var b = 0; b < rel.length; b++) {
            var u = nb[a] * K + rel[b];
            if (left.indexOf(u) >= 0) { goal = [v, u]; break; }
            if (P.w[u] >= INF) continue;
            var nd = dist[v] + 1 + 0.6 * rnd(); if (nd < dist[u]) { dist[u] = nd; prev[u] = v; open.push(u); }
          }
        }
      }
      if (!goal) { ok = false; break; }
      for (v = goal[0]; tree[(v / K) | 0] === undefined || prev[v] >= 0; v = prev[v]) {
        if (tree[(v / K) | 0] !== undefined) { ok = false; break; }
        tree[(v / K) | 0] = v; cost++;
      }
      tree[(goal[1] / K) | 0] = goal[1]; left.splice(left.indexOf(goal[1]), 1);
    }
    if (!ok || cost > best) continue;
    if (cost < best) { best = cost; sols.clear(); }
    var lay = {}; for (c in tree) lay[P.cells[c]] = NAMES[tree[c] % K];
    var id = Object.keys(lay).sort().map(function (c) { return c + lay[c]; }).join();
    sols.set(id, { lb: cost, lay: lay, id: id });
  }
  return finish(sols, fixed, want, same);
}
function diagnose(cells, fixed, same) {
  var on = Object.keys(fixed).map(function (c) { return fixed[c]; }), ok = NAMES.map(function (a) { return AVOID.indexOf(a) < 0 || on.indexOf(a) >= 0; });
  var P = setup(cells, fixed, same), links = P.rel.map(function (r) { var b = 0n; r.forEach(function (j) { if (ok[j]) b |= 1n << BigInt(j); }); return b; });
  var fc = Object.keys(fixed).sort(), isFixed = new Set(fc.map(function (c) { return P.ci[c]; }));
  var spread = function (can) { var o = 0n, i = 0; while (can) { if (can & 1n) o |= links[i]; can >>= 1n; i++; } return o; };
  var memo = new Map(), next = function (can) { var r = memo.get(can); if (r === undefined) { r = spread(can); memo.set(can, r); } return r; };
  var walk = function (a, b) {
    var c1 = P.ci[a], c2 = P.ci[b], goal = links[AI[fixed[b]]], start = 1n << BigInt(AI[fixed[a]]), budget = 4000;
    if (P.nb[c1].indexOf(c2) >= 0 && (start & goal)) return true;
    var st = [[c1, start, null]];
    while (st.length) {
      if (--budget < 0) return true;
      var t = st.pop(), nx = next(t[1]);
      for (var i = 0; i < P.nb[t[0]].length; i++) {
        var n = P.nb[t[0]][i], hit = isFixed.has(n);
        for (var u = t; u && !hit; u = u[2]) hit = u[0] === n;
        if (hit) continue;
        if ((nx & goal) && P.nb[n].indexOf(c2) >= 0) return true;
        st.push([n, nx, t]);
      }
    }
    return false;
  };
  var left = fc.slice(), groups = [];
  while (left.length) {
    var g = [], todo = [left.pop()];
    while (todo.length) { var c = todo.pop(); g.push(c); left = left.filter(function (n) { if (walk(c, n) && walk(n, c)) { todo.push(n); return false; } return true; }); }
    groups.push(g);
  }
  if (groups.length > 1) {
    groups.sort(function (a, b) { return a.length - b.length; });
    var lone = groups.slice(0, -1).slice(0, 3).map(function (g) { return g.map(function (c) { return fixed[c]; }).join(", "); }).join("; ");
    return { possible: false, why: "На этом поле решения нет: " + lone + " никак не соединить с остальными. Сверьте поле с игрой. Если всё верно, возьмите новую заметку исследования." };
  }
  return { possible: true, why: "Подходящая схема не нашлась: для всех цепочек сразу не хватает места. Сверьте поле с игрой, особенно дыры." };
}
/* Полный поиск: [схемы], доказано ли, объяснение. */
var AVOID = D_.locked.slice();       // аспекты, которые нельзя ставить в схемы
function find(cells, fixed, same, limit, stock, avoid) {
  AVOID = D_.locked.concat(avoid || []);
  var d = diagnose(cells, fixed, same);
  if (!d.possible) return { sols: [], proven: true, why: d.why };
  var r = solveShortest(cells, fixed, same, 4, limit || 12000, stock);
  if (!r.sols.length && !r.proven) r.sols = solveGreedy(cells, fixed, same, 4, 6000);
  r.why = d.why;
  return r;
}

if (IN_NODE) module.exports = { analyze: analyze, readInventory: readInventory, analyzePhoto: analyzePhoto, guessCorners: guessCorners, find: find, solveShortest: solveShortest, solveGreedy: solveGreedy, stockPenalty: stockPenalty, hexCells: hexCells, homography: homography, linked: linked, NEIGH: NEIGH };
else if (typeof importScripts !== "undefined") onmessage = function (ev) {
  var m = ev.data, out;
  try {
    if (m.op === "analyze") out = analyze(m.img);
    else if (m.op === "corners") out = guessCorners(m.img);
    else if (m.op === "photo") out = analyzePhoto(m.img, m.corners);
    else out = find(m.cells, m.fixed, m.same, 0, m.stock, m.avoid);
    postMessage({ id: m.id, out: out });
  } catch (e) { postMessage({ id: m.id, err: String(e.message || e) }); }
};
