"""Cut the recorded takes into the portfolio film (1080p, 30 fps, Korean captions).

    python tools/spectator/film.py            every segment, then the joined film
    python tools/spectator/film.py --still    one frame per segment, for a quick look

Needs Pillow, NumPy and ffmpeg. Reads Saved/Spectator/takes, writes Saved/Spectator/film.
"""
import argparse
import concurrent.futures as cf
import json
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
TAKES = ROOT / "Saved/Spectator/takes"
OUT = ROOT / "Saved/Spectator/film"
W, H, FPS = 1920, 1080, 30
NIGHT, PANEL = (8, 15, 28), (17, 28, 50)
WHITE, GREY = (240, 245, 252), (150, 165, 190)
VIOLET, TEAL, AMBER, ROSE = (155, 100, 245), (95, 240, 225), (246, 190, 108), (250, 105, 130)
FADE = 10
INSET = (128, 22, 1664, 936)  # x, y, w, h of the game picture above a caption strip


@lru_cache(None)
def font(size, weight=500):
    f = ImageFont.truetype("C:/Windows/Fonts/NotoSansKR-VF.ttf", size)
    f.set_variation_by_axes([weight])
    return f


def ease(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def text(d, xy, s, size, fill=WHITE, weight=500, anchor="la"):
    d.text(xy, s, font=font(size, weight), fill=fill, anchor=anchor)


def night():
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None]
    glow = np.exp(-((x - .15) ** 2 * 5 + (y - 1) ** 2 * 6))
    rgb = np.stack([NIGHT[0] + glow * 34, NIGHT[1] + glow * 6, NIGHT[2] + glow * 44], -1)
    # Dither, or the slow gradient shows bands.
    rgb = np.broadcast_to(rgb, (H, W, 3)) + np.random.default_rng(1).uniform(-.8, .8, (H, W, 1))
    return Image.fromarray(rgb.clip(0, 255).astype(np.uint8))


@lru_cache(None)
def backdrop():
    return night()


def panel(d, box, edge=VIOLET, fill=PANEL, cut=22, width=2):
    x0, y0, x1, y1 = box
    p = [(x0, y0), (x1 - cut, y0), (x1, y0 + cut), (x1, y1), (x0 + cut, y1), (x0, y1 - cut)]
    d.polygon(p, fill=fill)
    d.line(p + [p[0]], fill=edge, width=width, joint="curve")


def caption(img, lines, t, inset):
    """Two-line caption, faded in; white on the strip below the picture or shadowed over it."""
    a = ease(t / .35)
    layer = Image.new("RGBA", img.size)
    d = ImageDraw.Draw(layer)
    y = 1018 if inset else 985
    y -= 25 * (len(lines) - 1)
    if not inset:
        # Darken the bottom of the picture so white text reads on the bright floor.
        ramp = np.clip((np.arange(H) - 800) / 200, 0, 1)[:, None] * 175 * np.ones((1, W))
        layer.putalpha(Image.fromarray(ramp.astype(np.uint8)))
        for i, s in enumerate(lines):
            text(d, (W / 2, y + i * 50), s, 38, (0, 0, 0, 255), 600, "mm")
        layer = layer.filter(ImageFilter.GaussianBlur(5))
        d = ImageDraw.Draw(layer)
    for i, s in enumerate(lines):
        text(d, (W / 2, y + i * 50), s, 38 if not inset else 36, WHITE + (255,), 600, "mm")
    layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
    img.paste(layer, (0, 0), layer)


def frame_path(take, n):
    folder = TAKES / take
    return folder / f"{n:05d}.png"


def shot(take, first, speed=1, inset=False, label=None, extra=None):
    def draw(i, _):
        n = first + round(i * speed)
        pic = Image.open(frame_path(take, n)).convert("RGB")
        if extra:
            extra(pic, n)
        if not inset:
            return pic
        img = backdrop().copy()
        x, y, w, h = INSET
        img.paste(pic.resize((w, h), Image.LANCZOS), (x, y))
        d = ImageDraw.Draw(img)
        d.rectangle((x - 2, y - 2, x + w + 1, y + h + 1), outline=(70, 95, 150), width=2)
        if label:
            text(d, (x + w - 18, y + h - 16), label, 26, GREY, 600, "rs")
        return img
    return draw


def cuts(take, ranges, **kw):
    """Several stretches of one take, back to back."""
    frames = [n for a, b in ranges for n in range(a, b)]
    parts = {n: shot(take, n, **kw) for n in frames}
    return lambda i, _: parts[frames[min(i, len(frames) - 1)]](0, _)


@lru_cache(None)
def rows(take):
    return [json.loads(s) for s in (TAKES / take / "frames.jsonl").read_text().splitlines()]


def pointer(pic, n):
    """The mouse is not part of an offscreen frame; draw it where the recorder clicked."""
    log = rows("select")
    hit = next(r["frame"] for r in log if r.get("click"))
    if n > hit + 28:
        return
    x, y = log[min(n, hit)]["agent"]
    t = ease((n - hit + 15) / 14)
    x, y = 1500 + (x - 1500) * t, 860 + (y - 860) * t
    d = ImageDraw.Draw(pic, "RGBA")
    if n >= hit - 1:
        r = 12 + (n - hit) * 2.2
        d.ellipse((x - r, y - r, x + r, y + r), outline=TEAL + (max(0, 235 - (n - hit) * 9),), width=5)
    p = [(0, 0), (0, 34), (8, 27), (14, 41), (20, 38), (14, 25), (25, 24)]
    d.polygon([(x + a * 1.2, y + b * 1.2) for a, b in p], fill=(255, 255, 255, 255), outline=(10, 15, 25, 255), width=2)


def title(i, n):
    img = shot("aerial", 0)(i, n)
    veil = Image.new("RGB", img.size, NIGHT)
    img = Image.blend(img, veil, .5)
    layer = Image.new("RGBA", img.size)
    d = ImageDraw.Draw(layer)
    t = ease((i - 8) / 24)
    text(d, (W / 2, 470), "Dynamic EQS", 150, WHITE + (int(255 * t),), 800, "mm")
    w = 330 * t
    d.line((W / 2 - w, 575, W / 2 + w, 575), fill=TEAL + (int(255 * t),), width=4)
    t = ease((i - 22) / 24)
    text(d, (W / 2, 640), "강화학습으로 언리얼 엔진 EQS의 가중치를 조절하는 5대5 거점전 AI", 44, WHITE + (int(255 * t),), 500, "mm")
    text(d, (W / 2, 712), "Unreal Engine 5.6 · MAPPO · 1인 개발", 32, GREY + (int(255 * t),), 500, "mm")
    img.paste(layer, (0, 0), layer)
    return img


def heading(d, s, sub=None):
    d.rectangle((120, 92, 128, 158), fill=TEAL)
    text(d, (152, 125), s, 54, WHITE, 750, "lm")
    if sub:
        text(d, (152, 188), sub, 31, GREY, 450, "lm")


def appear(img, i, start, draw):
    """Draw onto a copy and blend it in, sliding is left out so text stays crisp."""
    t = ease((i - start) / 14)
    if t <= 0:
        return img
    top = img.copy()
    draw(ImageDraw.Draw(top))
    return top if t >= 1 else Image.blend(img, top, t)


def method(i, n):
    img = backdrop().copy()
    heading(ImageDraw.Draw(img), "정책은 이동 명령 대신 EQS 가중치를 냅니다", "위치를 찾고 길을 가는 일은 언리얼 엔진이 그대로 맡습니다")
    steps = [("관측", ["자신·아군·적의 상태", "거점 5곳의 소유와 거리"], GREY),
             ("역할별 정책", ["MAPPO + Attention", "Strike / Vanguard / Support"], VIOLET),
             ("가중치 7개", ["−1 ~ +1 연속값", "매 결정마다 갱신"], TEAL),
             ("EQS", ["후보 위치 48개 채점", "가장 높은 곳으로 이동"], AMBER)]
    for k, (name, lines, colour) in enumerate(steps):
        x = 120 + k * 432

        def box(d, x=x, name=name, lines=lines, colour=colour, k=k):
            panel(d, (x, 300, x + 384, 560), colour)
            text(d, (x + 192, 365), name, 44, colour if colour != GREY else WHITE, 750, "mm")
            for j, s in enumerate(lines):
                text(d, (x + 192, 446 + j * 48), s, 27, WHITE, 450, "mm")
            if k:
                d.polygon([(x - 34, 416), (x - 14, 430), (x - 34, 444)], fill=WHITE)
        img = appear(img, i, 12 + k * 26, box)
    names = ["적 거점", "아군 거점", "엄폐물 밀도", "적 가시성", "아군 거리", "교전 거리", "담당 거점"]

    def chips(d):
        text(d, (W / 2, 680), "정책이 정하는 가중치", 32, GREY, 500, "mm")
        for k, s in enumerate(names):
            x = 120 + k * 240
            panel(d, (x, 725, x + 226, 800), TEAL, cut=14)
            text(d, (x + 113, 762), s, 30, WHITE, 600, "mm")
    return appear(img, i, 128, chips)


def result(i, n):
    img = backdrop().copy()
    heading(ImageDraw.Draw(img), "수작업 고정값보다 종료 점수 차가 평균 438.9점 높았습니다",
            "Crosscourt 맵 · 같은 시작 조건 144개 · 스크립트 AI 상대 · 600점 선취 · 95% 구간 +399.2 ~ +481.2")
    data = [("수작업 고정값", -292.7, "9승 135패", AMBER), ("정책 출력의 평균을 고정", 80.2, "96승 48패", VIOLET),
            ("동적 가중치", 146.2, "101승 43패", TEAL)]
    zero, unit = 1120, 1.5
    for k, (name, v, record, colour) in enumerate(data):
        y = 370 + k * 165

        def bar(d, y=y, v=v, name=name, record=record, colour=colour, k=k):
            t = ease((i - 14 - k * 22) / 26)
            text(d, (120, y - 20), name, 38, WHITE, 650, "lm")
            text(d, (120, y + 32), record, 32, colour, 600, "lm")
            x = zero + v * unit * t
            d.rounded_rectangle((min(zero, x), y - 34, max(zero, x) + 1, y + 34), 6, fill=colour)
            text(d, (x + (18 if v > 0 else -18), y), f"{v * t:+.1f}".replace("-", "−"), 42, WHITE, 700, "lm" if v > 0 else "rm")
        img = appear(img, i, 10 + k * 22, bar)
    d = ImageDraw.Draw(img)
    d.line((zero, 310, zero, 760), fill=WHITE, width=2)
    text(d, (zero, 800), "Blue 종료 점수 차 평균", 28, GREY, 450, "mm")
    text(d, (120, 940), "이 실험의 경기에는 처치 점수가 없어, 교전 없이 거점 점령으로 승부가 났을 가능성이 큽니다", 28, GREY, 450, "lm")
    return img


def source(i, n):
    img = backdrop().copy()
    heading(ImageDraw.Draw(img), "이득의 대부분은 학습이 찾은 평균 가중치에서 나왔습니다",
            "평균 가중치를 고정한 방식 대비, 상황에 따라 바꾸는 동적 방식의 추가 점수 차 (95% 구간)")
    zero, unit = 860, 6.4
    d = ImageDraw.Draw(img)
    for v in (-50, 0, 50, 100):
        x = zero + v * unit
        d.line((x, 300, x, 690), fill=WHITE if v == 0 else (45, 60, 90), width=2)
        text(d, (x, 725), f"{v:+d}".replace("-", "−") if v else "0", 28, GREY, 500, "mm")
    data = [("첫 실험", "시작 조건 144개", 65.9, 19.5, 115.0, TEAL), ("재실험", "새 시작 조건 144개", 23.3, -11.3, 55.7, AMBER)]
    for k, (name, games, v, lo, hi, colour) in enumerate(data):
        y = 400 + k * 180

        def line(d, y=y, name=name, games=games, v=v, lo=lo, hi=hi, colour=colour, k=k):
            t = ease((i - 18 - k * 34) / 26)
            text(d, (120, y - 18), name, 38, WHITE, 650, "lm")
            text(d, (120, y + 32), games, 30, GREY, 500, "lm")
            a, b, c = (zero + unit * (v + (q - v) * t) for q in (lo, hi, v))
            d.line((a, y, b, y), fill=colour, width=8)
            for x in (a, b):
                d.line((x, y - 20, x, y + 20), fill=colour, width=6)
            d.ellipse((c - 15, y - 15, c + 15, y + 15), fill=WHITE)
            s = f"{v:+.1f}  [{lo:+.1f}, {hi:+.1f}]".replace("-", "−")
            box = d.textbbox((c, y - 54), s, font=font(34, 650), anchor="mm")
            d.rectangle((box[0] - 10, box[1] - 6, box[2] + 10, box[3] + 6), fill=NIGHT)
            text(d, (c, y - 54), s, 34, WHITE, 650, "mm")
        img = appear(img, i, 14 + k * 34, line)

    def verdict(d):
        text(d, (W / 2, 820), "재실험의 구간이 0을 포함하므로, 추가 이득은 확정하지 못했습니다", 38, WHITE, 700, "mm")
    return appear(img, i, 100, verdict)


def build(i, n):
    img = backdrop().copy()
    heading(ImageDraw.Draw(img), "직접 구현한 범위")
    data = [("UE5 C++", ["Dynamic EQS 플러그인", "GAS 전투와 관전 화면"], TEAL),
            ("학습 환경", ["Schola(gRPC) · Ray RLlib 연동", "에피소드 정지 결함 수정, PR #2 머지"], VIOLET),
            ("정책", ["역할별 MAPPO 정책", "Self · Cross Attention"], AMBER),
            ("인프라", ["EC2 한 대에서 UE 4개 병렬 학습", "Docker · S3 체크포인트 동기화"], ROSE)]
    for k, (name, lines, colour) in enumerate(data):
        x, y = 120 + (k % 2) * 850, 270 + (k // 2) * 300

        def box(d, x=x, y=y, name=name, lines=lines, colour=colour):
            panel(d, (x, y, x + 820, y + 262), colour)
            text(d, (x + 44, y + 66), name, 44, colour, 750, "lm")
            for j, s in enumerate(lines):
                text(d, (x + 44, y + 140 + j * 56), s, 34, WHITE, 500, "lm")
        img = appear(img, i, 8 + k * 16, box)
    return img


def end(i, n):
    img = backdrop().copy()

    def card(d):
        text(d, (W / 2, 430), "Dynamic EQS", 120, WHITE, 800, "mm")
        d.line((W / 2 - 270, 515, W / 2 + 270, 515), fill=TEAL, width=4)
        text(d, (W / 2, 590), "github.com/yoosunghong/Dynamic-EQS", 42, WHITE, 550, "mm")
        text(d, (W / 2, 655), "yoosung.dev/projects/dynamic-eqs", 36, GREY, 500, "mm")
        text(d, (W / 2, 900), "시연 장면은 Skyreach 맵에서 녹화했으며, 점수 결과는 별도의 Crosscourt 실험에서 나왔습니다", 28, GREY, 450, "mm")
    return appear(img, i, 6, card)


CUT = []  # filled at the end of the file


def render(job):
    k, still = job
    name, seconds, draw, notes, inset = CUT[k]
    n = round(seconds * FPS)
    todo = [int(n * .8)] if still else range(n)
    pipe = None
    if not still:
        pipe = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                 "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-threads", "2", "-preset", "medium", "-crf", "16",
                                 "-pix_fmt", "yuv420p", str(OUT / f"{k:02d}-{name}.mp4")], stdin=subprocess.PIPE)
    for i in todo:
        img = draw(i, n)
        now = i / FPS
        live = [x for x in notes if x[0] <= now]
        if live:
            caption(img, live[-1][1], now - live[-1][0], inset)
        edge = min(1, (i + 1) / FADE, (n - i) / FADE)
        if edge < 1:
            img = Image.blend(Image.new("RGB", img.size, NIGHT), img, edge)
        if still:
            img.resize((960, 540)).save(OUT / f"still-{k:02d}.png")
        else:
            pipe.stdin.write(img.tobytes())
    if pipe:
        pipe.stdin.close()
        if pipe.wait():
            raise RuntimeError(name)
    return name


def srt():
    def stamp(s):
        return f"{int(s // 3600):02d}:{int(s // 60 % 60):02d}:{int(s % 60):02d},{round(s % 1 * 1000):03d}"
    out, at, k = [], 0, 1
    for _, seconds, _, notes, _ in CUT:
        for j, (start, lines) in enumerate(notes):
            stop = notes[j + 1][0] if j + 1 < len(notes) else seconds - .2
            out.append(f"{k}\n{stamp(at + start)} --> {stamp(at + stop)}\n" + "\n".join(lines) + "\n")
            k += 1
        at += seconds
    (OUT / "dynamic-eqs-ko.srt").write_text("\n".join(out), encoding="utf-8")
    return at


def music(seconds):
    """A quiet synthesised pad with a soft pulse: no licensed audio is used."""
    rate = 44100
    n = int(seconds * rate)
    t = np.arange(n) / rate
    mix = np.zeros((n, 2))
    chords = [(110, 164.81, 220, 261.63, 329.63), (87.31, 130.81, 220, 261.63, 349.23),
              (130.81, 196, 261.63, 329.63, 392), (98, 146.83, 246.94, 293.66, 392)]
    bar = 5.0
    for b in range(int(seconds / bar) + 1):
        s, e = int(b * bar * rate), min(n, int((b * bar + bar + 2) * rate))
        if s >= n:
            break
        u = t[s:e] - b * bar
        env = np.clip(u / 1.8, 0, 1) * np.clip((bar + 2 - u) / 2, 0, 1)
        env = env * env * (3 - 2 * env)
        for k, f in enumerate(chords[b % 4]):
            for detune, side in ((-.0016, 0), (.0016, 1)):
                w = 2 * np.pi * f * (1 + detune) * u
                mix[s:e, side] += env * (np.sin(w + k) + .28 * np.sin(2 * w) + .1 * np.sin(3 * w)) / (3 + k)
        for beat in range(8):
            f = chords[b % 4][2 + beat % 3] * 2
            p0 = s + int(beat * bar / 8 * rate)
            p1 = min(n, p0 + int(1.1 * rate))
            if p0 >= n:
                break
            v = t[: p1 - p0]
            tone = np.sin(2 * np.pi * f * v) * np.exp(-v * 5) * np.clip(v / .008, 0, 1) * .16
            pan = .3 + .4 * (beat % 2)
            mix[p0:p1, 0] += tone * (1 - pan)
            mix[p0:p1, 1] += tone * pan
    mix *= (np.clip(t / 2, 0, 1) * np.clip((seconds - t) / 4, 0, 1))[:, None]
    mix *= .28 / np.abs(mix).max()
    with wave.open(str(OUT / "music.wav"), "wb") as f:
        f.setnchannels(2), f.setsampwidth(2), f.setframerate(rate)
        f.writeframes((mix * 32767).astype("<i2").tobytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--still", action="store_true")
    parser.add_argument("--only", type=int, nargs="*")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(k, args.still) for k in (args.only if args.only is not None else range(len(CUT)))]
    with cf.ProcessPoolExecutor(5) as pool:
        for name in pool.map(render, jobs):
            print(name, flush=True)
    if args.still:
        return
    seconds = srt()
    music(seconds)
    listing = OUT / "list.txt"
    listing.write_text("".join(f"file '{k:02d}-{c[0]}.mp4'\n" for k, c in enumerate(CUT)))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(OUT / "music.wav"),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                    str(OUT / "dynamic-eqs-portfolio.mp4")], check=True)
    print(f"{seconds:.1f}s")


# name, seconds, picture, [(from second, caption lines)], captions below the picture
CUT[:] = [
    ("title", 6.5, title, [], False),
    ("problem", 8, cuts("combat", [(0, 105), (234, 339), (579, 604)]), [
        (.6, ["언리얼 엔진의 EQS는 후보 위치마다 점수를 매겨 이동할 곳을 고릅니다"]),
        (4.4, ["점수에 쓰는 가중치는 보통 사람이 정한 고정값이라", "상황이 바뀌어도 그대로입니다"])], False),
    ("method", 10, method, [], False),
    ("select", 7, shot("select", 30, inset=True, extra=pointer), [
        (.3, ["경기 중 NPC를 클릭하면"]),
        (1.6, ["체력, 목표 거점, 현재 가중치 7개를 홀로그램과 정보창으로 보여 줍니다"])], True),
    ("third", 12, cuts("third", [(262, 472), (490, 640)], inset=True), [
        (.3, ["3인칭으로 따라가면 정책이 가중치를 바꾸는 과정이 실시간으로 보입니다"]),
        (6.8, ["같은 정책 구조라도 역할마다 따로 학습해 서로 다른 값을 냅니다"])], True),
    ("capture", 10.5, shot("capture", 0, inset=True), [
        (.3, ["거점에 들어가면 점령이 시작되고"]),
        (3.2, ["빛기둥은 팀 색으로 진해지고, 바닥 레이저는 진행도만큼 채워집니다"])], True),
    ("combat", 7.5, cuts("combat", [(434, 550), (342, 433)]), [
        (.4, ["사격과 회복 능력은 언리얼 GAS로 구현했습니다"])], False),
    ("compare", 19, shot("compare", 112, inset=True), [
        (.4, ["시작 위치, 역할, 상대 난이도가 같은 두 경기", "왼쪽은 수작업 고정값, 오른쪽은 학습한 정책"]),
        (4.6, ["왼쪽 막대는 그대로이고", "오른쪽 막대는 결정할 때마다 달라집니다"]),
        (8.6, ["9초, 같은 Strike인데 왼쪽은 이미 거점 안에 있고", "오른쪽은 아직 벽 뒤에 있습니다"]),
        (13.4, ["두 팀 모두 E를 점령했고, 이 구간의 득점은 거의 같습니다", "성과 차이는 별도의 실험으로 확인했습니다"])], True),
    ("result", 10, result, [], False),
    ("source", 10, source, [], False),
    ("build", 8, build, [], False),
    ("end", 6, end, [], False),
]

if __name__ == "__main__":
    main()
