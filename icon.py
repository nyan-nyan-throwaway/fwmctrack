import sys
from PIL import Image, ImageDraw
F = Image.open(sys.argv[1]).convert('RGBA'); M = Image.open(sys.argv[2]).convert('RGBA'); out = sys.argv[3]
def head(im):
    a = im.getbbox(); w = a[2]-a[0]
    cx = (a[0]+a[2])//2
    s = int(w*0.62)
    return im.crop((cx - s//2, a[1], cx + s//2, a[1] + s))
for size, name in ((512,'icon-512.png'),(192,'icon-192.png'),(180,'apple-touch-icon.png')):
    ic = Image.new('RGBA', (size, size))
    d = ImageDraw.Draw(ic)
    for y in range(size):
        t = y/size
        d.line([(0,y),(size,y)], fill=tuple(int(a*(1-t)+b*t) for a,b in zip((206,232,252),(252,214,231))))
    hs = int(size*0.62)
    f = head(F).resize((hs,hs), Image.LANCZOS); m = head(M).resize((hs,hs), Image.LANCZOS)
    y = int(size*0.24)
    ic.alpha_composite(f, (int(size*0.0), y)); ic.alpha_composite(m, (int(size*0.38), y))
    ic.convert('RGB').save(f'{out}/{name}')
