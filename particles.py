"""Cute 2D particles (music notes, flowers, hearts, sparkles) layered onto rendered frames.

Particles spawn at the fists / head (screen positions from meta.json written by the
renderer), pop in with an overshoot, drift up and outward with a little wobble, spin,
and fade. Birth times are spread over the loop and ages wrap, so the result loops
seamlessly.
"""
import json, math, os, random
from PIL import Image, ImageDraw, ImageFilter

SS = 4             # supersampling for smooth edges
BASE = 22          # particle size in px (at 256 render)
COLORS = {
    'blue': (95, 178, 238), 'pink': (245, 140, 186), 'mint': (110, 214, 180),
    'yellow': (255, 212, 92), 'lilac': (176, 150, 240),
}

def _canvas():
    s = BASE * SS * 2
    return Image.new('L', (s, s), 0), s

def _note(double=False):
    m, s = _canvas(); d = ImageDraw.Draw(m); c = s // 2; u = s / 8
    def head(x, y):
        box = [x - 1.15 * u, y - 0.8 * u, x + 1.15 * u, y + 0.8 * u]
        h = Image.new('L', m.size, 0); ImageDraw.Draw(h).ellipse(box, fill=255)
        h = h.rotate(25, center=(x, y), resample=Image.BICUBIC); m.paste(255, mask=h)
    if double:
        xs = [c - 1.6 * u, c + 1.6 * u]; yb = c + 1.6 * u
        for x in xs: head(x, yb)
        for x in xs: d.rectangle([x + 0.75 * u, yb - 3.6 * u, x + 1.15 * u, yb], fill=255)
        d.polygon([(xs[0] + 0.75 * u, yb - 3.6 * u), (xs[1] + 1.15 * u, yb - 4.1 * u),
                   (xs[1] + 1.15 * u, yb - 3.1 * u), (xs[0] + 0.75 * u, yb - 2.6 * u)], fill=255)
    else:
        x, y = c - 0.6 * u, c + 1.8 * u
        head(x, y)
        d.rectangle([x + 0.75 * u, y - 4.2 * u, x + 1.2 * u, y], fill=255)
        d.polygon([(x + 0.75 * u, y - 4.2 * u), (x + 2.8 * u, y - 2.6 * u), (x + 2.6 * u, y - 1.6 * u), (x + 1.2 * u, y - 2.8 * u)], fill=255)
    return m

def _flower():
    m, s = _canvas(); d = ImageDraw.Draw(m); c = s / 2; r = s * 0.13
    for i in range(5):
        a = i * 2 * math.pi / 5 - math.pi / 2
        x, y = c + math.cos(a) * r * 1.25, c + math.sin(a) * r * 1.25
        d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    return m

def _heart():
    m, s = _canvas(); d = ImageDraw.Draw(m); c = s / 2; r = s * 0.15
    d.ellipse([c - 2 * r, c - 1.6 * r, c, c + 0.4 * r], fill=255)
    d.ellipse([c, c - 1.6 * r, c + 2 * r, c + 0.4 * r], fill=255)
    d.polygon([(c - 1.93 * r, c - 0.2 * r), (c + 1.93 * r, c - 0.2 * r), (c, c + 2.2 * r)], fill=255)
    return m

def _sparkle():
    m, s = _canvas(); d = ImageDraw.Draw(m); c = s / 2; R = s * 0.32; r = s * 0.07
    pts = []
    for i in range(8):
        a = i * math.pi / 4 - math.pi / 2
        rr = R if i % 2 == 0 else r
        pts.append((c + math.cos(a) * rr, c + math.sin(a) * rr))
    d.polygon(pts, fill=255)
    return m

SHAPES = {'note': _note(), 'note2': _note(True), 'flower': _flower(), 'heart': _heart(), 'sparkle': _sparkle()}

def sticker(shape, color):
    """colored shape with a white outline and a soft darker rim, at SS scale."""
    m = SHAPES[shape]
    outline = m.filter(ImageFilter.MaxFilter(SS * 2 + 1 | 1))
    img = Image.new('RGBA', m.size, (255, 255, 255, 0))
    img.paste((255, 255, 255, 255), mask=outline)
    img.paste(color + (255,), mask=m)
    if shape == 'flower':   # yellow-white centre
        c = m.size[0] / 2; r = m.size[0] * 0.09
        ImageDraw.Draw(img).ellipse([c - r, c - r, c + r, c + r], fill=(255, 244, 200, 255))
    if shape in ('heart', 'note', 'note2'):  # little shine
        c = m.size[0] / 2; r = m.size[0] * 0.035
        ImageDraw.Draw(img).ellipse([c - 2.6 * r - (6 * r if shape == 'heart' else 4 * r), c - r - 2 * r, c - 0.6 * r - (6 * r if shape == 'heart' else 4 * r), c + r - 2 * r], fill=(255, 255, 255, 200))
    return img

def plan(n_frames, seed, palette):
    rnd = random.Random(seed)
    T = n_frames
    parts = []
    shapes = ['note', 'note2', 'flower', 'heart', 'sparkle', 'note', 'sparkle', 'flower']
    n = 16
    for i in range(n):
        src = ['handL', 'handR', 'head'][i % 3]
        out = -1 if (src == 'handL' or (src == 'head' and i % 2)) else 1   # screen side to fly toward
        up = rnd.uniform(0.0, 0.6)                                         # mostly sideways, a little up
        ang = math.atan2(-math.sin(up), out * math.cos(up))
        parts.append(dict(
            birth=(i + rnd.random() * 0.6) * T / n,
            life=rnd.uniform(0.55, 0.85) * T * 0.5,
            src=src, ang=ang, speed=rnd.uniform(45, 75),
            shape=shapes[i % len(shapes)], color=COLORS[palette[i % len(palette)]],
            size=rnd.uniform(0.75, 1.15), spin=rnd.uniform(-90, 90), rot0=rnd.uniform(-25, 25),
            wob=rnd.uniform(2, 5), wobf=rnd.uniform(1.5, 3.0),
        ))
    return parts

def add_particles(frames, meta, seed=7, palette=('pink', 'blue', 'mint', 'yellow', 'lilac')):
    """frames: list of RGBA images (same size); meta: {frame_index: {'handL':[x,y],...}}"""
    T = len(frames)
    parts = plan(T, seed, palette)
    cache = {}
    out = []
    for f, im in enumerate(frames):
        im = im.copy()
        front = Image.new('RGBA', im.size, (0, 0, 0, 0))
        for p in parts:
            age = (f - p['birth']) % T
            if age > p['life']:
                continue
            k = age / p['life']                       # 0..1
            sec = age / 24.0
            # emitter position at birth (wrapped frame index)
            b = int(round(p['birth'])) % T
            m = meta.get(str(b)) or meta.get(b)
            ox, oy = m[p['src']]
            if p['src'] == 'head':
                oy -= 10                               # beside the ears, never over the face
                ox += (-34 if math.cos(p['ang']) < 0 else 34)
            x = ox + math.cos(p['ang']) * p['speed'] * sec + math.sin(sec * p['wobf'] * 6.28) * p['wob']
            y = oy + math.sin(p['ang']) * p['speed'] * sec + 30 * sec * sec   # gentle float then drift down
            pop = 1.0 + 0.35 * math.sin(min(1, k / 0.18) * math.pi) if k < 0.18 else 1.0
            grow = min(1.0, k / 0.12)
            scale = p['size'] * pop * grow * (1 - 0.25 * k)
            alpha = 1.0 if k < 0.7 else max(0.0, 1 - (k - 0.7) / 0.3)
            W, H = im.size
            edge = min(x, W - x, y - 22, H - y) / 14.0      # fade out before touching the frame edge
            alpha *= max(0.0, min(1.0, edge))
            if scale <= 0.05 or alpha <= 0:
                continue
            key = (p['shape'], p['color'])
            if key not in cache:
                cache[key] = sticker(*key)
            st = cache[key]
            sz = max(2, int(BASE * 2 * scale))
            spr = st.rotate(p['rot0'] + p['spin'] * sec, resample=Image.BICUBIC).resize((sz, sz), Image.LANCZOS)
            if alpha < 1:
                a = spr.getchannel('A').point(lambda v, al=alpha: int(v * al))
                spr.putalpha(a)
            front.alpha_composite(spr, (int(x - sz / 2), int(y - sz / 2)))
        im.alpha_composite(front)
        out.append(im)
    return out

if __name__ == '__main__':
    import sys
    d = sys.argv[1]
    meta = json.load(open(os.path.join(d, 'meta.json')))
    fr = [Image.open(os.path.join(d, f'f{i:03d}.png')).convert('RGBA') for i in range(len(meta))]
    out = add_particles(fr, meta)
    for i, im in enumerate(out):
        im.save(os.path.join(sys.argv[2], f'p{i:03d}.png'))
