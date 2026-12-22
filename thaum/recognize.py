"""Распознавание скриншота стола исследований: поле, иконки аспектов, количества."""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageFilter
from . import layout as L
from . import aspects as A


def data_dir():
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "data")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


N = L.ICON            # 30: размер шаблона
PAD = 2               # допуск на сдвиг, пикселей
_yy, _xx = np.mgrid[0:N, 0:N]
_d = np.hypot(_xx - (N - 1) / 2.0, _yy - (N - 1) / 2.0)
DISC = _d <= 13.5
SLOT_MASK = DISC & ~(((_xx - (N - 1) / 2.0) > -1) & ((_yy - (N - 1) / 2.0) > 3))   # без числа
RING = _d > 14.5      # края ячейки: по ним оцениваем фон


def _shifts(cell_im):
    """Окна NxN с допуском на сдвиг; cell_im -> (N+2*PAD) квадрат."""
    a = np.asarray(cell_im.convert("RGB"), dtype=np.float32)
    out = []
    for dy in range(2 * PAD + 1):
        for dx in range(2 * PAD + 1):
            out.append(a[dy:dy + N, dx:dx + N])
    return out


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-6 else v


class Templates:
    def __init__(self, exclude=()):
        self.names, self.imgs, self.kind, self.files = [], [], [], []
        d = os.path.join(data_dir(), "icons")
        for f in sorted(os.listdir(d)):
            if f.lower().endswith(".png") and not any(e in f for e in exclude):
                self.names.append(f.rsplit(".", 1)[0].split("__")[0])
                self.kind.append("board" if "__board" in f else "slot")
                self.files.append(f)
                self.imgs.append(np.asarray(Image.open(os.path.join(d, f)).convert("RGB"), dtype=np.float32))
        # векторы для NCC (список аспектов: фон = дерево)
        self.M = np.stack([self._vec(t) for t in self.imgs])
        self.is_slot = np.array([k == "slot" for k in self.kind])
        self.bright = np.array([float(np.percentile(im[SLOT_MASK].mean(1), 97)) for im in self.imgs])
        dp = os.path.join(d, "..", "dim.json")
        dim = set(json.load(open(dp))) if os.path.exists(dp) else set()
        self.dim = np.array([f in dim for f in self.files])

    @staticmethod
    def _vec(a):
        v = a[SLOT_MASK]
        v = v - v.mean(0, keepdims=True)
        return _unit(v.reshape(-1))

    def classify_slot(self, cell_im):
        """cell_im: (N+2*PAD) квадрат. Лучшие совпадения по NCC с допуском на сдвиг."""
        V = np.stack([self._vec(w) for w in _shifts(cell_im)], axis=1)   # (dim, shifts)
        sc = (self.M @ V).max(1)
        best, idx = {}, {}
        for k, (n, s_, ok) in enumerate(zip(self.names, sc, self.is_slot)):
            if not ok:
                continue
            if s_ > best.get(n, -2.0):
                best[n], idx[n] = float(s_), k
        self.last_idx = idx
        return sorted(best.items(), key=lambda kv: -kv[1])

    def is_dim(self, cell_im, name):
        """Иконка затемнена (количество 0)? Сравнение яркости с эталоном того же аспекта."""
        k = self.last_idx[name]
        arr = np.asarray(cell_im, dtype=np.float32)[PAD:PAD + N, PAD:PAD + N][SLOT_MASK]
        b = float(np.percentile(arr.mean(1), 97))
        ratio = b / max(self.bright[k], 1.0)
        return ratio < 1.35 if self.dim[k] else ratio < 0.65


PARCH = np.array([218, 166, 90], dtype=np.float32)


def crop_cell(img, x, y, s):
    return L.crop_icon(img, x, y, s, N + 2 * PAD)


# --- распознавание цифр (шрифт Minecraft), шаблоны из data/digits.json ---
def _drop_top(white):
    """Убрать белые пятна, связанные с верхним краем окна (это иконка над числом, а не цифры)."""
    m = np.zeros_like(white)
    m[0] = white[0]
    while True:
        g = m.copy()
        g[1:] |= m[:-1]; g[:-1] |= m[1:]; g[:, 1:] |= m[:, :-1]; g[:, :-1] |= m[:, 1:]
        g &= white
        if (g == m).all():
            return white & ~m
        m = g


def glyphs_of_slot2(img, x, y, s, wide=False):
    """Число в правом нижнем углу ячейки: глифы справа налево (цифры выровнены по правому краю)."""
    x0, x1 = int(round(x - 4 * s)), int(round(x + 17 * s))
    if wide == "strip":                             # светлая иконка касается числа: срезать её сверху
        y0, y1 = int(round(y + 3 * s)), int(round(y + 17 * s))
    elif wide:
        y0, y1 = int(round(y + 4 * s)), int(round(y + 17 * s))
    else:
        y0, y1 = int(round(y + 6 * s)), int(round(y + 15 * s))
    sub = np.asarray(img.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.int16)
    white = (sub.min(-1) > 200)
    if wide == "strip":
        white = _drop_top(white)
    hb = int(round(7 * s)) + 1                      # строка цифр: полоса высотой в цифру, где больше всего белого
    if wide and white.shape[0] > hb:                # широкое окно (в нижних рядах числа сдвинуты)
        # строку ищем по правому краю, где всегда стоит последняя цифра (слева может светиться иконка)
        # при равенстве берём полосу, где меньше белого слева (меньше захвачено иконки)
        cnt = (white[:, -int(round(8 * s)):].sum(1) * 1000 - white.sum(1)) if wide == "strip" else white.sum(1)
        r0 = int(np.argmax([cnt[r:r + hb].sum() for r in range(white.shape[0] - hb + 1)]))
        white = white[r0:r0 + hb]
    cols = np.nonzero(white.any(0))[0]
    if len(cols) == 0:
        return [], False
    groups, cur = [], [cols[0]]
    for c in cols[1:]:
        if c - cur[-1] <= 1:
            cur.append(c)
        else:
            groups.append(cur)
            cur = [c]
    groups.append(cur)
    W = white.shape[1]
    # самая правая группа должна заканчиваться у правого края ячейки
    res = []
    last_left = None
    uncertain = False
    for g in reversed(groups):
        w = g[-1] - g[0] + 1
        blk = white[:, g[0]:g[-1] + 1]
        rows = np.nonzero(blk.any(1))[0]
        h = rows[-1] - rows[0] + 1
        if h < 5 * s - 0.6 or w > 6 * s + 1:
            if res:
                if last_left - g[-1] <= 3 * s + 1:
                    uncertain = True     # слева вплотную белая деталь иконки: цифра могла слиться с ней
                break
            continue
        if last_left is None:
            if g[-1] < W - 1 - 7 * s:        # слишком далеко от правого края: не число
                return [], False
        elif last_left - g[-1] > 3 * s + 1:      # разрыв больше межбуквенного
            break
        res.append(blk[rows[0]:rows[-1] + 1])
        last_left = g[0]
        if len(res) == 4:
            break
    return res[::-1], uncertain


def glyphs_of_slot(img, x, y, s):
    return glyphs_of_slot2(img, x, y, s)[0]


def glyph_feat(blk):
    im = Image.fromarray((blk * 255).astype(np.uint8)).resize((5, 7), Image.BILINEAR)
    f = (np.asarray(im, dtype=np.float32) / 255.0).reshape(-1)
    ratio = blk.shape[1] / max(blk.shape[0], 1)
    return f, ratio


class Digits:
    def __init__(self):
        p = os.path.join(data_dir(), "digits.json")
        self.t = json.load(open(p)) if os.path.exists(p) else {}

    def read(self, glyphs, thr=4.0):
        """Читает число справа налево; глиф, непохожий ни на одну цифру (белая деталь иконки), отсекается."""
        out = []
        for blk in reversed(glyphs):
            f, ratio = glyph_feat(blk)
            best, bd = None, 1e9
            for d, lst in self.t.items():
                for ff, rr in lst:
                    dist = float(np.abs(np.array(ff) - f).sum()) + 3.0 * abs(rr - ratio)
                    if dist < bd:
                        best, bd = d, dist
            if best is None or bd > thr:
                break
            out.append(best)
        return "".join(reversed(out))


class Analysis:
    pass


def _empty_slot(cell_im):
    """Пустая ячейка: только фон-дерево, нет ни одного яркого пикселя вне зоны числа."""
    a = np.asarray(cell_im.convert("RGB"), dtype=np.float32)[PAD:PAD + N, PAD:PAD + N][SLOT_MASK]
    return float(a.max()) < 82.0


def read_inventory(img, cx, cy, s, tpl, digits):
    """Окно запасов: [{col,row,name,score,count,...}] для непустых ячеек."""
    out = []
    for col in range(L.COLS):
        for row in range(L.ROWS):
            x, y = L.slot_center(cx, cy, s, col, row)
            cell = crop_cell(img, x, y, s)
            dim = _empty_slot(cell)
            order = tpl.classify_slot(cell)
            if dim and order[0][1] < 0.75:     # тёмная ячейка и ничего похожего на иконку
                continue
            if order[0][1] < 0.55:             # незнакомый значок (аспект аддона): не приписывать его число чужому
                continue
            gl, unc = glyphs_of_slot2(img, x, y, s)
            txt = digits.read(gl) if gl else ""
            if not txt.isdigit() or unc:              # не прочиталось: число могло съехать вниз или вверх
                for mode in (True, "strip"):
                    gl2, unc2 = glyphs_of_slot2(img, x, y, s, wide=mode)
                    t2 = digits.read(gl2) if gl2 else ""
                    if t2.isdigit() and not unc2 and len(t2) == len(gl2):   # опознаны все цифры, ничего не отброшено
                        txt, unc = t2, False
                        break
            if txt.isdigit() and not unc:
                cnt = int(txt)
            else:
                cnt = 0 if tpl.is_dim(cell, order[0][0]) else None     # None = не удалось прочитать
            out.append(dict(col=col, row=row, name=order[0][0], score=order[0][1], second=order[1],
                            count=cnt, x=x, y=y))
    return out


BW = 34               # окно сравнения на пергаменте
_by, _bx = np.mgrid[0:BW, 0:BW]
_br = np.hypot(_bx - (BW - 1) / 2.0, _by - (BW - 1) / 2.0)
B_CORNER = _br > 16.5         # углы окна: здесь виден только фон
B_INNER = _br < 10


def _hexness(w, bg):
    """Насколько контур клетки - шестиугольник (стороны ближе к центру, чем углы), а не круглое кольцо Vacuos."""
    g = (bg - w) @ np.array([0.3, 0.59, 0.11])
    best = -9.0
    a = np.radians(60.0 * np.arange(6))
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            def at(r, t):
                c = (BW + 2 * PAD - 1) / 2.0
                return np.mean([L._sample(g, c + ox + r * np.cos(v), c + oy + r * np.sin(v)) for v in t])
            side = a + np.pi / 6
            best = max(best, (at(12.1, side) + at(14, a) - at(12.1, a) - at(14.2, side)) / 2)
    return best


def _shadow(c, blur=1.0, k=0.8):
    """Мягкая тёмная тень под иконкой, как в игре: только по ней и видны бледные Messis, Spiritus, Meto."""
    al = c[..., 3] / 255.0
    sh = Image.fromarray((al * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur))
    sh = np.clip(np.asarray(sh, dtype=np.float32) / 255.0 * k, 0, 0.85)
    full = al + sh * (1 - al)
    return np.dstack([c[..., :3] * (al / np.maximum(full, 1e-3))[..., None], full * 255]).astype(np.float32)


class BoardClassifier:
    """Узнаёт аспект на пергаменте для всех аспектов сразу: чистая иконка накладывается на фон клетки
    и сравнивается с тем, что видно. Где чистой иконки нет (аддоны), берётся вырезка из списка."""

    def __init__(self, tpl):
        names, T, M = [], [], []
        d = os.path.join(data_dir(), "sprites")
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith(".png"):
                continue
            im = Image.open(os.path.join(d, f)).convert("RGBA")
            for k in (30, 32):
                c = np.zeros((BW, BW, 4), np.float32)
                o = (BW - k) // 2
                c[o:o + k, o:o + k] = np.asarray(im.resize((k, k), Image.LANCZOS))
                names.append(f[:-4])
                T.append(_shadow(c))
                M.append(_br <= 16.5)
        clean = set(names)
        for n, im, kind in zip(tpl.names, tpl.imgs, tpl.kind):
            if kind != "slot" or n in clean:
                continue
            bg = np.median(im[RING], axis=0)
            c = np.zeros((BW, BW, 4), np.float32)
            m = np.zeros((BW, BW), bool)
            o = (BW - N) // 2
            c[o:o + N, o:o + N, :3] = im
            c[o:o + N, o:o + N, 3] = np.clip((np.abs(im - bg).sum(-1) - 25) * 6, 0, 255) * DISC
            m[o:o + N, o:o + N] = SLOT_MASK
            names.append(n)
            T.append(_shadow(c))
            M.append(m)
        for f, n in (("spiritus_game.png", "Spiritus"),):        # вырезано из игры: на пергаменте Spiritus светлый, не как чистая иконка
            names.append(n)
            T.append(np.asarray(Image.open(os.path.join(data_dir(), f)).convert("RGBA"), dtype=np.float32))
            M.append(_br <= 16.5)
        for f in ("empty_cell.png", "empty_hover.png"):      # пустая клетка: обычная и подсвеченная под курсором
            names.append("")
            T.append(np.asarray(Image.open(os.path.join(data_dir(), f)).convert("RGBA"), dtype=np.float32))
            M.append(_br <= 16.5)
        self.names = names
        T = np.stack(T)
        self.rgb, self.al = T[..., :3], T[..., 3:] / 255.0
        self.m = np.stack(M).astype(np.float32)

    @staticmethod
    def window(img, x, y, s):
        """(окно, фон клетки, доля середины клетки, непохожая на фон)."""
        w = np.asarray(L.crop_icon(img, x, y, s, BW + 2 * PAD), dtype=np.float32)
        mid = w[PAD:PAD + BW, PAD:PAD + BW]
        bg = np.median(mid[B_CORNER], axis=0)
        return w, bg, float((np.sqrt(((mid - bg) ** 2).sum(-1))[B_INNER] > 45).mean())

    def __call__(self, w, bg):
        """[(аспект, сходство)] по убыванию; "" - пустая клетка.
        Сила рисунка: насколько он ярок против эталона. У рун и пятен бумаги она мала, такие совпадения отбрасываются."""
        T = (self.rgb - bg) * self.al * self.m[..., None]
        t2 = (T ** 2).sum((1, 2, 3)) + 1e-6
        best, amp = np.full(len(self.names), -1.0), np.zeros(len(self.names))
        for dy in range(2 * PAD + 1):
            for dx in range(2 * PAD + 1):
                D = w[dy:dy + BW, dx:dx + BW] - bg
                num = np.tensordot(T, D, axes=3)
                dn = np.sqrt(np.tensordot(self.m, (D ** 2).sum(-1), axes=([1, 2], [0, 1]))) + 1e-6
                sc = num / (np.sqrt(t2) * dn)
                up = sc > best
                best, amp = np.where(up, sc, best), np.where(up, num / t2, amp)
        r = {"": -1.0}
        for n, v, k in zip(self.names, best, amp):
            if not n or k >= MIN_AMP:
                r[n] = max(r.get(n, -1.0), float(v))
        if "Vacuos" in r and r["Vacuos"] - r[""] - 0.003 * _hexness(w, bg) < 0.215:     # кольцо похоже на контур пустой клетки
            r.pop("Vacuos", None)
        return sorted(r.items(), key=lambda kv: -kv[1])


MIN_AMP, ICON_SCORE = 0.40, 0.58     # сила рисунка и сходство, чтобы считать аспектом


def read_board(img, a, cx, cy, s, bbox, tpl, max_radius=6):
    g = L._gray(a)
    x0, y0, x1, y1 = bbox
    if getattr(tpl, "board", None) is None:
        tpl.board = BoardClassifier(tpl)
    cells = {}
    for q, r in L.hex_cells(max_radius):
        x, y = L.hex_center(cx, cy, s, q, r)
        if not (x0 + 14 * s < x < x1 - 14 * s and y0 + 14 * s < y < y1 - 14 * s):
            continue
        w, bg, frac = tpl.board.window(img, x, y, s)
        dark = sum(1 for v in L.edge_strength(g, x, y, L.HEX_DRAW * s) if v > 10)
        order = tpl.board(w, bg)
        name, score = order[0]
        has_icon = bool(name) and score >= ICON_SCORE
        info = dict(x=x, y=y, exists=has_icon or dark >= 5 or (not name and score >= 0.6), icon=has_icon, aspect=None, score=None, frac=frac, best=order[0])
        if has_icon:
            (info["aspect"], info["score"]), info["second"] = order[0], (order + [("", 0.0)])[1]
        cells[(q, r)] = info
    return cells


def analyze(img, tpl=None, digits=None):
    img = img.convert("RGB")
    tpl = tpl or Templates()
    digits = digits or Digits()
    a = L.to_np(img)
    cx, cy, s, bbox = L.locate(a)
    res = Analysis()
    res.center, res.scale, res.bbox = (cx, cy), s, bbox
    res.cells = read_board(img, a, cx, cy, s, bbox, tpl)
    # сетка - правильный шестиугольник; клетка внутри него без нарисованного контура - дыра (ставить туда нельзя)
    ex = [k for k, v in res.cells.items() if v["exists"]]
    ring = {}
    for q, r in ex:
        k = max(abs(q), abs(r), abs(q + r))
        ring[k] = ring.get(k, 0) + 1
    res.radius = 0
    for k in range(1, 8):                    # кольцо k засчитывается, если нарисована хотя бы половина его клеток
        if ring.get(k, 0) >= 3 * k:
            res.radius = k
        else:
            break
    for q, r in L.hex_cells(res.radius):
        info = res.cells.get((q, r))
        if info is None:
            x, y = L.hex_center(cx, cy, s, q, r)
            info = dict(x=x, y=y, exists=False, icon=False, aspect=None, score=None)
            res.cells[(q, r)] = info
    for k, v in res.cells.items():
        if max(abs(k[0]), abs(k[1]), abs(k[0] + k[1])) > res.radius:
            v["exists"] = False
    res.inventory = read_inventory(img, cx, cy, s, tpl, digits)
    return res


UNKNOWN_COUNT = 5     # если число не удалось прочитать, считаем, что аспекта хватает


def merge_inventory(analyses):
    """Склеивает запасы с нескольких скриншотов (страницы списка): {аспект: количество|None}."""
    inv = {}
    for an in analyses:
        for i in an.inventory:
            n, c = i["name"], i["count"]
            if n not in inv or (inv[n] is None and c is not None):
                inv[n] = c
    return inv
