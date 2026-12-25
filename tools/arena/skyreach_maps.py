"""Tileable relief, coating and spray data for the Skyreach materials."""
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates, minimum_filter, gaussian_filter

import surface_maps as tiles
from surface_maps import N, x, y, noise, tga

tiles.DEST = Path(__file__).resolve().parents[2] / 'Saved/Skyreach'
tiles.DEST.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(976)


def normal(name, height):
    dx, dy = (np.roll(height, 1, axis=a)-np.roll(height, -1, axis=a) for a in (1, 0))
    scale = .5 / np.sqrt(1 + dx**2 + dy**2)
    tga(name, .5 + scale*dx, .5 + scale*dy, .5 + scale)


def sat(a):
    return np.clip(a,0,1)


def granite():
    # Two joint families cut through inclined, partially weathered beds.
    warp = noise(4)*.032 + noise(14)*.008 + noise(53)*.0024 + noise(185)*.00075
    u = x + .53*warp
    v = y + warp
    strata = np.sin(2*np.pi*(v*8-u*3))
    strata2 = np.sin(2*np.pi*(v*23-u*9))
    joint = np.abs(np.sin(2*np.pi*(3*u+v+noise(4,2)*.05)))
    splits = np.abs(np.sin(2*np.pi*(2*v-u+.075*noise(4))))
    cracks = sat(1-joint*21)*sat(noise(4,8)+.55) + sat(1-splits*33)*sat(noise(7)+.7)
    chips = sat(-strata*.6-strata2*.4+noise(57)*.22-.44)
    grain = noise(155)*.5 + noise(389)*.35 + noise(910)*.23
    weather = noise(5,3)*.56 + noise(21,11)*.56 + noise(75,41)*.38
    relief = 1.51*weather + .43*grain - 2.36*cracks - .94*chips + strata*.43 + strata2*.22
    normal('T_Schist_N', gaussian_filter(relief,.78,mode='wrap'))
    tga('T_Schist', .76+.156*weather+.084*grain+.042*strata-.24*chips-.34*cracks,
        .55+.17*weather+.13*grain, .15*chips+.7*cracks)


def panels():
    # Fine parallel brush marks, paint chips, grease streaks and ground aggregate.
    grain = noise(920)
    oxide = noise(9,5) + noise(39,12)*.52 + noise(124,31)*.25
    streak = sat(noise(135,5)*.34+noise(24,6)*.37-.29)
    pits = sat(noise(370)*.55+grain*.35-1.3)
    scratches = np.zeros_like(x)
    for i in range(270):
        px,py = rng.integers(N,size=2)
        length = rng.integers(4,84)
        t = np.arange(length)
        a = rng.normal(0,.34) + (np.pi/2 if i%5==0 else 0)
        scratches[(py+t*np.sin(a)).astype(int)%N,(px+t*np.cos(a)).astype(int)%N] = (
            np.sin(t*np.pi/length)*rng.uniform(.35,1))
    cuts = gaussian_filter(scratches,.52,mode='wrap')
    tga('T_Armour',.86+.027*oxide-.093*streak+.03*grain-.21*cuts-.15*pits,
        .5+oxide*.092+noise(8,750)*.071+.13*grain-.44*cuts, np.maximum(cuts, pits))
    normal('T_Armour_N',.012*grain+.019*noise(8,760)-.16*cuts-.13*pits+.071*noise(17))
    dust = noise(6)+.48*noise(17)+.24*noise(46)
    grit = noise(202)+.45*grain
    scuffs = sat(minimum_filter(noise(36,18),size=9,mode='wrap')-.56)
    tga('T_Pavers',.77+.056*dust+.038*grit-.082*scuffs-.32*cuts,
        .51+.085*dust+.11*grit-.28*scuffs-.16*cuts, .65*cuts+.72*pits)
    normal('T_Pavers_N', .11*dust+.033*grit+.02*grain-.09*pits-.15*cuts)


def water():
    # Each band has a different fall speed in the shader.
    u = (x+.008*noise(9,4)+.002*noise(48,10))
    def streaks(w,h):
        return map_coordinates(rng.standard_normal((h,w)),(y*h,u*w),order=1,mode='grid-wrap')
    tga('T_Spindrift', .53+.22*streaks(25,4)+.14*streaks(70,7)+.07*streaks(188,23),
        .48+.22*streaks(49,9)+.17*streaks(166,17)+.11*streaks(452,41),
        .45+.24*noise(6)+.13*noise(21)+.074*noise(69))


if __name__ == '__main__':
    granite()
    panels()
    water()
