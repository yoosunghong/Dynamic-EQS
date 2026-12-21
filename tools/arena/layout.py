"""Crosscourt, one arena in Unreal centimetres. X points from Red to Blue."""
LENGTH, WIDTH = 12000, 8000
SPAWN_X = 5100
SPAWN_EXTENT = (250, 650)
SCATTER = 200  # additional random XY offset at reset and respawn
POINTS = dict(A=(-2850, 0), B=(0, -2650), C=(0, 0), D=(0, 2650), E=(2850, 0))
ORIGINS = [(18000 * (i % 4), 14000 * (i // 4)) for i in range(8)]


def cover():
    """Center X/Y, full length/width/height. Reflect both axes exactly."""
    for sx in (-1, 1):
        yield sx * 3900, 0, 280, 1800, 350  # spawn screen
        yield sx * 1630, 0, 300, 960, 270  # midfield
        for sy in (-1, 1):
            yield sx * 3850, sy * 2460, 520, 520, 240
            yield sx * 2570, sy * 1450, 1220, 280, 310
            yield sx * 940, sy * 1310, 500, 500, 230
            yield sx * 1550, sy * 2780, 280, 920, 270
            yield sx * 2840, sy * 3370, 760, 240, 210


def walls():
    for sign in (-1, 1):
        yield sign * (LENGTH / 2 + 75), 0, 150, WIDTH, 500
        yield 0, sign * (WIDTH / 2 + 75), LENGTH + 300, 150, 500
