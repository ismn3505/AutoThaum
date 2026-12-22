"use strict";
var $ = function (id) { return document.getElementById(id); }, A = window.Android || null;
function el(t, txt, cls) { var e = document.createElement(t); if (txt != null) e.textContent = txt; if (cls) e.className = cls; return e; }
function store(k, v) { try { if (v === undefined) return JSON.parse(localStorage.getItem(k)); localStorage.setItem(k, JSON.stringify(v)); } catch (e) { return null; } }
function status(t) { $("status").textContent = t; }

// ---------------------------------------------------------------- фоновый поток
var wk = new Worker("core.js"), calls = {}, callId = 0;
wk.onmessage = function (e) { var c = calls[e.data.id]; delete calls[e.data.id]; if (e.data.err) c[1](new Error(e.data.err)); else c[0](e.data.out); };
wk.onerror = function (e) { Object.keys(calls).forEach(function (k) { calls[k][1](new Error(e.message || "сбой")); delete calls[k]; }); };
function ask(op, m) { return new Promise(function (ok, no) { m.op = op; m.id = ++callId; calls[m.id] = [ok, no]; wk.postMessage(m); }); }

// ---------------------------------------------------------------- состояние
var APP_VERSION = "1.4.2";
var locked = store("locked") || DATA.defaultLocked.slice(), onlyStock = !!store("onlyStock");   // неоткрытые; «без нулевых»
var S = { R: 3, cells: {} }, stock = store("stock") || {}, undo = [], tool = "hand", drag = null, busy = false, theme = store("theme") || "dark", results = null, pics = {};
function hexCells(R) { var o = []; for (var q = -R; q <= R; q++) for (var r = Math.max(-R, -q - R); r <= Math.min(R, -q + R); r++) o.push(q + "," + r); return o; }
function blank(R, keep) { var c = {}; hexCells(R).forEach(function (k) { c[k] = keep && keep[k] ? keep[k] : { exists: true, aspect: null }; }); return c; }
function snap() { return JSON.stringify(S); }
function change(fn) { undo.push(snap()); if (undo.length > 60) undo.shift(); fn(); refresh(); }
function fixedOf(st) { var f = {}; Object.keys(st.cells).forEach(function (k) { if (st.cells[k].exists && st.cells[k].aspect) f[k] = st.cells[k].aspect; }); return f; }
function refresh() {
  $("rad").textContent = "Радиус " + S.R;
  $("bUndo").disabled = !undo.length;
  $("bFind").disabled = busy || Object.keys(fixedOf(S)).length < 2;
  drawBoard();
  store("field", S);
}

// ---------------------------------------------------------------- рисование
function center(k, g) { var q = k.split(",").map(Number), R = 18 * g; return [1.5 * R * q[0], Math.sqrt(3) * R * (q[1] + q[0] / 2)]; }
function hexPath(c, x, y, r) { c.beginPath(); for (var i = 0; i < 6; i++) c.lineTo(x + r * Math.cos(i * Math.PI / 3), y + r * Math.sin(i * Math.PI / 3)); c.closePath(); }
function has(im) { return im && im.complete && im.naturalWidth; }

/* Рисует поле или схему шириной W; возвращает центры клеток и радиус нажатия. */
function paint(cv, W, st, sol, title) {
  var R = st.R, g = W / ((3 * R + 2) * 18 + 44), RR = 18 * g, sc = sol ? g / 1.18 : g, u = W / 420, top = title ? 30 * u : 0;
  var halfH = Math.sqrt(3) * RR * (R + 0.5), H = 2 * halfH + top + 14 * g, fx = fixedOf(st), lay = Object.assign({}, fx, sol ? sol.placed : {});
  var uses = {}, c = cv.getContext("2d"), fs = 15 * u, ic = 26 * u, rows = [[]], x = 8;
  if (sol) Object.keys(sol.placed).forEach(function (k) { uses[sol.placed[k]] = (uses[sol.placed[k]] || 0) + 1; });
  c.font = fs + "px sans-serif";
  Object.keys(uses).sort().forEach(function (a) {
    var t = a + " ×" + uses[a], w = ic + 6 + c.measureText(t).width + 14;
    if (x + w > W && rows[rows.length - 1].length) { rows.push([]); x = 8; }
    rows[rows.length - 1].push([a, t, x]); x += w;
  });
  cv.width = Math.round(W); cv.height = Math.round(H + (sol ? rows.length * (ic + 8) + 8 : 0));
  c = cv.getContext("2d");
  c.fillStyle = "#ecce8c"; c.fillRect(0, 0, cv.width, cv.height);
  c.strokeStyle = "#785528"; c.lineWidth = 2; c.strokeRect(1, 1, cv.width - 2, cv.height - 2);
  if (title) { c.fillStyle = "#3c230a"; c.font = "bold " + 17 * u + "px sans-serif"; c.textBaseline = "top"; c.fillText(title, 8 * u, 7 * u); }
  var ox = W / 2, oy = top + halfH + 3 * g, pos = {};
  hexCells(R).forEach(function (k) {
    var p = center(k, g), on = st.cells[k] && st.cells[k].exists;
    p = pos[k] = [p[0] + ox, p[1] + oy];
    if (!on && sol) return;
    hexPath(c, p[0], p[1], 14.5 * g);
    c.fillStyle = on ? "#f6dea5" : "#e2c482"; c.fill();
    c.strokeStyle = on ? "#a57d46" : "#c8aa78"; c.lineWidth = Math.max(1, g * 0.6);
    if (!on) c.setLineDash([3 * g, 3 * g]);
    c.stroke(); c.setLineDash([]);
  });
  if (sol) sol.edges.forEach(function (e) {
    var a = pos[e[0]], b = pos[e[1]], l = Math.hypot(b[0] - a[0], b[1] - a[1]), dx = (b[0] - a[0]) / l * 10 * sc, dy = (b[1] - a[1]) / l * 10 * sc;
    c.strokeStyle = "rgba(95,95,100,.65)"; c.lineWidth = 4.2 * sc;
    c.beginPath(); c.moveTo(a[0] + dx, a[1] + dy); c.lineTo(b[0] - dx, b[1] - dy); c.stroke();
  });
  var z = 27 * sc, ks = Object.keys(lay).filter(function (k) { return pos[k]; });
  ks.forEach(function (k) {
    var p = pos[k];
    if (fx[k]) { c.beginPath(); c.arc(p[0], p[1], z / 2 + 1.5 * sc, 0, 7); c.strokeStyle = "#ffcd28"; c.lineWidth = 1.8 * sc; c.stroke(); }
    if (has(pics[lay[k]])) c.drawImage(pics[lay[k]], p[0] - z / 2, p[1] - z / 2, z, z);
  });
  c.textAlign = "center"; c.textBaseline = "top"; c.font = "bold " + 8.2 * g + "px sans-serif"; c.lineJoin = "round";
  ks.forEach(function (k) {
    var p = pos[k], w = c.measureText(lay[k]).width / 2 + 2, lx = Math.min(Math.max(p[0], w), W - w), y = p[1] + z / 2 - (sol ? 3.5 * sc : 0.5);
    c.lineWidth = 2.6 * g; c.strokeStyle = "#fcf0c8"; c.strokeText(lay[k], lx, y);
    c.fillStyle = "#1e0f00"; c.fillText(lay[k], lx, y);
  });
  c.textAlign = "left"; c.textBaseline = "middle"; c.font = fs + "px sans-serif"; c.fillStyle = "#1e0f00";
  if (sol) rows.forEach(function (r, i) {
    r.forEach(function (it) {
      var y = H + 4 + i * (ic + 8);
      if (has(pics[it[0]])) c.drawImage(pics[it[0]], it[2], y, ic, ic);
      c.fillText(it[1], it[2] + ic + 6, y + ic / 2);
    });
  });
  return { pos: pos, hit: RR };
}
var geo = null;
function drawBoard() {
  var cv = $("board"), dpr = Math.min(window.devicePixelRatio || 1, 3), w = cv.clientWidth || 340;
  geo = paint(cv, w * dpr, S, null, null);
  geo.k = cv.width / w;
  if (drag && drag.moved && has(pics[drag.aspect])) { var z = 38 * dpr; cv.getContext("2d").drawImage(pics[drag.aspect], drag.x * geo.k - z / 2, drag.y * geo.k - z / 2, z, z); }
}

// ---------------------------------------------------------------- редактор
function cellAt(e) {
  var b = $("board").getBoundingClientRect(), x = (e.clientX - b.left) * geo.k, y = (e.clientY - b.top) * geo.k, best = null, bd = geo.hit * geo.hit;
  for (var k in geo.pos) { var d = Math.pow(geo.pos[k][0] - x, 2) + Math.pow(geo.pos[k][1] - y, 2); if (d < bd) { bd = d; best = k; } }
  return best;
}
function put(k, tap) {
  var v = S.cells[k];
  if (tool === "erase") { if (v.aspect) change(function () { S.cells[k] = { exists: true, aspect: null }; }); }
  else if (tool === "hole") { if (tap) change(function () { S.cells[k] = { exists: !v.exists, aspect: null }; }); }
  else if (v.aspect !== tool) change(function () { S.cells[k] = { exists: true, aspect: tool }; });
}
var lastK = null, board = $("board");
board.addEventListener("pointerdown", function (e) {
  var k = lastK = cellAt(e);
  if (!k) return;
  try { board.setPointerCapture(e.pointerId); } catch (x) { /* без захвата тоже работает */ }
  if (tool !== "hand") return put(k, true);
  if (S.cells[k].aspect) drag = { from: k, aspect: S.cells[k].aspect, moved: false };
  else status("Выберите аспект в палитре и нажмите на клетку.");
});
board.addEventListener("pointermove", function (e) {
  var k = cellAt(e);
  if (drag) {
    var b = board.getBoundingClientRect();
    drag.x = e.clientX - b.left; drag.y = e.clientY - b.top;
    if (!drag.moved && k === drag.from) return;
    drag.moved = true; drawBoard();
  } else if (lastK && tool !== "hand" && k && k !== lastK) { lastK = k; put(k, false); }
});
function dragEnd(e, cancel) {
  var d = drag, k = cellAt(e);
  lastK = null; drag = null;
  if (!d) return;
  if (!d.moved || cancel || k === d.from || (k && !S.cells[k].exists)) return drawBoard();
  change(function () { S.cells[d.from].aspect = k ? S.cells[k].aspect : null; if (k) S.cells[k].aspect = d.aspect; });
}
board.addEventListener("pointerup", function (e) { dragEnd(e, false); });
board.addEventListener("pointercancel", function (e) { dragEnd(e, true); });

var TOOLS = { hand: ["✋", "Рука: переставить аспект. Вынести за поле: убрать."], erase: ["✕", "Ластик: убрать аспект"], hole: ["⬡", "Дыра: убрать или вернуть клетку"] };
function buildPalette() {
  var p = $("pal");
  p.textContent = "";
  Object.keys(TOOLS).concat(DATA.all).forEach(function (n) {
    var b = el("button");
    b.dataset.n = n;
    b.setAttribute("aria-label", TOOLS[n] ? TOOLS[n][1] : n);
    if (TOOLS[n]) b.textContent = TOOLS[n][0];
    else {
      var i = el("img"); i.alt = ""; i.src = "icons/" + theme + "/" + n + ".png"; b.appendChild(i);
      if (locked.indexOf(n) >= 0) b.classList.add("lk");          // неоткрытый: затемнён
      if (stock[n] !== undefined) { b.appendChild(el("span", stock[n] === null ? "?" : stock[n] < 1000 ? String(stock[n]) : Math.floor(stock[n] / 1000) + "k", "cnt" + (stock[n] ? "" : " zero"))); b.setAttribute("aria-label", n + ", в запасе " + stock[n]); }
    }
    b.onclick = function () { pick(n); };
    p.appendChild(b);
  });
  pick(tool);
}
function pick(n) {
  tool = n;
  Array.prototype.forEach.call($("pal").children, function (b) { b.classList.toggle("on", b.dataset.n === n); });
  $("tool").textContent = TOOLS[n] ? TOOLS[n][1] : n + " (" + (GUIDE.meaning[n] || "") + ")" + (stock[n] != null ? ", в запасе " + stock[n] : "") + ": нажмите на клетку";
}
$("bUndo").onclick = function () { if (undo.length) { S = JSON.parse(undo.pop()); refresh(); } };
$("bLess").onclick = function () { if (S.R > 1) change(function () { S.R--; S.cells = blank(S.R, S.cells); }); };
$("bMore").onclick = function () { if (S.R < 6) change(function () { S.R++; S.cells = blank(S.R, S.cells); }); };
function emptyField() { change(function () { Object.keys(S.cells).forEach(function (k) { S.cells[k] = { exists: S.cells[k].exists, aspect: null }; }); }); };
function newField() { change(function () { S = { R: 3, cells: blank(3) }; }); results = null; showResults(); status("Пустое поле. Выберите аспект в палитре и расставьте по клеткам."); };

// ---------------------------------------------------------------- снимки
function loadImage(blob, max) {
  return new Promise(function (ok, no) {
    var u = URL.createObjectURL(blob), i = new Image();
    i.onload = function () {
      var k = Math.min(1, max / Math.max(i.naturalWidth, i.naturalHeight)), cv = document.createElement("canvas");
      cv.width = Math.round(i.naturalWidth * k); cv.height = Math.round(i.naturalHeight * k);
      var c = cv.getContext("2d"); c.imageSmoothingQuality = "high"; c.drawImage(i, 0, 0, cv.width, cv.height);
      URL.revokeObjectURL(u); ok(cv);
    };
    i.onerror = function () { URL.revokeObjectURL(u); no(new Error("не удалось открыть картинку")); };
    i.src = u;
  });
}
function pixels(cv) { var d = cv.getContext("2d").getImageData(0, 0, cv.width, cv.height); return { w: cv.width, h: cv.height, data: d.data }; }
function accept(r) {
  var ks = Object.keys(r.cells), n = ks.filter(function (k) { return r.cells[k].aspect; }).length, h = ks.filter(function (k) { return !r.cells[k].exists; }).length;
  if (r.radius < 1 || n < 1) return false;
  change(function () {
    S = { R: r.radius, cells: blank(r.radius) };
    ks.forEach(function (k) { S.cells[k] = { exists: r.cells[k].exists, aspect: r.cells[k].aspect }; });
  });
  var inv = r.inventory || [], got = 0;           // список аспектов со скриншота: свежие числа важнее старых
  inv.forEach(function (it) {
    if (it.count === null && stock[it.name] != null) return;       // число не прочиталось: оставляем известное
    stock[it.name] = it.count; if (it.count !== null) got++;
  });
  if (inv.length) { store("stock", stock); buildPalette(); }
  var seen = ks.map(function (k) { return r.cells[k].aspect; }).concat(inv.map(function (it) { return it.name; })), opened = locked.filter(function (a) { return seen.indexOf(a) >= 0; });
  if (opened.length) { locked = locked.filter(function (a) { return opened.indexOf(a) < 0; }); store("locked", locked); buildPalette(); }
  results = null; showResults(); pick("hand");
  status("Аспектов: " + n + ", дыр: " + h + ". Сверьте поле с игрой и нажмите «Найти схемы»." + (inv.length ? " Запасы со списка: прочитано " + got + " из " + inv.length + " чисел." : "") + (opened.length ? " Теперь считаются открытыми: " + opened.join(", ") + "." : ""));
  return true;
}
function setBusy(b) { busy = b; $("bCam").disabled = $("bPic").disabled = b; refresh(); }
function openShot(blob, photo) {
  if (busy) return;
  setBusy(true); status("Распознаю поле…");
  loadImage(blob, photo ? 1800 : 2600).then(function (cv) {
    var toCrop = function () { return ask("corners", { img: pixels(cv) }).then(function (c) { status("Отметьте углы пергамента."); crop(cv, c); }); };
    if (photo) return toCrop();
    return ask("analyze", { img: pixels(cv) }).then(function (r) { if (!accept(r)) return toCrop(); }, toCrop);
  }).catch(function (e) { status("Ошибка: " + e.message); }).then(function () { setBusy(false); });
}
$("bCam").onclick = function () { $("fCam").click(); };
$("bPic").onclick = function () { $("fPic").click(); };
$("fCam").onchange = function () { if (this.files[0]) openShot(this.files[0], true); this.value = ""; };
$("fPic").onchange = function () { if (this.files[0]) openShot(this.files[0], false); this.value = ""; };

// ---------------------------------------------------------------- углы на фото
var CR = null;
function crop(cv, c) {
  var w = cv.width, h = cv.height;
  CR = { img: cv, pts: c || [[w * .2, h * .2], [w * .8, h * .2], [w * .8, h * .8], [w * .2, h * .8]], act: -1 };
  $("crop").style.display = "flex"; drawCrop();
}
function drawCrop() {
  var v = $("cv"), dpr = Math.min(window.devicePixelRatio || 1, 2), W = v.width = v.clientWidth * dpr, H = v.height = v.clientHeight * dpr, c = v.getContext("2d"), m = 24 * dpr, I = CR.img;
  var k = Math.min((W - 2 * m) / I.width, (H - 2 * m) / I.height), ox = (W - I.width * k) / 2, oy = (H - I.height * k) / 2;
  CR.k = k / dpr; CR.ox = ox / dpr; CR.oy = oy / dpr;
  c.drawImage(I, ox, oy, I.width * k, I.height * k);
  var P = CR.pts.map(function (p) { return [p[0] * k + ox, p[1] * k + oy]; });
  c.beginPath(); P.forEach(function (p) { c.lineTo(p[0], p[1]); }); c.closePath(); c.strokeStyle = "#ffcd28"; c.lineWidth = 2.5 * dpr; c.stroke();
  P.forEach(function (p) {
    c.beginPath(); c.arc(p[0], p[1], 15 * dpr, 0, 7); c.fillStyle = "rgba(255,205,40,.3)"; c.fill(); c.lineWidth = 3 * dpr; c.stroke();
    c.beginPath(); c.arc(p[0], p[1], 2.5 * dpr, 0, 7); c.fillStyle = "#fff"; c.fill();
  });
  if (CR.act < 0) return;                                // лупа: палец закрывает угол
  var r = 60 * dpr, p = CR.pts[CR.act], q = P[CR.act], lx = q[0] < W / 2 ? W - r - 8 : r + 8, ly = r + 8, z = r / (2.2 * k);
  c.save(); c.beginPath(); c.arc(lx, ly, r, 0, 7); c.fillStyle = "#000"; c.fill(); c.clip();
  c.drawImage(I, p[0] - z, p[1] - z, 2 * z, 2 * z, lx - r, ly - r, 2 * r, 2 * r);
  c.strokeStyle = "#fff"; c.lineWidth = dpr; c.beginPath(); c.moveTo(lx - r, ly); c.lineTo(lx + r, ly); c.moveTo(lx, ly - r); c.lineTo(lx, ly + r); c.stroke(); c.restore();
  c.beginPath(); c.arc(lx, ly, r, 0, 7); c.strokeStyle = "#ffcd28"; c.lineWidth = 3 * dpr; c.stroke();
}
$("cv").addEventListener("pointerdown", function (e) {
  var b = this.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, bd = 70 * 70;
  CR.act = -1;
  CR.pts.forEach(function (p, i) { var d = Math.pow(p[0] * CR.k + CR.ox - x, 2) + Math.pow(p[1] * CR.k + CR.oy - y, 2); if (d < bd) { bd = d; CR.act = i; } });
  if (CR.act < 0) return;
  var p = CR.pts[CR.act];
  CR.off = [p[0] * CR.k + CR.ox - x, p[1] * CR.k + CR.oy - y];
  try { this.setPointerCapture(e.pointerId); } catch (z) { /* без захвата тоже работает */ }
  drawCrop();
});
$("cv").addEventListener("pointermove", function (e) {
  if (!CR || CR.act < 0) return;
  var b = this.getBoundingClientRect(), lim = function (v, m) { return Math.min(Math.max(v, 0), m - 1); };
  CR.pts[CR.act] = [lim((e.clientX - b.left + CR.off[0] - CR.ox) / CR.k, CR.img.width), lim((e.clientY - b.top + CR.off[1] - CR.oy) / CR.k, CR.img.height)];
  drawCrop();
});
["pointerup", "pointercancel"].forEach(function (t) { $("cv").addEventListener(t, function () { if (CR) { CR.act = -1; drawCrop(); } }); });
function closeCrop() { $("crop").style.display = "none"; CR = null; }
$("cNo").onclick = function () { closeCrop(); status("Фото отменено."); };
$("cOk").onclick = function () {
  if (busy || !CR) return;
  var c = CR;
  closeCrop(); setBusy(true); status("Выравниваю фото и распознаю…");
  ask("photo", { img: pixels(c.img), corners: c.pts }).then(function (r) {
    if (!accept(r)) status("Поле не распознано. Снимите ближе и ровнее, без бликов, и отметьте углы пергамента.");
  }).catch(function (e) { status("Ошибка: " + e.message); }).then(function () { setBusy(false); });
};

// ---------------------------------------------------------------- поиск и схемы
$("bFind").onclick = function () {
  if (busy) return;
  var was = snap(), st = JSON.parse(was), cells = Object.keys(st.cells).filter(function (k) { return st.cells[k].exists; }).sort();
  setBusy(true); status("Ищу кратчайшие схемы…");
  var avoid = locked.concat(onlyStock ? Object.keys(stock).filter(function (a) { return stock[a] === 0; }) : []);
  ask("find", { cells: cells, fixed: fixedOf(st), same: false, stock: stock, avoid: avoid }).then(function (r) {
    if (snap() !== was) return status("Поле изменилось во время поиска. Нажмите «Найти схемы» ещё раз.");
    results = r.sols.length ? { st: st, sols: r.sols, fresh: true, chosen: null } : null;
    showResults();
    if (!results) return status(r.why + (avoid.length ? " Не использовались: " + avoid.slice(0, 12).join(", ") + (avoid.length > 12 ? "…" : "") + " (неоткрытые" + (onlyStock ? " или их 0" : "") + "). Возможно, без них схемы нет." : ""));
    status("Кратчайших схем: " + r.sols.length + ", добавить аспектов: " + r.sols[0].cost + "." + (r.proven ? " Короче не бывает." : " Возможно, есть и короче: поле слишком сложное для полной проверки.") + (Object.keys(stock).some(function (a) { return stock[a]; }) ? " Первыми идут схемы, где больше аспектов из ваших запасов." : ""));
    remember(results);
    $("res").scrollIntoView({ behavior: "smooth" });
  }).catch(function (e) { status("Ошибка: " + e.message); }).then(function () { setBusy(false); });
};
function showResults() {
  var box = $("res");
  box.textContent = "";
  if (results) results.sols.forEach(function (s, i) {
    var card = el("div", null, "card"), cv = el("canvas"), r = el("div", null, "row"), b1 = el("button", "Сохранить"), b2 = el("button", "Поделиться");
    paint(cv, 1000, results.st, s, "Вариант " + (i + 1) + " · клеток: " + s.cost);
    cv.onclick = function () { var f = $("full"), im = el("img"); f.textContent = ""; f.className = ""; im.src = cv.toDataURL(); f.appendChild(im); f.style.display = "block"; };
    b1.onclick = function () {
      var u = cv.toDataURL("image/png"), name = "thaum_" + Date.now() + ".png";
      if (A) status(A.save(u.split(",")[1], name)); else { var a = el("a"); a.href = u; a.download = name; a.click(); }
    };
    b2.onclick = function () { A.share(cv.toDataURL("image/png").split(",")[1]); };
    r.style.marginTop = "8px"; r.appendChild(b1); if (A) r.appendChild(b2);
    if (results.fresh) {                     // «Мой выбор»: только для схем текущего поиска
      var b3 = el("button", results.chosen && results.chosen.n === i ? "✓ Выбрано, отменить" : "Мой выбор");
      b3.onclick = function () { chooseVariant(i); };
      r.appendChild(b3);
    }
    card.appendChild(cv); card.appendChild(r); box.appendChild(card);
  });
}
function chooseVariant(n) {
  // списать из запасов аспекты, которые надо поставить по схеме n; повторно - вернуть
  var prev = results.chosen;
  if (prev) Object.keys(prev.spent).forEach(function (a) { if (stock[a] != null) stock[a] += prev.spent[a]; });
  results.chosen = null;
  if (prev && prev.n === n) {
    store("stock", stock); buildPalette(); showResults();
    return status("Выбор варианта " + (n + 1) + " отменён, аспекты возвращены в запасы.");
  }
  var need = {}, sol = results.sols[n], spent = {}, unknown = [], short = [];
  Object.keys(sol.placed).forEach(function (k) { var a = sol.placed[k]; need[a] = (need[a] || 0) + 1; });
  Object.keys(need).sort().forEach(function (a) {
    var have = stock[a], k = need[a];
    if (have == null) { unknown.push(a); return; }
    if (have < k) short.push(a + " (нужно " + k + ", есть " + have + ")");
    spent[a] = Math.min(have, k); stock[a] = have - spent[a];
  });
  results.chosen = { n: n, spent: spent };
  store("stock", stock); buildPalette(); showResults();
  var list = Object.keys(spent).map(function (a) { return a + " −" + spent[a]; }).join(", ");
  status("Вариант " + (n + 1) + " выбран. Списано: " + (list || "ничего") + "." + (unknown.length ? " Количество неизвестно, не списано: " + unknown.join(", ") + "." : "") + (short.length ? " Не хватает: " + short.join(", ") + "." : "") + " Нажмите ещё раз, чтобы отменить.");
}
$("full").onclick = function () { if (this.classList.contains("z")) this.style.display = "none"; else this.classList.add("z"); };

// ---------------------------------------------------------------- история, меню, справка
function remember(r) {
  var id = JSON.stringify(r.st), h = (store("history") || []).filter(function (x) { return JSON.stringify(x.st) !== id; });
  h.unshift({ t: Date.now(), st: r.st, sols: r.sols });
  store("history", h.slice(0, 40));
}
function closeSheet() { $("sheet").style.display = "none"; }
$("bField").onclick = function () {
  var s = sheet("Поле"), add = function (t, note, f) {
    var b = el("button", t); b.style.cssText = "display:block;width:100%;margin-top:12px"; b.onclick = function () { f(); closeSheet(); };
    s.appendChild(b); s.appendChild(el("p", note, "note"));
  };
  add("Убрать все аспекты", "Клетки и дыры останутся, аспекты исчезнут.", emptyField);
  add("Новое поле", "Пустое поле радиуса 3, как в начале.", newField);
};
function sheet(title) {
  var s = $("sheet"), t = el("div", null, "top"), b = el("button", "Закрыть");
  s.textContent = ""; b.onclick = closeSheet;
  t.appendChild(el("b", title)); t.appendChild(b); s.appendChild(t);
  s.style.display = "block"; s.scrollTop = 0;
  return s;
}
function asp(a, big) {
  var s = el("span", null, "asp" + (big ? " big" : "")), i = el("img");
  i.alt = ""; i.src = "icons/" + theme + "/" + a + ".png";
  s.appendChild(i); s.appendChild(el("span", a + (big ? " (" + GUIDE.meaning[a] + ")" : "")));
  return s;
}
function showLocks() {
  var s = sheet("Какие аспекты ставить"), chk = function (txt, on, f) {
    var l = el("label", null, "opt"), c = el("input"); c.type = "checkbox"; c.checked = on; c.onchange = function () { f(c.checked); };
    l.appendChild(c); l.appendChild(el("span", txt)); s.appendChild(l); return c;
  };
  var save = function () { store("locked", locked); buildPalette(); };
  s.appendChild(el("p", "Выключенные аспекты программа не ставит в схемы. Аспекты GregTech выключены, пока вы их не включите или пока они не попадутся на скриншоте."));
  Object.keys(DATA.addonGroups).forEach(function (g) {
    var names = DATA.addonGroups[g];
    chk("Аспекты " + g + ": " + names.join(", "), !names.some(function (a) { return locked.indexOf(a) >= 0; }), function (on) {
      locked = locked.filter(function (a) { return names.indexOf(a) < 0; }); if (!on) locked = locked.concat(names);
      save(); showLocks(); status("Аспекты " + g + (on ? " включены." : " выключены."));
    });
  });
  chk("Не ставить аспекты, которых у вас 0 (схемы могут стать длиннее)", onlyStock, function (on) { onlyStock = on; store("onlyStock", on); });
  s.appendChild(el("p", "Отдельные аспекты: снимите галочку с тех, что вы ещё не открыли."));
  var g = el("div", null, "stock");
  DATA.all.forEach(function (a) {
    var l = el("label"), c = el("input"); c.type = "checkbox"; c.checked = locked.indexOf(a) < 0; c.setAttribute("aria-label", a);
    c.onchange = function () { locked = locked.filter(function (x) { return x !== a; }); if (!c.checked) locked.push(a); save(); };
    var i = el("img"); i.alt = ""; i.src = "icons/" + theme + "/" + a + ".png";
    l.appendChild(c); l.appendChild(i); l.appendChild(el("span", a)); g.appendChild(l);
  });
  s.appendChild(g);
}
function pair(a) { var p = el("div"); p.appendChild(asp(GUIDE.recipes[a][0])); p.appendChild(document.createTextNode("+ ")); p.appendChild(asp(GUIDE.recipes[a][1])); return p; }
$("bMenu").onclick = function () {
  var s = sheet("Меню"), add = function (t, f) { var b = el("button", t); b.style.cssText = "display:block;width:100%;margin-top:10px"; b.onclick = f; s.appendChild(b); };
  add("История", showHistory);
  add("Запасы аспектов", showStock);
  add("Аспекты аддонов и неоткрытые", showLocks);
  add("Как получить аспекты", function () { showGuide(0); });
  add("Справка", showHelp);
  add("Проверить обновления (у вас " + APP_VERSION + ")", function () {
    if (A && A.openReleases) A.openReleases(); else window.open("https://github.com/ismn3505/AutoThaum/releases/latest");
  });
  add(theme === "dark" ? "Светлая тема" : "Тёмная тема", function () { setTheme(theme === "dark" ? "light" : "dark"); closeSheet(); });
};
function showHistory() {
  var s = sheet("История"), h = store("history") || [];
  if (!h.length) s.appendChild(el("p", "Пока пусто. Найденные схемы сохраняются сюда сами."));
  h.forEach(function (x) {
    var c = el("div", null, "card"), cv = el("canvas"), r = el("div", null, "row"), b = el("button", "Открыть"), d = el("button", "Удалить");
    paint(cv, 600, x.st, x.sols[0], new Date(x.t).toLocaleString("ru") + " · клеток: " + x.sols[0].cost);
    b.onclick = function () { change(function () { S = JSON.parse(JSON.stringify(x.st)); }); results = { st: x.st, sols: x.sols }; showResults(); closeSheet(); status("Открыта запись из истории."); };
    d.onclick = function () {
      if (d.textContent === "Удалить") { d.textContent = "Точно удалить?"; return; }
      store("history", (store("history") || []).filter(function (y) { return y.t !== x.t; })); showHistory();
    };
    r.style.marginTop = "8px"; r.appendChild(b); r.appendChild(d); c.appendChild(cv); c.appendChild(r); s.appendChild(c);
  });
}
function showStock() {
  var s = sheet("Запасы аспектов"), g = el("div", null, "stock"), r = el("div", null, "row"), clr = el("button", "Сбросить все");
  s.appendChild(el("p", "Впишите, сколько у вас каждого аспекта. Схемы останутся самыми короткими, но первыми пойдут те, где больше аспектов, которых у вас много. Пустое поле - количество неизвестно."));
  DATA.all.forEach(function (a) {
    var l = el("label"), i = el("img"), inp = el("input");
    i.alt = ""; i.src = "icons/" + theme + "/" + a + ".png";
    inp.type = "number"; inp.min = "0"; inp.inputMode = "numeric"; inp.value = stock[a] == null ? "" : stock[a]; inp.setAttribute("aria-label", a);
    inp.onchange = function () {
      var v = inp.value.trim();
      if (v === "") delete stock[a]; else stock[a] = Math.max(0, Math.floor(Number(v)) || 0);
      store("stock", stock); buildPalette();
    };
    l.appendChild(i); l.appendChild(el("span", a)); l.appendChild(inp); g.appendChild(l);
  });
  clr.onclick = function () {
    if (clr.textContent === "Сбросить все") { clr.textContent = "Точно сбросить?"; return; }
    stock = {}; store("stock", stock); buildPalette(); showStock(); status("Количества аспектов сброшены.");
  };
  r.style.marginTop = "12px"; r.appendChild(clr);
  s.appendChild(g); s.appendChild(r);
}
function showGuide(tab) {
  var s = sheet("Как получить аспекты"), t = el("div", null, "row tabs");
  ["Таумометр", "Соединение"].forEach(function (n, i) { var b = el("button", n, i === tab ? "on" : ""); b.onclick = function () { showGuide(i); }; t.appendChild(b); });
  s.appendChild(t);
  var head = function (n, l) { var h = el("h3", n + ". "); l.forEach(function (a) { h.appendChild(asp(a, true)); }); s.appendChild(h); };
  if (tab === 0) {
    s.appendChild(el("h2", "Подготовка"));
    GUIDE.prepare.forEach(function (x, i) { s.appendChild(el("p", (i + 1) + ". " + x)); });
    s.appendChild(el("h2", "Как сканировать"));
    s.appendChild(el("p", "Наведите таумометр на блок, моба или брошенный предмет и держите правую кнопку мыши, пока сканирование не закончится. Новый аспект откроется, только если вы уже знаете обе его части, поэтому идите по порядку. Если знаний не хватает, получите недостающий аспект соединением."));
    GUIDE.scan.forEach(function (x, i) {
      head(i + 1, x[1]);
      if (x[0]) { var p = el("p", "Сканировать: "); p.appendChild(el("b", x[0])); s.appendChild(p); }
      x[1].forEach(function (a) { var q = el("div", x[0] ? "Или соединить:" : "Соединить:"); q.appendChild(pair(a)); s.appendChild(q); });
      if (x[3]) s.appendChild(el("p", x[3], "note"));
    });
  } else {
    s.appendChild(el("p", "Выберите на столе исследований два аспекта и соедините их. Одно соединение тратит по одному очку каждого и даёт одно очко нового. Порядок такой, что обе части уже получены раньше."));
    GUIDE.order.forEach(function (a, i) {
      head(i + 1, [a]); s.appendChild(pair(a));
      if (GUIDE.addonFrom[a]) s.appendChild(el("p", "Аддон " + GUIDE.addonFrom[a] + "." + (a !== "Infernus" && a !== "Tempus" ? " Состав взят с вики, на вашем сервере не проверен." : ""), "note"));
    });
  }
}
function showHelp() {
  var s = sheet("Справка");
  [["Быстрый старт", "1. Нажмите «Камера» и снимите экран со столом исследований или выберите готовый скриншот.\n2. На фото проверьте четыре точки: они должны стоять на углах пергамента.\n3. Сверьте поле с игрой. Ошибку исправьте в редакторе.\n4. Нажмите «Найти схемы». Появятся до четырёх самых коротких."],
   ["Как снимать", "Держите телефон прямо напротив экрана. Пергамент должен занимать большую часть кадра, без бликов и смаза. Если по экрану идут полосы, отойдите чуть дальше."],
   ["Скриншот с компьютера", "Отправьте его себе в мессенджер, откройте на телефоне и нажмите «Поделиться», затем AutoThaum. Скриншот распознаётся точнее фото."],
   ["Редактор", "Выберите аспект и нажмите на клетку. Рука переставляет аспекты, ластик убирает, «дыра» убирает или возвращает клетку. «↶ Назад» возвращает предыдущий шаг. «Поле…»: убрать все аспекты или начать новое поле."],
   ["Что проверить на поле", "Аспекты и дыры. Если что-то определилось неверно, особенно на фото, поставьте правильный аспект из палитры."],
   ["Запасы аспектов", "Программа читает количество со списка аспектов на скриншоте (не с фото камеры) и запоминает его; скриншоты разных страниц списка дополняют друг друга. Меню → «Запасы аспектов»: здесь можно поправить или вписать число вручную. Количество не делает схемы длиннее, но среди самых коротких первыми идут те, где больше аспектов, которых у вас много. Например, при 150 Praecantatio он охотнее станет посредником. Число видно в углу плитки в палитре. Кнопка «Мой выбор» под схемой вычитает из запасов аспекты, которые надо поставить по ней; повторное нажатие возвращает их."],
   ["Аддоны и неоткрытые аспекты", "Меню → «Аспекты аддонов и неоткрытые»: включите аспекты GregTech или Forbidden Magic, если они есть в вашей сборке, и снимите галочки с аспектов, которые вы ещё не открыли. Там же можно запретить ставить аспекты, которых у вас 0. Выключенные аспекты в палитре затемнены."],
   ["Правила", "Соседние клетки соединяются, если один аспект входит в состав другого. Например, Lux = Aer + Ignis. Одинаковые аспекты не соединяются."],
   ["Интернет", "Не нужен: всё считается на телефоне, снимки никуда не отправляются."]
  ].forEach(function (x) { s.appendChild(el("h2", x[0])); s.appendChild(el("p", x[1])); });
}
function setTheme(t) { theme = t; store("theme", t); document.body.className = t === "light" ? "light" : ""; buildPalette(); }

// ---------------------------------------------------------------- вызывается оболочкой Android
window.onBack = function () {
  if ($("full").style.display === "block") $("full").style.display = "none";
  else if (CR) $("cNo").click();
  else if ($("sheet").style.display === "block") closeSheet();
  else return "exit";
  return "ok";
};
window.onShared = function () {
  fetch("shared?" + Date.now()).then(function (r) { if (!r.ok) throw new Error("картинка недоступна"); return r.blob(); })
    .then(function (b) { openShot(b, false); }).catch(function (e) { status("Ошибка: " + e.message); });
};

S.cells = blank(3);
var old = store("field");
if (old && old.cells && old.R) S = old;
setTheme(theme);
refresh();
Promise.all(DATA.all.map(function (a) {
  return new Promise(function (ok) { var i = pics[a] = new Image(); i.onload = i.onerror = ok; i.src = "icons/light/" + a + ".png"; });
})).then(function () { refresh(); if (A && A.hasShared()) window.onShared(); });
window.addEventListener("resize", function () { drawBoard(); if (CR) drawCrop(); });
