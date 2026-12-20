import sys, glob
sys.path.insert(0, '.')
from PIL import Image
from thaum import recognize as R, aspects as A
dg = R.Digits()
page1 = A.ALL[0:25]; page2 = A.ALL[25:50]; page3 = A.ALL[30:51]
files = sorted(glob.glob('screens/Снимок*.png'))
for f, truth in zip(files, [page1, page2, page3]):
    tag = f[-10:-4]
    tpl = R.Templates(exclude=(tag,))
    r = R.analyze(Image.open(f), tpl, dg)
    got = {(i['col'], i['row']): i for i in r.inventory}
    bad = []
    for k, n in enumerate(truth):
        col, row = divmod(k, 5)
        i = got.get((col, row))
        if i is None or i['name'] != n:
            bad.append((n, None if i is None else (i['name'], round(i['score'], 2))))
    print(tag, 'slots', len(r.inventory), 'wrong', bad)
    print('  min score', round(min(i['score'] for i in r.inventory), 2))
    print('  board:', [(k, v['aspect'], round(v['score'], 2), v['second'][0], round(v['second'][1], 2)) for k, v in r.cells.items() if v['icon']])
    print('  cells', sum(1 for v in r.cells.values() if v['exists']), 'missing r<=3', [k for k, v in r.cells.items() if not v['exists'] and max(abs(k[0]), abs(k[1]), abs(k[0] + k[1])) <= 3])
