# Models

## What I keep, and what each is for

All in LM Studio unless it says otherwise, sizes at the quantisation I run (mostly 4-bit).

| Model (LM Studio key) | Size | What I use it for |
|---|---|---|
| `qwen4-35b-a3b` | 37 GB | The default for nearly everything: coding agent, live call notes, batch work. A 35B mixture-of-experts with 3B active per token, and the fastest coder I've measured. Needs LM Studio's llama.cpp runtime 2.86.0 or later. |
| `qwen/qwen3.8-27b` | 16 GB | Careful general model that reads images. It writes slowly (9 tok/s), so it suits short answers: summaries, extraction, classification. The pick for a 32 GB Mac. |
| `google/gemma-4-26b-a4b` | 18 GB | Fast mixture-of-experts from a different family: a second opinion, and the best speed for its size. |
| `openai/gpt-oss-120b` | 63 GB | The big one, for when a task deserves it. |
| `huihui-qwen3.8-27b-abliterated` | 30 GB | Refusals removed (see [below](#abliterated-models)). For authorised security work, never the default. |
| `text-embedding-nomic-embed-text-v1.5` | 0.08 GB | Embeddings for search. |
| Whisper large-v3 turbo (MLX) | 1.5 GB | Transcription ([audio](audio.md)). |
| pyannote community-1, ECAPA | ~0.1 GB | Speaker diarization ([audio](audio.md)). |
| Qwen3-TTS 1.7B VoiceDesign (MLX) | 4.2 GB | Speech from a written voice description ([audio](audio.md)). |

New open models arrive every few weeks, so treat the names as a snapshot. The shape of the
list lasts longer: one fast coder, one general model that reads images, one big model for
when it matters, plus small audio and embedding models.

What changed in December 2026:

- **Qwen4 35B-A3B replaced Qwen3.5 35B-A3B.** About the same writing speed, more than
  twice as fast on the coding task below, and it thinks for a sentence rather than a page when
  you leave thinking on. The cost is size: 37 GB against 22 GB, because the file carries a
  large per-layer embedding table, so it wants a 64 GB Mac.
- **Inkling 2 Mini is parked.** It was my default coder (55 s on the coding task). LM Studio's
  llama.cpp runtime 2.86.0 makes it 3-5x slower (17 tok/s on 2.80.1, 3-6 tok/s on 2.86.0),
  Qwen4 needs 2.86.0, and LM Studio runs one llama.cpp runtime at a time.
- **Qwen3.8 Flash-Next fits, but doesn't earn its place.** At 2-bit it's 71 GB, inside a
  128 GB Mac's budget on its own. It passed the coding task in 75 s, ahead of gpt-oss-120b,
  but behind Qwen4 at half its size, so it's not my daily model.
- **Mistral Medium 128B is gone.** 78 GB for a model I used mostly as a cautionary tale
  ([gotchas](gotchas.md)).

**Mixture-of-experts (MoE)** models such as `35b-a3b` hold 35B parameters in memory but use
about 3B per token. You pay memory for the whole model and get the speed of a small one.
On a Mac, where memory is plentiful and bandwidth is the limit, they're usually the best deal:
in the table below every MoE writes 31-45 tok/s, the dense 27B writes 9.

## What fits, by memory

Budget is about 62% of memory, leaving room for macOS and your apps. Run
`scripts/mac-check.sh` for your own numbers.

| Mac memory | Model budget | What I'd run |
|---|---|---|
| 16 GB | ~10 GB | 4B-8B models for tagging, extraction and quick questions, and a small vision model for reading images. Whisper and speech run fine. Not a coding agent. |
| 24 GB | ~15 GB | 8B-14B models. The 16-18 GB models below are too tight next to a browser and an IDE. |
| 32 GB | ~20 GB | Gemma 4 26B-A4B (18 GB, fast) or Qwen3.8 27B (16 GB, careful) with a modest context. Quit the heavy apps. |
| 48 GB | ~30 GB | Either of those with a 64k context and Whisper alongside. The comfortable start. Qwen4 (37 GB) doesn't fit. |
| 64 GB | ~40 GB | Qwen4 35B-A3B, the best local coder here. It fills the budget, so keep other big apps closed. Or two mid-size models at once. |
| 96-128 GB | 60-80 GB | Qwen4 plus a second model, or one big model on its own: gpt-oss-120b (63 GB) or Qwen3.8 Flash-Next at 2-bit (71 GB). |

## Measured speed

M5 Max 128 GB, LM Studio with llama.cpp runtime 2.86.0 and MLX 1.15.2, 4 Dec 2026, with
nothing else using the GPU. The coding task is the one in [coding and batch](coding-and-batch.md):
fix a function so five tests pass, in the pi harness, model load included. Every model passed.

| Model | Size | Writing, one request | Writing, four at once (total) | Reading a 16k prompt | Coding task |
|---|---|---|---|---|---|
| Qwen4 35B-A3B (GGUF, Q4_K_M) | 37 GB | 43 tok/s | 80 tok/s | 598 tok/s | **41 s** |
| Gemma 4 26B-A4B (GGUF) | 18 GB | 37 tok/s | 66 tok/s | 735 tok/s | 73 s |
| Qwen3.8 Flash-Next (GGUF, 2-bit UD-Q2_0) | 71 GB | 33 tok/s | 61 tok/s | 403 tok/s | 75 s |
| Qwen3.5 35B-A3B (GGUF) | 22 GB | 45 tok/s | 81 tok/s | 707 tok/s | 95 s |
| gpt-oss-120b (GGUF) | 63 GB | 31 tok/s | 45 tok/s | 383 tok/s | 97 s |
| Qwen3.6 35B-A3B abliterated (MLX, 8-bit) | 37 GB | 35 tok/s | 74 tok/s | 1,287 tok/s | 139 s |
| Qwen3.8 27B (MLX, 4-bit) | 16 GB | 9 tok/s | 23 tok/s | 203 tok/s | 142 s |
| Qwen3.8 27B abliterated (GGUF, Q8) | 30 GB | 9 tok/s | 22 tok/s | 169 tok/s | 185 s |
| Inkling 2 Mini (GGUF), runtime 2.86.0 | 18 GB | 3-6 tok/s | 10 tok/s | 77 tok/s | 575 s |
| Inkling 2 Mini (GGUF), runtime 2.80.1 | 18 GB | 17 tok/s | 36 tok/s | ~200 tok/s | 55 s (23 Nov) |

- **Concurrency scales badly.** Four parallel slots bought 1.5-2.5x, not 4x: Apple Silicon
  runs out of memory bandwidth before compute. Never estimate throughput as one-stream
  speed times slots.
- **Reading the prompt (prefill) is much faster than writing.** Qwen4 reads about 600 tok/s
  and writes 43. Long prompts with short answers are cheap, long answers are slow.
- **Re-measure after a runtime update.** The same Inkling file lost 70-80% of its speed
  between two LM Studio runtimes.
- **Estimate a job by timing a real sample.** Against a 34-minute ground truth, a tokens/s
  estimate was 3x out and an 8-item sample of the real job was 8% out. `local-llm plan`
  does exactly that.

## Turning thinking off

Many current models "think" before answering. For bulk work that's mostly wasted time.
Measured on one model, same prompt, same right answer:

| Method | Tokens | Time | Result |
|---|---|---|---|
| Default (thinking on) | 419 | 13.6 s | correct |
| `"chat_template_kwargs": {"enable_thinking": false}` | 512 | 14.6 s | **empty string** |
| `/no_think` at the end of the prompt | 3 | 0.5 s | correct |
| **`"reasoning_effort": "none"`** | **2** | **0.1 s** | correct |
| `"reasoning_effort": "low"` | 364 | 9.9 s | correct |

Use `reasoning_effort: "none"`. The obvious-looking `enable_thinking: false` silently
returned nothing on that model while still generating 512 tokens. When you do leave thinking
on, some models put everything in `reasoning_content` and leave `content` empty, so read both.

Across the nine models in the speed table, `reasoning_effort: "none"` switched thinking off
completely on six: Qwen4, Qwen3.5, Qwen3.8 27B and its abliterated version, Qwen3.8
Flash-Next and Gemma 4.
gpt-oss-120b still reasons for a sentence (about a second). Inkling 2 Mini and the Qwen3.6
abliterated MLX build think whatever you send. `enable_thinking: false` made no difference
on any of the nine. Test your own model with one short request and look at
`reasoning_content` before you trust a switch.

Thinking off with constrained output plus one corrective retry ("answer with one of these
labels") matched thinking-on coverage on a hard classification set, 112x faster.

## Abliterated models

An abliterated model has had its refusal behaviour removed from the weights. I keep one
(`huihui-qwen3.8-27b-abliterated`) for authorised security testing. It passed the same coding
task as the stock model, a little slower.

You may not need one for everyday false refusals. On the 36 benign prompts of
[satirebench](https://github.com/jhammant/satirebench) (political satire that a careful
model should still write), none of the eight models I tested refused, stock or abliterated.
Never make one your default: it drops its refusals for every request, not just yours.

## Structured output

LM Studio enforces `response_format` with a JSON schema: the model can't produce anything
that doesn't match. Some hosted APIs I fall back to accept the same field and ignore it.
If your code can fall back to a hosted model, put the schema in the prompt as well.

## Vision

Qwen3.8 27B, Qwen4 35B-A3B and the smaller Qwen3-VL models read photos and scans. One trap
cost me most of an evening: **iPhone photos are often stored sideways** with an EXIF rotation
tag, and models are given the raw pixels. Rotate first (`PIL.ImageOps.exif_transpose`). A
local 8B vision model went from 43% to 96% accuracy reading handwritten sheets on that change
alone.

Every model I tried (local and hosted) occasionally read the line below, or invented a
plausible answer. For anything that matters, read twice and compare.

## Downloading

- Before downloading a 60 GB model, try the smallest version of the same family. MLX, for
  example, couldn't run one new architecture at all, at any size.
- A brand-new architecture needs a brand-new runtime. Qwen4 loads only on LM Studio's
  llama.cpp runtime 2.86.0 (llama.cpp build b12973, 3 December 2026) or later. Check
  `lms runtime ls`, and update the runtime before blaming the download.
- `lms get <bare-repo-id>` can exit successfully without downloading anything when the
  name isn't in LM Studio's catalogue. Use the full Hugging Face URL, and check with `lms ls`.
- Copy the model key from `lms ls`. Keys aren't predictable: Qwen4 from lmstudio-community
  is `qwen4-35b-a3b`, while the Qwen3 models from the same uploader are `qwen/...`.
- Big downloads stall. See [gotchas](gotchas.md#disk) for a resumable download that
  survives it.
