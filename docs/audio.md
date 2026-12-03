# Audio: transcription, who said what, and speech

Audio is where local makes most sense. Calls and voice notes are about the most private
data you have, and the models are small enough to run beside everything else.

## Who said what: `scripts/diarize-lite.py`

```bash
scripts/diarize-lite.py call.m4a -o call.md
scripts/diarize-lite.py call.m4a -o call.md --speakers 3 \
  --prompt "Priya, Okonkwo, Kubernetes" --map "SPEAKER_00=Alice,SPEAKER_01=Priya"
```

It's a `uv` script, so the first run installs its own pinned dependencies (PyTorch is the
big one) and downloads the models. Output looks like:

```text
**[00:03] SPEAKER_01:** It did. Yesterday afternoon. I have been trying to work out which local models to run on it.
**[00:09] SPEAKER_00:** Start with one mid-sized model in LM Studio and give it a sensible context length.
```

### How it works

```mermaid
flowchart LR
  A[recording] --> B{Voice Memos<br/>transcript inside?}
  B -->|yes: free| W[timed words]
  B -->|no| X[Whisper large-v3 turbo<br/>MLX, on the GPU] --> W
  A --> C{pyannote<br/>available?}
  C -->|yes| D[pyannote community-1]
  C -->|no| E[ECAPA embeddings<br/>+ clustering]
  D --> T[speaker turns]
  E --> T
  W --> M[each word to the turn<br/>it overlaps most]
  T --> M --> O[transcript with speakers]
```

1. **Apple may already have transcribed it.** Voice Memos on recent macOS and iOS
   transcribes on the device and stores the result inside the m4a, in a `tsrp` atom, as
   JSON with timings. Reading it takes a second and needs no model. The files live in
   `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/` (your terminal
   may need Full Disk Access to read them). Apple's transcript has no speaker labels, so
   diarization still runs.
2. **Otherwise Whisper**, through mlx-whisper on the GPU. `--prompt` takes names and jargon
   you expect to hear: Whisper's `initial_prompt` biases it towards them. It matters. Whisper
   once turned a colleague's surname into a different, real person's name, and a meeting brief
   nearly got built about the wrong person.
3. **Diarization** splits the audio into speaker turns. pyannote's community-1 model is the
   good one. Without it, the script falls back to ECAPA speaker embeddings over 1.5 s windows,
   clustered, which needs no account at all.
4. **Alignment** gives each word to the turn it overlaps most. Whisper often stretches a turn's
   first word back into the silence before it, so the obvious rule ("whose turn was it at the
   word's midpoint?") hands it to the previous speaker. The test checks for this.

### pyannote setup (free, two minutes)

pyannote's model is free but gated: you have to accept its terms.

1. Make a Hugging Face account and accept the terms on
   [pyannote/speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1).
2. `uvx --from huggingface_hub hf auth login`, and paste a read token.

After the first download it runs offline. Without the login the script says so and uses
the fallback.

### Measured

M5 Max, a real 10.6-minute two-person call:

| Transcript | Diarization | Total |
|---|---|---|
| Voice Memos' own (1 s) | pyannote | 65 s (124 s with the Mac busy) |
| Whisper turbo (35-56 s) | pyannote | 116 s |
| Whisper turbo | ECAPA fallback | 108-188 s |

The fallback agreed with pyannote on 87% of that call. It was 0% with average-linkage
clustering, which put every window into one speaker; Ward linkage fixed it. Use pyannote
for anything that matters: it also handles overlapping speech, which the fallback can't.

### Making it better over time

My full version, which files calls into my notes, adds a few things worth copying:

- **Voiceprints.** Average each speaker's embeddings into one vector, store it under their
  name, and match new calls against them by cosine similarity. Regulars get named
  automatically. Store embeddings only, never audio clips.
- **Two channels.** If your recorder can put your microphone on the left channel and the
  call on the right, diarize each side separately. Everything on the mic is you.
- **Give the memory back.** PyTorch keeps freed GPU memory in its own cache. Processing
  several calls in one process stacked up 34 GB once; `torch.mps.empty_cache()` after each
  one fixed it.
- **Check names, don't fix them.** After the transcript exists, look up name-shaped phrases
  against your contacts and note "heard as X, probably Y". Silently rewriting a name is the
  same mistake in the other direction.

## Speech: `scripts/speak.py`

macOS `say` sounds robotic. Qwen3-TTS VoiceDesign, run through mlx-audio, takes a plain
English description of the voice you want:

```bash
scripts/speak.py "Your build finished." -o done.m4a
scripts/speak.py "Welcome back." --voice "A warm, calm British woman in her fifties, unhurried" --play
```

The first run downloads 4.2 GB. Each run of the script loads the model, so a line takes
15-20 s; in a long-running process that keeps the model loaded, a line takes 3-4 s. I use it for demo voiceovers, game
characters and notification lines. `tests/test_speak.sh` round-trips its output through Whisper and checks the sentence comes
back.
