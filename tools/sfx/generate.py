"""Generate the demo's sound effects with ElevenLabs and trim them into Saved/Sfx/wav. See README.md.

    python tools/sfx/generate.py                 # only what is not in Saved/Sfx/raw yet
    python tools/sfx/generate.py UI_Click Heal   # generate these again (uses credits)

Needs ffmpeg and ELEVENLABS_API_KEY_MARKETING. Standard library only.
"""
import array
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "Saved" / "Sfx"
RATE = 48000
SPEC = json.loads((HERE / "sounds.json").read_text(encoding="utf-8"))


def generate(name, sound):
    body = {"text": sound["prompt"], "model_id": SPEC["model"], "duration_seconds": sound["seconds"],
            "prompt_influence": 0.6, "loop": sound.get("loop", False)}
    request = urllib.request.Request(
        "https://api.elevenlabs.io/v1/sound-generation?output_format=mp3_44100_128", json.dumps(body).encode(),
        {"xi-api-key": os.environ["ELEVENLABS_API_KEY_MARKETING"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=120) as reply:
            (OUT / "raw" / f"{name}.mp3").write_bytes(reply.read())
    except urllib.error.HTTPError as error:
        sys.exit(f"{name}: HTTP {error.code} {error.read()[:300]}")


def finish(name, sound):
    """Cut the lead-in, keep the wanted length, fade the end and set the peak level."""
    channels = 1 if sound.get("mono") else 2
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(OUT / "raw" / f"{name}.mp3"), "-ac", str(channels), "-ar", str(RATE),
                          "-f", "f32le", "-"], check=True, capture_output=True).stdout
    data = array.array("f")
    data.frombytes(pcm)
    frames = [data[i:i + channels] for i in range(0, len(data), channels)]
    level = [max(abs(s) for s in f) for f in frames]
    top = max(level)
    if top < 0.003:
        sys.exit(f"{name}: silent")
    start = 0
    if not sound.get("loop"):
        # A tick or a shot has to sound the moment it is asked for.
        start = max(next(i for i, v in enumerate(level) if v > top * sound.get("onset", 0.06)) - RATE // 500, 0)
        frames = frames[start:start + int(sound["keep"] * RATE)]
        top = max(max(abs(s) for s in f) for f in frames)
        fade = min(len(frames) // 3, int(0.25 * RATE))
        for i in range(RATE // 1000):  # no pop when the recording starts inside the hit
            frames[i] = [v * i * 1000 / RATE for v in frames[i]]
        for i in range(fade):
            gain = (i / fade) ** 1.5
            frames[-1 - i] = [s * gain for s in frames[-1 - i]]
    gain = 10 ** (sound["peak"] / 20) / top
    out = array.array("h", (round(max(-1.0, min(1.0, s * gain)) * 32767) for f in frames for s in f))
    with wave.open(str(OUT / "wav" / f"SW_{name}.wav"), "wb") as file:
        file.setnchannels(channels)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(out.tobytes())
    loud = 20 * math.log10(max(math.sqrt(sum(s * s for s in out) / len(out)) / 32767, 1e-6))
    print(f"{name:16} {len(frames) / RATE:5.2f} s  cut {start / RATE:.3f} s  rms {loud:6.1f} dB")


for folder in ("raw", "wav"):
    (OUT / folder).mkdir(parents=True, exist_ok=True)
again = sys.argv[1:]
for name in again:
    if name not in SPEC["sounds"]:
        sys.exit(f"unknown sound: {name}")
for name, sound in SPEC["sounds"].items():
    if name in again or not (OUT / "raw" / f"{name}.mp3").exists():
        generate(name, sound)
    finish(name, sound)
