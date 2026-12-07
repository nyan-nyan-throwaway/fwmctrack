"""Turn rendered PNG frame folders into app sprites, shareable GIFs and icons.

usage: python3 -I make_assets.py <frames_root> <app_dir> <gif_dir>
frames_root contains <char>_<anim>/f000.png ... (char = fuwa|moco)
"""
import sys, os
from PIL import Image

root, app, gifdir = sys.argv[1:4]
ANIMS = ['idle', 'sit', 'wag', 'bounce', 'excited', 'sleepy', 'wave']
CHARS = ['fuwa', 'moco']
MATTE = (255, 248, 251)
FPS = 24
sprites = os.path.join(app, 'assets', 'sprites')
icons = os.path.join(app, 'icons')
for d in (sprites, icons, gifdir):
    os.makedirs(d, exist_ok=True)

def frames(c, a):
    d = os.path.join(root, f'{c}_{a}')
    return [Image.open(os.path.join(d, f)).convert('RGBA') for f in sorted(os.listdir(d)) if f.endswith('.png')]

def crop_box(all_frames):
    box = None
    for f in all_frames:
        b = f.getbbox()
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    return box

def to_gif(fr, path, size=None, bg=None):
    out = []
    for f in fr:
        if size:
            f = f.resize(size, Image.LANCZOS)
        if bg:
            canvas = Image.new('RGBA', f.size, bg + (255,))
            canvas.alpha_composite(f)
            out.append(canvas.convert('RGB').quantize(colors=255, method=Image.MEDIANCUT, dither=Image.FLOYDSTEINBERG))
        else:
            # matte semi-transparent edges onto cream, keep hard transparency elsewhere
            canvas = Image.new('RGBA', f.size, MATTE + (255,))
            canvas.alpha_composite(f)
            p = canvas.convert('RGB').quantize(colors=255, method=Image.MEDIANCUT)
            mask = f.getchannel('A').point(lambda v: 255 if v < 60 else 0)
            p.paste(255, mask=mask)
            p.info['transparency'] = 255
            out.append(p)
    kw = dict(save_all=True, append_images=out[1:], duration=int(1000 / FPS), loop=0, optimize=False)
    if not bg:
        kw.update(transparency=255, disposal=2)
    out[0].save(path, **kw)

# consistent framing: one box for every animation of both girls, so they line up
everything = {(c, a): frames(c, a) for c in CHARS for a in ANIMS}
box = crop_box([f for fr in everything.values() for f in fr])   # framing from the girls only
# cute particles for the excited jump, layered after framing is decided
import json as _json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from particles import add_particles
for c, pal, seed in (('fuwa', ('blue', 'pink', 'mint', 'yellow', 'blue'), 3), ('moco', ('pink', 'blue', 'yellow', 'lilac', 'pink'), 11)):
    mp = os.path.join(root, f'{c}_excited', 'meta.json')
    if os.path.exists(mp):
        everything[(c, 'excited')] = add_particles(everything[(c, 'excited')], _json.load(open(mp)), seed=seed, palette=pal)
w, h = box[2] - box[0], box[3] - box[1]
side = max(w, h) + 8
cx, cy = (box[0] + box[2]) // 2, box[3] + 4  # anchor at feet
sq = (cx - side // 2, cy - side, cx - side // 2 + side, cy)
print('crop', box, '->', sq)

def framed(fr):
    return [f.crop(sq) for f in fr]

def one(key):
    c, a = key
    fr = framed(everything[key])
    # app sprite: transparent animated webp, 240px (sharp at 160 css px)
    small = [f.resize((240, 240), Image.LANCZOS) for f in fr]
    small[0].save(os.path.join(sprites, f'{c}_{a}.webp'), save_all=True, append_images=small[1:],
                  duration=int(1000 / FPS), loop=0, quality=72, method=4, lossless=False, alpha_quality=80)
    to_gif(fr, os.path.join(gifdir, f'{"fuwawa" if c == "fuwa" else "mococo"}_{a}.gif'), size=(240, 240))
    return key

def duo_one(a):
    F, M = framed(everything[('fuwa', a)]), framed(everything[('moco', a)])
    n = len(F)
    duo = []
    for i in range(n):
        s = F[i].width
        canvas = Image.new('RGBA', (int(s * 1.75), s), (0, 0, 0, 0))
        canvas.alpha_composite(F[i], (0, 0))
        j = (i + (n // 4 if a in ('idle', 'sit', 'wag', 'sleepy') else 0)) % n
        canvas.alpha_composite(M[j], (int(s * 0.75), 0))
        duo.append(canvas)
    sz = (420, 240)
    to_gif(duo, os.path.join(gifdir, f'fuwamoco_{a}.gif'), size=sz, bg=(253, 232, 241))
    to_gif(duo, os.path.join(gifdir, f'fuwamoco_{a}_transparent.gif'), size=sz)
    return a

if __name__ == '__main__':
    from multiprocessing import Pool
    with Pool(8) as p:
        print(p.map(one, list(everything.keys())))
        print(p.map(duo_one, ANIMS))

if __name__ == '__main__':
  pass
# icons: both heads on a pastel gradient circle-ish square
F0 = framed(everything[('fuwa', 'idle')])[0]
M0 = framed(everything[('moco', 'idle')])[0]
for size in (192, 512, 180):
    ic = Image.new('RGBA', (size, size))
    for y in range(size):
        t = y / size
        col = tuple(int(a * (1 - t) + b * t) for a, b in zip((223, 240, 253), (253, 227, 239)))
        for x in range(size):
            ic.putpixel((x, y), col + (255,))
    # upper body crop: top ~55% of sprite
    s = F0.width
    head_box = (int(s * 0.12), int(s * 0.0), int(s * 0.88), int(s * 0.62))
    fh = F0.crop(head_box); mh = M0.crop(head_box)
    tw = int(size * 0.62)
    th = int(tw * fh.height / fh.width)
    fh = fh.resize((tw, th), Image.LANCZOS); mh = mh.resize((tw, th), Image.LANCZOS)
    ic.alpha_composite(fh, (int(size * -0.05), size - th + int(size * 0.06)) if False else (int(-size * 0.04), size - th))
    ic.alpha_composite(mh, (int(size * 0.42), size - th))
    name = 'apple-touch-icon.png' if size == 180 else f'icon-{size}.png'
    ic.convert('RGB').save(os.path.join(icons, name))
print('ok')
