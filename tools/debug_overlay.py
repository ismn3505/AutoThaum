import sys, math
sys.path.insert(0, '.')
from thaum import layout as L
from PIL import Image, ImageDraw
im = Image.open(sys.argv[1]).convert('RGB')
cx, cy, s = L.find_board(L.to_np(im))
cx, cy = float(sys.argv[3]), float(sys.argv[4])
d = ImageDraw.Draw(im)
R = L.HEX_R * s
for q, r in L.hex_cells(3):
    x, y = L.hex_center(cx, cy, s, q, r)
    pts = [(x + R * math.cos(math.radians(60 * i)), y + R * math.sin(math.radians(60 * i))) for i in range(6)]
    d.polygon(pts, outline=(255, 0, 0))
for c in range(5):
    for r in range(5):
        x, y = L.slot_center(cx, cy, s, c, r)
        d.rectangle((x - 15, y - 15, x + 15, y + 15), outline=(0, 255, 0))
im.crop((180, 30, 670, 335)).resize((980, 610), Image.NEAREST).save(sys.argv[2])
