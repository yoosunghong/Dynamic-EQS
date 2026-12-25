"""Split the purple source textures into a neutral base colour and a team mask.

usage: python team_textures.py <Downloads dir> <out dir> [size]
Mask: R = team paint, G = glow lines, B = roughness.
Vanguard's plates and Healer's cloak hem come from <out dir>/<role>_painted.npy (paint_regions.py),
which needs the rigged model. The first run, before rigging, goes without them.
"""
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageFilter

# Role -> saturation range that counts as team paint, and how strongly the pale plates
# take the team colour. Lancer sets the target share. Nearly all of Healer is purple cloth,
# so only its deep purple (lining, trims) counts, plus a band painted on the cloak hem. Vanguard has almost no deep purple,
# so the plates listed in paint_regions.py are painted instead. The last number darkens the
# purple areas left unpainted, which would otherwise look white in sunlight.
ROLES = {'Lancer': ((0.16, 0.34), 0.30, 1.0), 'Vanguard': ((0.16, 0.34), 0.50, 0.86), 'Healer': ((0.38, 0.50), 0.50, 0.80)}


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def regions(out, role, size):
    """Paint weight of the marked parts, grown by a few texels to cover island edges."""
    path = out / f'{role}_painted.npy'
    if not path.exists():
        print(f'WARNING {path} missing: {role} plates stay unpainted')
        return 0
    image = np.zeros((size, size), np.float32)
    for tri in np.load(path):
        p = np.stack([tri[:, 0] % 1, 1 - tri[:, 1] % 1], 1) * size - .5
        lo, hi = np.floor(p.min(0)).astype(int).clip(0, size - 1), np.ceil(p.max(0)).astype(int).clip(0, size - 1)
        x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        (ax, ay), (bx, by), (cx, cy) = p
        det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(det) < 1e-6:
            continue
        i = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det
        j = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det
        k = 1 - i - j
        value = np.where(np.minimum(np.minimum(i, j), k) >= -1e-3, i * tri[0, 2] + j * tri[1, 2] + k * tri[2, 2], 0)
        view = image[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
        np.maximum(view, value, out=view)
    u8 = Image.fromarray((image.clip(0, 1) * 255 + .5).astype(np.uint8))
    return np.asarray(u8.filter(ImageFilter.MaxFilter(5)), np.float32) / 255


def split(src, out, role, size):
    paint, plates, dim = ROLES[role]
    path, = (src / f'DE_{role}').glob('*.fbm/*')
    rgb = np.asarray(Image.open(path).convert('RGB').resize((size, size), Image.LANCZOS), np.float32) / 255
    hi, lo = rgb.max(2), rgb.min(2)
    sat = (hi - lo) / np.maximum(hi, 1e-3)
    chroma = hi - lo
    # Purple only: red and blue both above green.
    purple = step(0.0, 0.03, np.minimum(rgb[..., 0], rgb[..., 2]) - rgb[..., 1])
    # Lavender plates are about 0.10-0.14 saturated, painted cloth 0.25 and up.
    team = purple * step(*paint, sat) * step(0.04, 0.12, chroma)
    plate = purple * step(0.05, 0.10, sat) * step(0.38, 0.60, hi)
    if role != 'Lancer':
        plate = plate * regions(out, role, size)
    team = np.maximum(team, plates * plate)
    # Healer's sunlit cloth is as bright as the other roles' glow lines.
    glow = purple * step(*((0.88, 0.97) if role == 'Healer' else (0.66, 0.86)), hi) * step(0.20, 0.42, sat)
    luma = rgb @ np.array([0.30, 0.59, 0.11], np.float32)
    # Painted areas keep only shading; the material multiplies the team colour back in.
    shade = np.clip(0.55 * luma + 0.45 * hi, 0, 1)
    k = np.maximum(team, purple * step(0.05, 0.12, sat))[..., None]
    shade *= dim + (1 - dim) * np.clip(team * 2, 0, 1)
    base = rgb * (1 - k) + shade[..., None] * k
    rough = np.clip(0.62 - 0.22 * step(0.25, 0.7, luma) + 0.18 * team - 0.2 * glow, 0, 1)
    u8 = lambda a: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)
    Image.fromarray(u8(base)).save(out / f'T_{role}_BaseColor.png')
    Image.fromarray(u8(np.dstack([team, glow, rough]))).save(out / f'T_{role}_Mask.png')
    print(role, 'team %.3f glow %.4f' % ((team > .5).mean(), (glow > .5).mean()))


if __name__ == '__main__':
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for r in ROLES:
        split(src, out, r, int(sys.argv[3]) if len(sys.argv) > 3 else 2048)
