#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = [
#   "mlx==0.31.2",
#   "mlx-lm==0.31.3",
#   "mlx-audio==0.4.3",
#   "transformers==5.7.0",
#   "numpy==2.4.4",
# ]
# ///
"""speak: natural-sounding speech, generated locally, from a written description of the voice.

    scripts/speak.py "Your build finished." -o done.m4a
    scripts/speak.py "Welcome back." --voice "A warm, calm British woman in her fifties, unhurried" -o hi.wav
    scripts/speak.py "Testing." --play

Uses Qwen3-TTS VoiceDesign through mlx-audio on the GPU. First run downloads ~4 GB; after that
a line takes a few seconds. Far better than `say` for demos, games, prompts and voiceovers.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16"
DEFAULT_VOICE = "A friendly, clear British man in his forties, speaking at a relaxed pace."


def main() -> int:
    ap = argparse.ArgumentParser(description="Local text-to-speech with a described voice.")
    ap.add_argument("text", help="what to say")
    ap.add_argument("-o", "--out", type=Path, help="output .wav or .m4a (default: speech.wav)")
    ap.add_argument("--voice", default=DEFAULT_VOICE, help="describe the voice in plain English")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--play", action="store_true", help="play it with afplay when done")
    args = ap.parse_args()

    from mlx_audio.tts.generate import generate_audio

    out = args.out or Path("speech.wav")
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="speak-") as tmp:
        generate_audio(text=args.text, model=args.model, instruct=args.voice,
                       output_path=tmp, file_prefix="line", audio_format="wav",
                       save=True, verbose=False)
        wavs = sorted(Path(tmp).glob("*.wav"))
        if not wavs:
            print("nothing was generated", file=sys.stderr)
            return 1
        if out.suffix.lower() == ".m4a":  # AAC: a tenth of the size, plays everywhere
            subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "64000", str(wavs[0]), str(out)],
                           check=True)
        else:
            out.write_bytes(wavs[0].read_bytes())
    print(f"wrote {out} in {time.time() - t0:.1f}s", file=sys.stderr)
    if args.play:
        subprocess.run(["afplay", str(out)], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
