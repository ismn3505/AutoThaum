"""Рисует собственную иконку программы (шестиугольник-руна в духе исследовательского стола) -> data/app.ico, data/app.png"""
import math
from PIL import Image, ImageDraw, ImageFilter

S = 512
def hexpts(cx, cy, r, rot=0):
    return [(cx + r * math.cos(math.radians(60 * i + rot)), cy + r * math.sin(math.radians(60 * i + rot))) for i in range(6)]

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
c = S / 2
d.polygon(hexpts(c, c, 244), fill=(60, 38, 20, 255))                       # тёмное дерево
d.polygon(hexpts(c, c, 244), outline=(201, 162, 74, 255), width=14)         # латунная рамка
d.polygon(hexpts(c, c, 210), fill=(232, 208, 150, 255))                     # пергамент
d.polygon(hexpts(c, c, 210), outline=(120, 85, 40, 255), width=6)
# сеть связей аспектов
pts = [hexpts(c, c, 120, 0)[i] for i in range(6)] + [(c, c)]
for i in range(6):
    d.line([pts[i], pts[(i + 1) % 6]], fill=(110, 70, 30, 255), width=9)
    d.line([pts[i], pts[6]], fill=(110, 70, 30, 255), width=9)
cols = [(142, 60, 190), (60, 170, 210), (220, 90, 40), (80, 170, 70), (230, 200, 60), (200, 50, 60), (250, 245, 230)]
for p, col in zip(pts, cols):
    r = 40 if p != (c, c) else 52
    d.ellipse((p[0] - r - 7, p[1] - r - 7, p[0] + r + 7, p[1] + r + 7), fill=(201, 162, 74, 255))
    d.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=col + (255,))
    d.ellipse((p[0] - r * .55, p[1] - r * .65, p[0] - r * .05, p[1] - r * .2), fill=(255, 255, 255, 110))
img.save("data/app.png")
img.save("data/app.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
