#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = [
#   "mlx-whisper==0.4.3",
#   "speechbrain==1.1.1",
#   "pyannote.audio==4.0.7",
#   "huggingface_hub==1.31.0",
#   "torch==2.14.0",
#   "torchaudio==2.11.0",
#   "soundfile==0.14.0",
#   "numpy==2.5.3",
#   "scikit-learn==1.9.1",
# ]
# ///
"""diarize-lite: who said what in a recording, entirely on your Mac.

    scripts/diarize-lite.py call.m4a                    # transcript to stdout
    scripts/diarize-lite.py call.m4a -o call.md --speakers 3 \
        --prompt "Priya, Okonkwo, Kubernetes" --map "SPEAKER_00=Alice,SPEAKER_01=Priya"

Pipeline:
  1. Transcript: Apple's own on-device Voice Memos transcript if the m4a carries one
     (a `tsrp` atom, free, no model run), else local Whisper (mlx-whisper, on the GPU).
  2. Diarization: pyannote speaker-diarization-community-1 when your Hugging Face token
     has access to that gated model, else a fully local speechbrain ECAPA embedding +
     agglomerative clustering fallback that needs no account at all.
  3. Alignment: each word goes to the speaker turn its midpoint falls in.

Nothing leaves the machine except the one-time model downloads from Hugging Face.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("PYANNOTE_METRICS_ENABLED", "0")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
PYANNOTE_MODEL = "pyannote/speaker-diarization-community-1"
ECAPA_MODEL = "speechbrain/spkrec-ecapa-voxceleb"


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Turn:
    start: float
    end: float
    speaker: str


def log(msg: str) -> None:
    print(f"[diarize-lite] {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- audio

def to_wav16k(src: Path, workdir: Path) -> Path:
    """Convert anything macOS can decode to 16 kHz mono 16-bit WAV with the built-in afconvert."""
    out = workdir / "audio-16k.wav"
    subprocess.run(
        ["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(src), str(out)],
        check=True, capture_output=True,
    )
    return out


# ------------------------------------------------- Voice Memos transcript

_CONTAINERS = {"moov", "trak", "mdia", "minf", "stbl", "udta", "edts", "dinf"}


def _find_atom(f, end: int, want: str, prefix: str = "") -> bytes | None:
    while f.tell() < end:
        pos = f.tell()
        header = f.read(8)
        if len(header) < 8:
            return None
        size, kind = struct.unpack(">I4s", header)
        kind = kind.decode("latin1")
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
        elif size == 0:
            size = end - pos
        if size < 8:
            return None
        if kind == want:
            f.seek(pos + 8)
            return f.read(size - 8)
        if kind in _CONTAINERS:
            found = _find_atom(f, pos + size, want, f"{prefix}/{kind}")
            if found is not None:
                return found
        f.seek(pos + size)
    return None


def voice_memos_transcript(path: Path) -> list[Word] | None:
    """Apple Voice Memos keeps its on-device transcript as JSON in a `tsrp` MP4 atom."""
    if path.suffix.lower() not in {".m4a", ".mp4", ".qta"}:
        return None
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            end = f.tell()
            f.seek(0)
            raw = _find_atom(f, end, "tsrp")
        if raw is None:
            return None
        attrs = json.loads(raw)["attributedString"]
        runs, table = attrs["runs"], attrs["attributeTable"]
    except (OSError, ValueError, KeyError, TypeError, struct.error):
        return None
    words = []
    for i in range(0, len(runs) - 1, 2):
        text, idx = runs[i], runs[i + 1]
        if not isinstance(text, str) or not text.strip():
            continue
        try:
            start, end = table[idx]["timeRange"]
        except (IndexError, KeyError, TypeError, ValueError):
            continue
        words.append(Word(text=text, start=float(start), end=float(end)))
    return sorted(words, key=lambda w: w.start) or None


# ------------------------------------------------------------ whisper

def whisper_transcript(wav: Path, prompt: str | None, model: str) -> list[Word]:
    import mlx_whisper
    import numpy as np
    import soundfile as sf

    audio, _ = sf.read(str(wav), dtype="float32")
    result = mlx_whisper.transcribe(
        np.asarray(audio, dtype=np.float32),
        path_or_hf_repo=model,
        word_timestamps=True,
        initial_prompt=prompt or None,  # names and jargon you expect: biases decoding towards them
        condition_on_previous_text=False,  # stops Whisper looping a phrase through silence
        verbose=None,
    )
    words = []
    for seg in result.get("segments", []):
        for w in seg.get("words", []):
            words.append(Word(text=w["word"], start=float(w["start"]), end=float(w["end"])))
    return words


# --------------------------------------------------------- diarization

def _device() -> str:
    import torch
    return "mps" if torch.backends.mps.is_available() else "cpu"


def diarize_pyannote(wav: Path, num_speakers: int | None) -> list[Turn]:
    import soundfile as sf
    import torch
    from pyannote.audio import Pipeline

    pipeline = Pipeline.from_pretrained(PYANNOTE_MODEL, token=True)  # reads your HF login/token
    if pipeline is None:
        raise RuntimeError("no access to the gated pyannote model")
    pipeline.to(torch.device(_device()))
    waveform, sr = sf.read(str(wav), dtype="float32", always_2d=True)
    audio = {"waveform": torch.from_numpy(waveform.T.copy()), "sample_rate": sr}
    output = pipeline(audio, **({"num_speakers": num_speakers} if num_speakers else {}))
    order: dict[str, str] = {}  # number speakers in order of first appearance
    turns = [
        Turn(float(t.start), float(t.end), order.setdefault(str(spk), f"SPEAKER_{len(order):02d}"))
        for t, _, spk in sorted(output.speaker_diarization.itertracks(yield_label=True), key=lambda x: x[0].start)
    ]
    if _device() == "mps":
        torch.mps.empty_cache()  # PyTorch caches freed GPU memory; give it back
    return turns


def diarize_ecapa(wav: Path, num_speakers: int | None, window_s: float = 1.5, hop_s: float = 0.75) -> list[Turn]:
    """Speaker embeddings over a sliding window, clustered. Coarser, but no account needed."""
    import numpy as np
    import soundfile as sf
    import torch
    from sklearn.cluster import AgglomerativeClustering
    from sklearn.metrics import silhouette_score
    from speechbrain.inference.speaker import EncoderClassifier

    encoder = EncoderClassifier.from_hparams(source=ECAPA_MODEL, run_opts={"device": "cpu"})
    signal, sr = sf.read(str(wav), dtype="float32")
    win, hop = int(window_s * sr), int(hop_s * sr)
    starts = list(range(0, max(1, len(signal) - win), hop))
    rms = [float(np.sqrt(np.mean(signal[s:s + win] ** 2))) for s in starts]
    voiced = [r for r in rms if r > 0]
    threshold = max(1e-4, 0.15 * (float(np.median(voiced)) if voiced else 1e-4))

    spans, embs = [], []
    for s, r in zip(starts, rms):
        if r < threshold or len(signal[s:s + win]) < win:
            continue  # crude voice activity detection: skip near-silence
        with torch.no_grad():
            e = encoder.encode_batch(torch.from_numpy(signal[s:s + win]).unsqueeze(0)).squeeze().numpy()
        spans.append((s / sr, (s + win) / sr))
        embs.append(e / max(1e-12, float(np.linalg.norm(e))))
    if len(embs) < 3:
        return [Turn(a, b, "SPEAKER_00") for a, b in spans]

    matrix = np.vstack(embs)
    k = num_speakers
    if not k:  # estimate speaker count: best silhouette over 2..6 clusters
        best, best_score = 2, -1.0
        for n in range(2, min(6, len(matrix) - 1) + 1):
            labels = AgglomerativeClustering(n_clusters=n, linkage="ward").fit_predict(matrix)
            if len(set(labels)) > 1:
                score = silhouette_score(matrix, labels, metric="cosine")
                if score > best_score:
                    best, best_score = n, score
        k = best
        log(f"estimated {k} speakers (pass --speakers N if you know)")
    # Ward linkage on unit-length embeddings. Average-linkage cosine looked like the obvious
    # choice and put every window of a real 10-minute, two-person call into one speaker;
    # Ward agreed with pyannote on 96% of windows of that same call.
    labels = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(matrix)

    # Number speakers in order of first appearance, then merge adjacent windows.
    order: dict[int, str] = {}
    turns: list[Turn] = []
    for (a, b), lbl in zip(spans, labels):
        spk = order.setdefault(int(lbl), f"SPEAKER_{len(order):02d}")
        if turns and turns[-1].speaker == spk and a - turns[-1].end <= hop_s + 0.05:
            turns[-1].end = b
        elif turns and turns[-1].end > a:  # overlapping window, new speaker: split the overlap
            mid = (a + turns[-1].end) / 2
            turns[-1].end = mid
            turns.append(Turn(mid, b, spk))
        else:
            turns.append(Turn(a, b, spk))
    return turns


# ------------------------------------------------------------- output

def assign(words: list[Word], turns: list[Turn]) -> list[tuple[str, Word]]:
    """Give each word to the turn it overlaps most; a word in a gap goes to the nearest turn.

    Whisper often stretches the first word of a turn back into the silence before it, so
    "whichever turn was running at the word's midpoint" hands it to the previous speaker.
    """
    out = []
    for w in words:
        best, best_key = None, None
        for t in turns:
            overlap = min(w.end, t.end) - max(w.start, t.start)
            distance = max(t.start - w.end, w.start - t.end, 0.0)
            key = (max(overlap, 0.0), -distance)
            if best_key is None or key > best_key:
                best, best_key = t, key
        out.append((best.speaker if best else "UNKNOWN", w))
    return out


def render(labelled: list[tuple[str, Word]], names: dict[str, str], max_gap: float = 2.0) -> list[dict]:
    blocks: list[dict] = []
    for spk, w in labelled:
        who = names.get(spk, spk)
        if blocks and blocks[-1]["speaker"] == who and w.start - blocks[-1]["end"] <= max_gap:
            blocks[-1]["text"] += w.text
            blocks[-1]["end"] = w.end
        else:
            blocks.append({"speaker": who, "start": w.start, "end": w.end, "text": w.text})
    for b in blocks:
        b["text"] = " ".join(b["text"].split())
    return blocks


def mmss(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Local transcription + speaker diarization for macOS.")
    ap.add_argument("audio", type=Path, help="any audio macOS can read (m4a, mp3, wav, ...)")
    ap.add_argument("-o", "--out", type=Path, help="write the markdown transcript here (default: stdout)")
    ap.add_argument("--json", type=Path, help="also write turns as JSON")
    ap.add_argument("--speakers", type=int, help="number of speakers, if you know it")
    ap.add_argument("--prompt", help="names and jargon to expect, e.g. 'Priya, Okonkwo, Kubernetes'")
    ap.add_argument("--map", default="", help="rename labels: 'SPEAKER_00=Alice,SPEAKER_01=Priya'")
    ap.add_argument("--whisper-model", default=WHISPER_MODEL)
    ap.add_argument("--engine", choices=["auto", "pyannote", "ecapa"], default="auto",
                    help="auto tries pyannote (needs HF access to the gated model) then falls back")
    ap.add_argument("--no-apple-transcript", action="store_true", help="ignore a Voice Memos transcript")
    args = ap.parse_args()

    if not args.audio.is_file():
        ap.error(f"no such file: {args.audio}")
    names = dict(p.split("=", 1) for p in args.map.split(",") if "=" in p)
    t0 = time.time()

    with tempfile.TemporaryDirectory(prefix="diarize-lite-") as tmp:
        wav = to_wav16k(args.audio, Path(tmp))  # the original is only ever read

        words = None if args.no_apple_transcript else voice_memos_transcript(args.audio)
        if words:
            source = "Apple Voice Memos on-device transcript"
        else:
            log(f"transcribing with {args.whisper_model} (first run downloads it)")
            words = whisper_transcript(wav, args.prompt, args.whisper_model)
            source = args.whisper_model
        log(f"transcript: {len(words)} words from {source} ({time.time() - t0:.0f}s)")

        t1 = time.time()
        engine = args.engine
        if engine in ("auto", "pyannote"):
            try:
                turns = diarize_pyannote(wav, args.speakers)
                engine = "pyannote"
            except Exception as exc:  # noqa: BLE001 - fall back on any failure to load or run it
                if args.engine == "pyannote":
                    raise
                log(f"pyannote unavailable ({type(exc).__name__}); using the local ECAPA fallback")
                engine = "ecapa"
        if engine == "ecapa":
            turns = diarize_ecapa(wav, args.speakers)
        n_spk = len({t.speaker for t in turns})
        log(f"diarization: {len(turns)} turns, {n_spk} speakers via {engine} ({time.time() - t1:.0f}s)")

    blocks = render(assign(words, turns), names)
    lines = [f"# Transcript: {args.audio.name}", "",
             f"_Transcript: {source}. Diarization: {engine}. {n_spk} speakers._", ""]
    lines += [f"**[{mmss(b['start'])}] {b['speaker']}:** {b['text']}\n" for b in blocks]
    text = "\n".join(lines)
    if args.out:
        args.out.write_text(text)
        log(f"wrote {args.out}")
    else:
        print(text)
    if args.json:
        args.json.write_text(json.dumps(blocks, indent=2))
    log(f"done in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
