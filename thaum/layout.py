"""Геометрия экрана стола исследований: пергамент (поле), список аспектов, гекс-сетка."""
import math
import numpy as np
from PIL import Image

# Опорные размеры (скриншот 856x512, GUI-масштаб игрока). Всё остальное считается от пергамента.
REF_BOARD_W = 288.0
REF_BOARD_H = 290.0
HEX_DRAW = 14.0                    # радиус нарисованного контура (меньше шага решётки)
HEX_R = 18.0                       # радиус шестиугольника (центр-вершина) в опорном масштабе
SLOT0 = (-302.2, -69.5)            # центр первой ячейки списка аспектов относительно центра поля
SLOT_PITCH = (32.1, 32.5)
ICON = 30                          # размер канонической иконки, пикселей
COLS, ROWS = 5, 5


def to_np(im):
    return np.asarray(im.convert("RGB"), dtype=np.int16)


def parchment_mask(a):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    return (R > 165) & (R < 252) & (G > 120) & (G < 218) & (B > 55) & (B < 155) & ((R - B) > 55)


def find_board(a):
    """Возвращает (cx, cy, s): центр поля в пикселях и масштаб относительно опорного."""
    m = parchment_mask(a)
    H, W = m.shape
    # крупные блоки: считаем на сетке 4x4 и берём самую большую связную компоненту
    k = 4
    hh, ww = H // k, W // k
    g = m[:hh * k, :ww * k].reshape(hh, k, ww, k).mean(axis=(1, 3)) > 0.5
    seen = np.zeros_like(g)
    best = None
    for y in range(hh):
        for x in range(ww):
            if g[y, x] and not seen[y, x]:
                stack = [(y, x)]
                seen[y, x] = True
                pts = []
                while stack:
                    cy, cx = stack.pop()
                    pts.append((cy, cx))
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < hh and 0 <= nx < ww and g[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
                if best is None or len(pts) > len(best):
                    best = pts
    if best is None or len(best) < 200:
        raise ValueError("Не найден пергамент с полем исследования")
    ys = np.array([p[0] for p in best]) * k
    xs = np.array([p[1] for p in best]) * k
    # устойчивые границы: по проекциям, чтобы рваные края не мешали
    mm = np.zeros((hh, ww), bool)
    for y, x in best:
        mm[y, x] = True
    cols = np.nonzero(mm.sum(0) > hh * 0.15)[0]
    rows = np.nonzero(mm.sum(1) > ww * 0.15)[0]
    x0, x1 = cols.min() * k, (cols.max() + 1) * k
    y0, y1 = rows.min() * k, (rows.max() + 1) * k
    s = ((x1 - x0) / REF_BOARD_W + (y1 - y0) / REF_BOARD_H) / 2.0
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0, s, (x0, y0, x1, y1)


def hex_center(cx, cy, s, q, r):
    R = HEX_R * s
    return cx + 1.5 * R * q, cy + math.sqrt(3) * R * (r + q / 2.0)


def hex_cells(radius):
    out = []
    for q in range(-radius, radius + 1):
        for r in range(max(-radius, -q - radius), min(radius, -q + radius) + 1):
            out.append((q, r))
    return out


NEIGH = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]


def slot_center(cx, cy, s, col, row):
    return (cx + (SLOT0[0] + SLOT_PITCH[0] * col) * s, cy + (SLOT0[1] + SLOT_PITCH[1] * row) * s)


def crop_icon(img, x, y, s, size=ICON):
    """Вырезает квадрат вокруг (x,y) размером size*s и приводит к size x size."""
    h = size * s / 2.0
    return img.crop((x - h, y - h, x + h, y + h)).resize((size, size), Image.LANCZOS)


def _gray(a):
    return (a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11).astype(np.float32)


def _sample(g, x, y):
    h, w = g.shape
    x = min(max(x, 0.0), w - 1.001)
    y = min(max(y, 0.0), h - 1.001)
    x0, y0 = int(x), int(y)
    fx, fy = x - x0, y - y0
    return (g[y0, x0] * (1 - fx) * (1 - fy) + g[y0, x0 + 1] * fx * (1 - fy)
            + g[y0 + 1, x0] * (1 - fx) * fy + g[y0 + 1, x0 + 1] * fx * fy)


# направления на середины рёбер плоского шестиугольника (углы 30,90,...)
EDGE_ANG = [math.radians(30 + 60 * i) for i in range(6)]


def edge_strength(g, x, y, R):
    """Насколько линия на середине рёбер темнее внутренности клетки: список из 6 значений."""
    ap = R * math.sqrt(3) / 2.0
    inner = np.mean([_sample(g, x + 0.55 * R * math.cos(t), y + 0.55 * R * math.sin(t)) for t in EDGE_ANG])
    out = []
    for t in EDGE_ANG:
        ex, ey = x + ap * math.cos(t), y + ap * math.sin(t)
        # берём самый тёмный пиксель в маленькой окрестности (линия толщиной ~1px)
        v = min(_sample(g, ex + dx, ey + dy) for dx in (-0.7, 0, 0.7) for dy in (-0.7, 0, 0.7))
        out.append(inner - v)
    return out


def icon_blobs(a, cx, cy, s):
    """Пятна иконок на пергаменте (всё, что сильно отличается от цвета бумаги). Возвращает [(x, y, площадь)]."""
    H, W = a.shape[:2]
    x0, x1 = int(max(cx - 150 * s, 0)), int(min(cx + 150 * s, W))
    y0, y1 = int(max(cy - 150 * s, 0)), int(min(cy + 150 * s, H))
    sub = a[y0:y1, x0:x1]
    d = np.sqrt(((sub - np.array([218, 166, 90])) ** 2).sum(-1))
    m = d > 105
    # оставляем только крупное: эрозия 3x3 убирает тонкие линии контуров
    e = m.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            e &= np.roll(np.roll(m, dy, 0), dx, 1)
    h, w = e.shape
    seen = np.zeros_like(e)
    out = []
    for y in range(h):
        for x in range(w):
            if e[y, x] and not seen[y, x]:
                st = [(y, x)]
                seen[y, x] = True
                pts = []
                while st:
                    cy_, cx_ = st.pop()
                    pts.append((cy_, cx_))
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ny, nx = cy_ + dy, cx_ + dx
                        if 0 <= ny < h and 0 <= nx < w and e[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            st.append((ny, nx))
                if len(pts) >= 60 * s * s:
                    ys = [p[0] for p in pts]
                    xs = [p[1] for p in pts]
                    # центр по ограничивающему прямоугольнику (иконки круглые/симметричные)
                    out.append(((min(xs) + max(xs)) / 2.0 + x0, (min(ys) + max(ys)) / 2.0 + y0, len(pts)))
    return out


def nearest_cell(cx, cy, s, x, y, radius=6):
    best = None
    for q, r in hex_cells(radius):
        hx, hy = hex_center(cx, cy, s, q, r)
        d = (hx - x) ** 2 + (hy - y) ** 2
        if best is None or d < best[0]:
            best = (d, q, r, hx, hy)
    return best


def refine_by_icons(a, cx, cy, s):
    """Подгоняет центр решётки по центрам иконок уже стоящих аспектов."""
    for _ in range(2):
        res = []
        for x, y, n in icon_blobs(a, cx, cy, s):
            d, q, r, hx, hy = nearest_cell(cx, cy, s, x, y)
            if d ** 0.5 < 9 * s:
                res.append((x - hx, y - hy))
        if not res:
            break
        cx += float(np.median([r[0] for r in res]))
        cy += float(np.median([r[1] for r in res]))
    return cx, cy, s


def _lattice_score(g, cells, cx, cy, s):
    tot = 0.0
    for q, r in cells:
        x, y = hex_center(cx, cy, s, q, r)
        tot += sum(min(v, 40) for v in edge_strength(g, x, y, HEX_DRAW * s))
    return tot


def refine_board(a, cx, cy, s):
    """Точная подгонка положения решётки (масштаб берём от пергамента) по линиям контуров клеток."""
    g = _gray(a)
    cells = hex_cells(2)
    best = (-1e9, cx, cy)
    for dx in range(-8, 9, 2):
        for dy in range(-8, 9, 2):
            v = _lattice_score(g, cells, cx + dx, cy + dy, s)
            if v > best[0]:
                best = (v, cx + dx, cy + dy)
    _, bx, by = best
    for dx in (-1.5, -1, -0.5, 0, 0.5, 1, 1.5):
        for dy in (-1.5, -1, -0.5, 0, 0.5, 1, 1.5):
            v = _lattice_score(g, cells, bx + dx, by + dy, s)
            if v > best[0]:
                best = (v, bx + dx, by + dy)
    return best[1], best[2]


def locate(a):
    """(cx, cy, s, bbox): центр гекс-сетки, масштаб, границы пергамента."""
    cx, cy, s, bbox = find_board(a)
    cx, cy = refine_board(a, cx, cy, s)
    return cx, cy, s, bbox
