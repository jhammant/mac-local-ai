#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = ["soundfile==0.14.0", "numpy==2.5.3"]
# ///
"""End-to-end test for scripts/diarize-lite.py on a synthetic two-voice conversation.

Builds the conversation with macOS `say` (two different system voices, alternating turns,
silence between them), runs diarize-lite on it and checks that:
  - the transcript is recognisable (key words come back),
  - exactly two speakers are found without being told how many,
  - each turn's words land on one speaker, and the two voices get different labels.

    tests/test_diarize_lite.py                 # local ECAPA fallback (no account needed)
    tests/test_diarize_lite.py --engine pyannote   # needs HF access to the gated model
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
VOICES = ("Daniel", "Samantha")  # en_GB male, en_US female; both ship with macOS
TURNS = [
    "Morning. Did the new Mac turn up in the end?",
    "It did, yesterday afternoon. I have been trying to work out which local models to run on it.",
    "Start with one mid sized model in LM Studio and give it a sensible context length.",
    "Makes sense. What about transcribing meetings without sending the audio anywhere?",
    "Whisper runs on the graphics chip, and a speaker embedding model works out who said what.",
    "Brilliant. I will try that this weekend and let you know how it goes.",
]
KEYWORDS = ["Mac", "models", "context", "transcribing", "Whisper", "weekend"]


def build_fixture(workdir: Path) -> tuple[Path, list[tuple[float, float, int]]]:
    """Return the WAV path and the ground truth [(start, end, voice_index)]."""
    sr = 16000
    gap = np.zeros(int(0.8 * sr), dtype=np.float32)
    pieces, truth, t = [], [], 0.0
    for i, line in enumerate(TURNS):
        voice = i % 2
        wav = workdir / f"turn{i}.wav"
        subprocess.run(["say", "-v", VOICES[voice], "-o", str(wav),
                        "--data-format=LEI16@16000", line], check=True)
        audio, rate = sf.read(str(wav), dtype="float32")
        assert rate == sr, rate
        pieces += [audio, gap]
        truth.append((t, t + len(audio) / sr, voice))
        t += (len(audio) + len(gap)) / sr
    out = workdir / "two-voices.wav"
    sf.write(str(out), np.concatenate(pieces), sr)
    return out, truth


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="ecapa", choices=["ecapa", "pyannote", "auto"])
    args = ap.parse_args()

    # Arrange
    with tempfile.TemporaryDirectory(prefix="diarize-lite-test-") as tmp:
        tmp = Path(tmp)
        audio, truth = build_fixture(tmp)
        out_json = tmp / "turns.json"

        # Act
        proc = subprocess.run(
            [str(ROOT / "scripts" / "diarize-lite.py"), str(audio), "-o", str(tmp / "t.md"),
             "--json", str(out_json), "--engine", args.engine],
            capture_output=True, text=True,
        )
        print(proc.stderr, file=sys.stderr)
        assert proc.returncode == 0, f"diarize-lite failed: {proc.returncode}"
        blocks = json.loads(out_json.read_text())
        print((tmp / "t.md").read_text())

    # Assert
    failures = []
    text = " ".join(b["text"] for b in blocks)
    missing = [k for k in KEYWORDS if k.lower() not in text.lower()]
    if missing:
        failures.append(f"transcript is missing {missing}")

    speakers = {b["speaker"] for b in blocks}
    if len(speakers) != 2:
        failures.append(f"expected 2 speakers, found {len(speakers)}: {sorted(speakers)}")

    label_for_turn = []
    for start, end, _voice in truth:
        inside = [b["speaker"] for b in blocks if start - 0.3 <= (b["start"] + b["end"]) / 2 <= end + 0.3]
        label_for_turn.append(max(set(inside), key=inside.count) if inside else None)
    voice_labels: dict[int, set] = {0: set(), 1: set()}
    for (_s, _e, voice), label in zip(truth, label_for_turn):
        voice_labels[voice].add(label)
    if any(len(v) != 1 or None in v for v in voice_labels.values()):
        failures.append(f"a voice got more than one label (or none): {voice_labels}")
    elif voice_labels[0] == voice_labels[1]:
        failures.append(f"both voices got the same label: {voice_labels}")

    # Turn boundaries: each turn's text should start with that turn's first word (Whisper
    # stretches a first word back into the preceding silence; it must still land here).
    def first_word(t: str) -> str:
        return t.split()[0].strip(".,!?").lower() if t.split() else ""
    starts = {first_word(b["text"]) for b in blocks}
    stray = [first_word(line) for line in TURNS if first_word(line) not in starts]
    if stray:
        failures.append(f"these turn-opening words landed on the previous speaker: {stray}")

    if failures:
        print("FAIL\n  " + "\n  ".join(failures))
        return 1
    print(f"PASS: 2 speakers, every turn attributed correctly ({args.engine})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
