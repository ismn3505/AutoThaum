"""Выгружает данные программы для Android: эталоны распознавания, иконки, рецепты, гайд."""
import base64, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np
from thaum import aspects as A, guide as G, recognize as R, render as RN, theme as TH

W = os.path.join(ROOT, "android", "www")
tpl = R.Templates()
cl = R.BoardClassifier(tpl)
n = len(cl.names)
rgba = np.concatenate([cl.rgb, cl.al * 255], axis=-1).round().clip(0, 255).astype(np.uint8)
masks, mid = [], []
for m in cl.m:
    for i, q in enumerate(masks):
        if np.array_equal(q, m):
            mid.append(i)
            break
    else:
        mid.append(len(masks))
        masks.append(m)
b64 = lambda a: base64.b64encode(a.tobytes()).decode()
data = dict(names=cl.names, maskId=mid, size=R.BW, tpl=b64(rgba), masks=b64(np.stack(masks).astype(np.uint8)),
            primals=A.PRIMALS, recipes={k: list(v) for k, v in A.RECIPES.items() if v}, all=A.ALL, locked=sorted(A.LOCKED),
            addonGroups=A.ADDON_GROUPS, newAddon=sorted(A.NEW_ADDON), defaultLocked=sorted(A.DEFAULT_LOCKED))
# список аспектов на столе: эталоны ячеек (30x30 RGB), их яркость и признак «тусклый», образцы цифр
_sl = [k for k, ok in enumerate(tpl.is_slot) if ok]
data.update(slotNames=[tpl.names[k] for k in _sl], slotTpl=b64(np.stack([tpl.imgs[k] for k in _sl]).round().astype(np.uint8)),
            slotBright=[float(tpl.bright[k]) for k in _sl], slotDim=[bool(tpl.dim[k]) for k in _sl],
            digits=R.Digits().t)
open(os.path.join(W, "data.js"), "w", encoding="utf-8").write("var DATA=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\nif(typeof module!=='undefined')module.exports=DATA;\n")
guide = dict(meaning=G.MEANING, addon=G.ADDON, addonFrom=G.ADDON_FROM, prepare=G.PREPARE, scan=G.SCAN, order=G.combine_order(),
             recipes={a: list(G.recipe(a)) for a in G.combine_order()})
open(os.path.join(W, "guide.js"), "w", encoding="utf-8").write("var GUIDE=" + json.dumps(guide, ensure_ascii=False, separators=(",", ":")) + ";\n")
sp = RN.Sprites(tpl)
for d, dark in (("light", False), ("dark", True)):
    os.makedirs(os.path.join(W, "icons", d), exist_ok=True)
    sp.dark = dark
    for a in A.ALL:
        sp.get(a, 96).save(os.path.join(W, "icons", d, a + ".png"), optimize=True)
for name, t in TH.THEMES.items():
    TH.wood_tile(t["wood"], t["wood_dark"], seed=7 if name == "Тёмная" else 11).quantize(64).save(os.path.join(W, "wood_%s.png" % ("dark" if name == "Тёмная" else "light")))
print(n, "эталонов,", len(masks), "масок")
