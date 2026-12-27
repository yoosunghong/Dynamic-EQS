"""Turn the recorder's BMP frames into PNG while it runs. python pack.py <takes folder> <stop file>"""
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image


def pack(path):
    with Image.open(path) as im:
        im.convert("RGB").save(path.with_suffix(".tmp"), "PNG", compress_level=2)
    path.with_suffix(".tmp").replace(path.with_suffix(".png"))
    path.unlink()


if __name__ == "__main__":
    folder, stop = map(Path, sys.argv[1:])
    with ProcessPoolExecutor(4) as pool:
        while True:
            last = stop.exists()
            now = time.time()
            # A frame untouched for two seconds is complete.
            ready = [p for p in folder.rglob("*.bmp") if last or now - p.stat().st_mtime > 2]
            list(pool.map(pack, ready))
            if last:
                break
            time.sleep(1)
