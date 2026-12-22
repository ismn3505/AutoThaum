"""Режет таблицу чистых иконок (16 в ряду) на PNG с прозрачным фоном: data/sprites/<Аспект>.png"""
import sys, os, glob
sys.path.insert(0, '.')
import numpy as np
from PIL import Image, ImageDraw
from thaum import aspects as A

src = [f for f in glob.glob('screens/*.png') if os.path.basename(f).startswith('i-was-really')][0]
im = Image.open(src).convert('RGBA')
names = ['?'] + [n for n in A.ALL if n not in ('Infernus', 'Invidia', 'Ira', 'Tempus', 'Gula', 'Luxuria', 'Desidia', 'Superbia', 'Electrum', 'Magneto', 'Nebrisum', 'Radio', 'Strontio')]
assert len(names) == 49, len(names)
PITCH, X0 = 67.0, 40.0
ROWY = [38, 106, 174, 240]
os.makedirs('data/sprites', exist_ok=True)
sheet = Image.new('RGBA', (16 * 70, 4 * 80), (236, 206, 140, 255))
d = ImageDraw.Draw(sheet)
for k, nm in enumerate(names):
    row, col = divmod(k, 16)
    cx, cy = X0 + PITCH * col, ROWY[row]
    c = im.crop((int(cx - 31), int(cy - 32), int(cx + 32), int(cy + 33)))
    arr = np.asarray(c).copy()
    al = arr[..., 3].astype(np.float32)
    lum = arr[..., :3].astype(np.float32).mean(-1)
    shadow = (al < 200) & (lum < 120)           # тёмная мягкая тень вокруг иконки
    al = np.where(shadow | (al < 25), 0, al)    # светлые полупрозрачные заливки остаются
    arr[..., 3] = al.astype('uint8')
    c = Image.fromarray(arr)
    bb = c.getbbox()
    if bb:
        c = c.crop(bb)
    c.thumbnail((60, 60), Image.LANCZOS)
    canvas = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
    canvas.paste(c, ((64 - c.width) // 2, (64 - c.height) // 2), c)
    if nm != '?':
        canvas.save(f'data/sprites/{nm}.png')
    sheet.paste(canvas, (col * 70, row * 80 + 14), canvas)
    d.text((col * 70, row * 80), nm[:9], fill='black')
sheet.save('_dl/sprites_check.png')
print('saved', len(os.listdir('data/sprites')))
