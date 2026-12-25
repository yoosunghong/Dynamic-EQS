"""Skyreach. Gameplay measurements in UE centimetres, art in Blender metres."""
LENGTH, WIDTH = 14400, 9600
SPAWN_X = 6120
SPAWN_EXTENT = (250, 650)
SCATTER = 200
NAV_SCALE_Z = 4
POINTS = dict(A=(-3420, 0), B=(0, -3180), C=(0, 0), D=(0, 3180), E=(3420, 0))
ORIGINS = [(36000*(i % 4), 32000*(i // 4)) for i in range(8)]
SCENERY = ('Plaza', 'Defenses', 'Gates', 'Gallery', 'Station', 'Massif', 'Orbital', 'Cascade')
UNSHADOWED = ('Cascade',)
ROOT = '/Game/Game/Maps/Training/Skyreach'
MAP = ROOT + '_5v5'
CAMERA = (-1650, -250, 189)
FOV = 88
TUNNEL_HALF = 310
TOWER_X = 1120
TOWER_Y = 1580
PASSAGES = (-1250, 2090)
OUTCROPS = ((491,1640,474,413,485), (-491,1640,474,413,485), (0,1520,440,250,347))


def cover():
    for s in (-1, 1):
        yield s*4680, 0, 330, 2160, 360
        yield s*604, s*365, 136, 229, 117
        yield s*1300, -s*16, 320, 112, 128
        yield s*1860, 0, 300, 640, 560
        for t in (-1, 1):
            yield s*4570, t*2970, 620, 620, 315
            yield s*3080, t*1750, 1460, 330, 350
            yield s*1360, t*425, 155, 110, 131
            yield s*1860, t*3340, 330, 1100, 270
            yield s*3410, t*4040, 910, 280, 220
            yield s*330, t*690, 380, 125, 130
            yield s*800, t*2200, 195, 570, 170


def walls():
    yield from OUTCROPS
    # Each passage has a clear floor between its two piers.
    for y in PASSAGES:
        for t in (-1,1):
            yield 0, y+t*300, 2*TUNNEL_HALF, 180, 840
    for s in (-1, 1):
        yield s*7275, 0, 150, WIDTH, 1100
        yield 0, s*4875, LENGTH+300, 150, 1100
        yield s*2250, 0, 500, 2400, 630
        for t in (-1, 1):
            yield s*TOWER_X, t*TOWER_Y, 640, 650, 1260
            yield s*1850, t*850, 300, 700, 200


# Run from X = 10 to 17 m. Elevation continues across a 3 m landing.
RAMPS = [(s, t*850) for s in (-1, 1) for t in (-1, 1)]

# Linear colour, metalness, roughness, emission multiplier.
SURFACES = {
    'Ivory': ((.76,.748,.754), .16,.39,0),
    'Pearl': ((.48,.49,.54), .22,.42,0),
    'Edge': ((.235,.25,.30), .48,.33,0),
    'Frame': ((.093,.098,.125), .37,.42,0),
    'Seal': ((.036,.046,.067), .24,.57,0),
    'Paint': ((.94,.465,.108), .16,.44,0),
    'Glass': ((.04,.095,.145), .52,.19,0),
    'Pavement': ((.311,.302,.337), .14,.36,0),
    'Service': ((.16,.165,.21), .16,.394,0),
    'Basalt': ((.154,.159,.18), .01,.73,0),
    'Shale': ((.24,.24,.26), .02,.67,0),
    'Lichen': ((.16,.18,.078), .01,.84,0),
    'Snow': ((.86,.9,.98), 0,.8,0),
    'Lamp': ((1,.51,.217), .05,.32,18),
    'Ice': ((.155,.55,1), .05,.28,18),
    'Red': ((1,.09,.025), .05,.35,5),
}
