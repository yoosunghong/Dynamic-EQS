"""Generate seamless material data for Foundry (no source artwork required)."""
import struct
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates

DEST = Path(__file__).resolve().parents[2] / "Saved/CrosscourtArt"
N = 1024
rng = np.random.default_rng(1789)
y, x = np.mgrid[:N, :N].astype('f') / N


def noise(nx, ny=None):
    ny = ny or nx
    grid = rng.standard_normal((ny, nx), dtype=np.float32)
    return map_coordinates(grid, (y*ny, x*nx), order=1, mode='grid-wrap')


def tga(name, r, g, b):
    header = struct.pack('<BBB5x4xHHBB', 0, 0, 2, N, N, 24, 32)
    data = np.stack((b, g, r), axis=2)
    (DEST / (name + '.tga')).write_bytes(header + np.clip(data*255, 0, 255).astype('u1').tobytes())


def generate():
    DEST.mkdir(exist_ok=True, parents=True)
    coarse = noise(5) + .54*noise(18) + .34*noise(57)
    grit = noise(260) + .6*noise(720)
    grain = rng.standard_normal((N, N), dtype=np.float32)
    stains = np.clip((noise(16, 5) + .35*noise(166, 12) + .23*grit - .75)*.7, 0, 1)
    pits = np.clip(-grit - .36*grain - 1.25, 0, 1)
    wear = np.clip(.5 + .48*coarse + .25*grit + .13*grain, 0, 1)
    # Red modulates albedo, green modulates roughness, blue encodes chips.
    tga('T_Patina', .78 + .09*coarse - .20*stains - .16*pits + .06*grain,
        .5 + .16*coarse + .12*grit + .14*stains, np.maximum(pits, .32*wear))
    for name, height in [('Stone', .21*coarse + .095*grit - .32*pits + .05*grain),
                         ('Alloy', .032*noise(14) + .028*noise(9, 700) - .085*pits + .018*grain)]:
        du = np.roll(height, 1, axis=1) - np.roll(height, -1, axis=1)
        dv = np.roll(height, 1, axis=0) - np.roll(height, -1, axis=0)
        k = .5 / np.sqrt(1 + du**2 + dv**2)
        tga('T_' + name + '_N', .5+k*du, .5+k*dv, .5+k)


if __name__ == '__main__':
    generate()
