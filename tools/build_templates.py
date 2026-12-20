"""Строит data/icons/*.png и data/digits.json из эталонных скриншотов с известными подписями."""
import sys, os, json, glob
sys.path.insert(0, '.')
import numpy as np
from PIL import Image
from thaum import layout as L, aspects as A, recognize as R

A_ALL = A.ALL
page1 = dict(zip(A_ALL[0:25], [104,105,45,60,9, 3,28,4,2,21, 1,6,34,3,128, 48,66,9,24,1, 130,49,82,5,140]))
page2 = dict(zip(A_ALL[25:50], [4,3,5,36,15, 103,21,7,10,114, 0,52,64,48,10, 10,3,118,1,4, 4,41,12,5,110]))
page3 = dict(zip(A_ALL[30:51], [103,21,7,10,114, 0,52,64,48,10, 10,3,118,1,4, 4,41,12,5,110, 12]))
files = sorted(glob.glob('screens/Снимок*.png'))
pages = [page1, page2, page3]
os.makedirs('data/icons', exist_ok=True)
digits = {}
dim = []
for f, page in zip(files, pages):
    im = Image.open(f).convert('RGB')
    a = L.to_np(im)
    cx, cy, s, _ = L.locate(a)
    print(f, cx, cy, s)
    for i, (name, cnt) in enumerate(page.items()):
        col, row = divmod(i, 5)
        x, y = L.slot_center(cx, cy, s, col, row)
        cell = L.crop_icon(im, x, y, s)
        cell.save(f'data/icons/{name}__{os.path.basename(f)[-10:-4]}.png')
        if cnt == 0:
            dim.append(f'{name}__{os.path.basename(f)[-10:-4]}.png')
        gl = R.glyphs_of_slot(im, x, y, s)
        txt = str(cnt) if cnt else ''
        if len(gl) != len(txt):
            print('  !! digits mismatch', name, cnt, len(gl))
            continue
        for ch, blk in zip(txt, gl):
            fe, ra = R.glyph_feat(blk)
            digits.setdefault(ch, []).append([fe.tolist(), ra])
# эталоны иконок на пергаменте (поле первого скриншота)
im0 = Image.open(files[0]).convert('RGB')
a0 = L.to_np(im0)
cx, cy, s, _ = L.locate(a0)
board_truth = {(-3, 0): 'Praecantatio', (-1, -2): 'Perditio', (2, -3): 'Ordo', (3, -2): 'Terra',
               (2, 1): 'Ignis', (0, 3): 'Aqua', (-3, 3): 'Aer'}
for (q, r), name in board_truth.items():
    x, y = L.hex_center(cx, cy, s, q, r)
    L.crop_icon(im0, x, y, s).save(f'data/icons/{name}__board.png')
json.dump(dim, open('data/dim.json', 'w'))
json.dump(digits, open('data/digits.json', 'w'))
print({k: len(v) for k, v in sorted(digits.items())})
