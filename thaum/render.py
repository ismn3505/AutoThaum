"""Рисует маленькие картинки-шаблоны решений: гекс-сетка, иконки, все соединения."""
import math, os
from PIL import Image, ImageDraw, ImageFont
from . import layout as L
from . import aspects as A
from . import recognize as R

_FONT = {}


def font(size):
    if size not in _FONT:
        for name in ("arialbd.ttf", "arial.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
            try:
                _FONT[size] = ImageFont.truetype(name, size)
                break
            except Exception:
                continue
        else:
            _FONT[size] = ImageFont.load_default()
    return _FONT[size]


def _remove_digits(arr):
    """Закрашивает число в правом нижнем углу иконки (белые пиксели + 1px тени), заполняя соседями."""
    import numpy as np
    a = arr.astype("float32").copy()
    n = a.shape[0]
    white = np.zeros((n, n), bool)
    sub = a[16:, 12:]
    white[15:, 11:] = a[15:, 11:].min(-1) > 165
    m = white.copy()
    for dy in (-1, 0, 1, 2):
        for dx in (-1, 0, 1, 2):
            m |= np.roll(np.roll(white, dy, 0), dx, 1)
    m[:15, :] = False
    m[:, :11] = False
    known = ~m
    for _ in range(6):
        if known.all():
            break
        new = a.copy()
        newk = known.copy()
        for y in range(n):
            for x in range(n):
                if known[y, x]:
                    continue
                ys, xs = slice(max(y - 1, 0), y + 2), slice(max(x - 1, 0), x + 2)
                k = known[ys, xs]
                if k.any():
                    new[y, x] = a[ys, xs][k].mean(0)
                    newk[y, x] = True
        a, known = new, newk
    return a.clip(0, 255).astype("uint8")


class Sprites:
    """Иконки аспектов с прозрачным фоном: чистые из data/sprites, для остальных - вырезанные из игры."""

    def __init__(self, tpl):
        import numpy as np
        self.cache = {}
        self.clean = {}
        d = os.path.join(R.data_dir(), "sprites")
        if os.path.isdir(d):
            for f in os.listdir(d):
                if f.lower().endswith(".png"):
                    self.clean[f.rsplit(".", 1)[0]] = Image.open(os.path.join(d, f)).convert("RGBA")
        self.src = {}
        for n, im, kd in zip(tpl.names, tpl.imgs, tpl.kind):
            if n in self.clean or kd != "slot" or n in self.src:
                continue
            arr = _remove_digits(im)
            bg = np.median(arr[R.RING], axis=0)
            diff = np.abs(arr.astype("float32") - bg).sum(-1)
            alpha = np.clip((diff - 25) * 6, 0, 255) * R.DISC           # фон дерева -> прозрачный
            rgba = Image.fromarray(np.dstack([arr, alpha.astype("uint8")]), "RGBA")
            self.src[n] = rgba

    dark = False          # тёмная тема: тёмная подложка, иконки подсвечиваются светлым

    def get(self, name, size):
        key = (name, size, self.dark)
        if key not in self.cache:
            im = self.clean.get(name) or self.src.get(name)
            if im is None:
                im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
                dd = ImageDraw.Draw(im)
                dd.ellipse((4, 4, 60, 60), fill=(120, 120, 120, 255))
                dd.text((32, 32), name[:3], fill="white", anchor="mm", font=font(16))
            out = self._dense(im).resize((size, size), Image.LANCZOS)
            lum, sat = self._tone(im)
            if self.dark:
                if sat < 0.16:                               # серые: только яркость, контур залил бы просветы рисунка
                    out = self._lift(out)
                elif lum < 56:                               # очень тёмные цветные
                    out = self._halo(self._shrink(out), size, light=True)
            elif lum > 145:                                  # светлые на пергаменте: тонкий тёмный контур
                out = self._halo(self._shrink(out), size, light=False)
            elif sat < 0.16:                                 # серые на пергаменте: чуть темнее
                out = Image.merge("RGBA", [c.point(lambda v: int(v * 0.72)) for c in out.split()[:3]] +
                                  [out.getchannel("A").point(lambda v: int(255 * (v / 255) ** 0.55) if v > 12 else 0)])
            self.cache[key] = out
        return self.cache[key]

    @staticmethod
    def _shrink(img):
        n = max(int(img.width * 0.88), 4)                    # место под контур
        return img.resize((n, n), Image.LANCZOS)

    @staticmethod
    def _tone(im):
        """(средняя яркость, средняя насыщенность) видимой части иконки."""
        import numpy as np
        a = np.asarray(im.convert("RGBA")).astype("float32")
        rgb = a[..., :3][a[..., 3] > 20]
        if len(rgb) < 20:
            return 128.0, 1.0
        lum = (rgb * (0.299, 0.587, 0.114)).sum(1).mean()
        return float(lum), float(((rgb.max(1) - rgb.min(1)) / (rgb.max(1) + 1)).mean())

    @staticmethod
    def _dense(im):
        """Целиком полупрозрачную иконку (Spiritus, Vacuos) делает плотной; перепады прозрачности сохраняются."""
        import numpy as np
        al = np.asarray(im.getchannel("A")).astype("float32")
        vis = al[al > 20]
        top = np.percentile(vis, 90) if len(vis) else 255
        if top >= 230:
            return im
        out = im.copy()
        out.putalpha(Image.fromarray(np.clip(al * 255 / top, 0, 255).astype("uint8")))
        return out

    @staticmethod
    def _lift(img):
        """Осветляет серую иконку умножением: светлые и тёмные детали рисунка остаются различимы."""
        import numpy as np
        a = np.asarray(img).astype("float32")
        vis = a[..., :3][a[..., 3] > 60]
        top = np.percentile(vis.max(1), 85) if len(vis) else 255
        k = max(1.0, 205.0 / max(top, 1))
        out = a.copy()
        out[..., :3] = np.clip(a[..., :3] * k, 0, 255)
        return Image.fromarray(out.astype("uint8"), "RGBA")

    @staticmethod
    def _halo(img, size, light=True):
        """Светлое свечение вокруг силуэта: плотный ободок + широкое мягкое сияние (цвета иконки не меняются)."""
        from PIL import ImageFilter
        w = img.size[0]
        big = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        o = (size - w) // 2
        big.paste(img, (o, o))
        al = big.getchannel("A")
        ring = al.filter(ImageFilter.MaxFilter(2 * max(1, size // 36) + 1))
        glow = al.filter(ImageFilter.MaxFilter(2 * max(1, size // 22) + 1)).filter(ImageFilter.GaussianBlur(max(1.2, size / 20)))
        glow_l = Image.new("RGBA", big.size, (255, 236, 170, 0) if light else (70, 44, 18, 0))
        glow_l.putalpha(glow.point(lambda v: int(v * 0.8)))
        ring_l = Image.new("RGBA", big.size, (255, 252, 236, 0) if light else (58, 36, 14, 0))
        ring_l.putalpha(ring.point(lambda v: int(v * (0.9 if light else 1.0))))
        return Image.alpha_composite(Image.alpha_composite(glow_l, ring_l), big)


def render(sol, cells, sprites, sc=1.5, title=None, subtitle=None, ghost=(), dark=False, backing=False):
    sprites.dark = dark
    g = sc * 1.32 if sol.edges else sc       # в шаблонах клетки раздвинуты, чтобы линии были видны между иконкой и подписью
    R_ = L.HEX_R * g
    pos = {}
    for c in list(cells) + list(ghost):
        pos[c] = L.hex_center(0, 0, g, *c)
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    pad = R_ * 1.3
    padx = max(pad, 52 * sc / 1.8)            # место под длинные подписи у краёв
    pady = pad + 16 * sc / 1.8
    x0, y0 = min(xs) - padx, min(ys) - pad
    W = int(max(xs) - x0 + padx)
    H = int(max(ys) - y0 + pady)
    top = int((26 if not subtitle else 42) * sc / 1.5) if title else 0
    # легенда: расход аспектов (полные названия, перенос по ширине)
    items = sorted(sol.uses.items(), key=lambda kv: kv[0])
    icon = int(24 * sc / 1.5)
    lf = font(int(14 * sc / 1.5))
    gap = 14
    leg_rows, cur_w = [], 0
    for name, n in items:
        wi = icon + 6 + int(lf.getlength(f"{name} ×{n}")) + gap
        if not leg_rows or cur_w + wi > W - 12:
            leg_rows.append([])
            cur_w = 0
        leg_rows[-1].append((name, n, wi))
        cur_w += wi
    rows = len(leg_rows)
    crafts_h = int(18 * sc / 1.5) * len(sol.crafts)
    leg_h = rows * (icon + 8) + crafts_h + (10 if (rows or crafts_h) else 0)
    img = Image.new("RGB", (W, H + top + leg_h), (236, 206, 140))
    d = ImageDraw.Draw(img, "RGBA")
    ox, oy = -x0, -y0 + top
    # фон-пергамент
    d.rectangle((0, 0, W, H + top + leg_h), fill=(236, 206, 140))
    d.rectangle((0, 0, W - 1, H + top + leg_h - 1), outline=(120, 85, 40), width=2)
    if title:
        d.text((8, 4), title, fill=(60, 35, 10), font=font(int(15 * sc / 1.5)))
        if subtitle:
            d.text((8, int(23 * sc / 1.5)), subtitle, fill=(170, 70, 10), font=font(int(11 * sc / 1.5)))
    # клетки
    RD = L.HEX_DRAW * g
    for c, (x, y) in pos.items():
        x += ox
        y += oy
        pts = [(x + RD * math.cos(math.radians(60 * i)), y + RD * math.sin(math.radians(60 * i))) for i in range(6)]
        if c in ghost:
            d.polygon(pts, fill=(226, 196, 130), outline=(190, 160, 110))
        else:
            d.polygon(pts, fill=(246, 222, 165), outline=(165, 125, 70))
    layout = dict(sol.fixed)
    layout.update({c: a for c, (a, _) in sol.placed.items()})
    # соединения: серые полупрозрачные, не заходят в середину иконок (иконки прозрачные, линия бы просвечивала)
    k = 3                                                    # сглаживание маски
    gray, orange = (Image.new("L", (img.width * k, img.height * k), 0) for _ in range(2))
    cut = 10.0 * sc
    for a, b in sol.edges:
        (xa, ya), (xb, yb) = pos[a], pos[b]
        ln = math.hypot(xb - xa, yb - ya) or 1
        ux, uy = (xb - xa) / ln * cut, (yb - ya) / ln * cut
        md = ImageDraw.Draw(orange if layout[a] == layout[b] else gray)
        md.line([(v * k) for v in (xa + ox + ux, ya + oy + uy, xb + ox - ux, yb + oy - uy)], fill=165, width=int(4.5 * sc * k))
    for mask, col in ((gray, (95, 95, 100)), (orange, (214, 96, 22))):
        if mask.getbbox():
            img.paste(col, (0, 0, img.width, img.height), mask.resize(img.size, Image.LANCZOS))
    # иконки
    sz = int(28 * sc)
    for c, name in layout.items():
        x, y = pos[c]
        x += ox
        y += oy
        spr = sprites.get(name, sz)
        if c in sol.fixed:
            ring, w = (255, 205, 40, 255), 4
        elif sol.placed[c][1] == "craft":
            ring, w = (150, 60, 200, 255), 4
        else:
            ring, w = (60, 40, 20, 255), 2
        r = sz / 2 + 1
        if backing:
            d.ellipse((x - r - w / 2, y - r - w / 2, x + r + w / 2, y + r + w / 2), fill=ring)
            d.ellipse((x - r + 1, y - r + 1, x + r - 1, y + r - 1), fill=((52, 38, 26, 255) if dark else (250, 240, 205, 255)))
        elif c in sol.fixed or sol.placed[c][1] == "craft":   # без подложки: только тонкое кольцо у исходных и создаваемых аспектов
            d.ellipse((x - r - 1, y - r - 1, x + r + 1, y + r + 1), outline=ring, width=max(3, int(sc * 1.6)))
        img.paste(spr, (int(x - sz / 2), int(y - sz / 2)), spr)
    # подписи - после всех иконок, чтобы соседние их не перекрывали
    f = font(int(13 * sc / 1.5))
    for c, name in layout.items():
        x, y = pos[c]
        d.text((x + ox, y + oy + sz / 2 - (5 * sc if sol.edges else 1)), name, fill=(30, 15, 0, 255), font=f, anchor="mt",
               stroke_width=3, stroke_fill=(252, 240, 200, 255))
    # легенда
    ly = H + top + 8
    isz = icon
    for r_, row_items in enumerate(leg_rows):
        x = 8
        y = ly + r_ * (isz + 8)
        for name, n, wi in row_items:
            spr = sprites.get(name, isz)
            img.paste(spr, (x, y), spr)
            d.text((x + isz + 6, y + isz / 2), f"{name} ×{n}", fill=(30, 15, 0), font=lf, anchor="lm")
            x += wi
    y = ly + rows * (isz + 8)
    for a, c1, c2 in sol.crafts:
        d.text((8, y), f"создать {a} = {c1} + {c2}", fill=(110, 30, 150), font=lf)
        y += int(18 * sc / 1.5)
    img.cellpos = {c: (x + ox, y + oy) for c, (x, y) in pos.items()}
    return img
