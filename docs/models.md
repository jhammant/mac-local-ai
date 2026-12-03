# Models

## What I keep, and what each is for

All in LM Studio unless it says otherwise, sizes at the quantisation I run (mostly 4-bit).

| Model (LM Studio key) | Size | What I use it for |
|---|---|---|
| `thinkingmachines/inkling-2-mini` | 18 GB | Default local coding agent. A 26B mixture-of-experts with 3.4B active per token. Needs LM Studio's llama.cpp runtime 2.80.1 or later. |
| `qwen/qwen3.8-27b` | 16 GB | General workhorse: summaries, extraction, classification, and it reads images. |
| `qwen/qwen3.5-35b-a3b` | 22 GB | Mixture-of-experts: quick to answer for its size. |
| `google/gemma-4-26b-a4b` | 18 GB | A second opinion from a different family. |
| `openai/gpt-oss-120b` | 63 GB | The biggest model I load in a normal day. |
| `mistral-medium-3.5-128b` | 78 GB | Mostly a cautionary tale (see [gotchas](gotchas.md)): it takes the whole machine. |
| `text-embedding-nomic-embed-text-v1.5` | 0.08 GB | Embeddings for search. |
| Whisper large-v3 turbo (MLX) | 1.5 GB | Transcription ([audio](audio.md)). |
| pyannote community-1, ECAPA | ~0.1 GB | Speaker diarization ([audio](audio.md)). |
| Qwen3-TTS 1.7B VoiceDesign (MLX) | 4.2 GB | Speech from a written voice description ([audio](audio.md)). |

New open models arrive every few weeks, so treat the names as a snapshot. The shape of the
list lasts longer: one fast coder, one general model that reads images, one big model for
when it matters, plus small audio and embedding models.

**Mixture-of-experts (MoE)** models such as `35b-a3b` hold 35B parameters in memory but use
about 3B per token. You pay memory for the whole model and get the speed of a small one.
On a Mac, where memory is plentiful and bandwidth is the limit, they're usually the best deal.

## What fits, by memory

Budget is about 62% of memory, leaving room for macOS and your apps. Run
`scripts/mac-check.sh` for your own numbers.

| Mac memory | Model budget | What I'd run |
|---|---|---|
| 16 GB | ~10 GB | 4B-8B models for tagging, extraction and quick questions. Whisper and speech run fine. Not a coding agent. |
| 24 GB | ~15 GB | 8B-14B models. A 27B (16 GB) is too tight next to a browser and an IDE. |
| 32 GB | ~20 GB | One of Qwen3.8 27B or Inkling 2 Mini with a modest context. Quit the heavy apps. |
| 48 GB | ~30 GB | Inkling 2 Mini or Qwen3.5 35B-A3B with a 64k context, and Whisper alongside. The comfortable start. |
| 64 GB | ~40 GB | Two mid-size models at once, or one 36 GB MoE. |
| 96-128 GB | 60-80 GB | gpt-oss-120b (63 GB), 80B MoE coders (45 GB), or a big batch model plus a coder. |

## Measured speed

M5 Max 128 GB, LM Studio, from [local-llm's benchmarks](https://github.com/jhammant/local-llm-skill/blob/main/BENCHMARKS.md):

| Model | Size | One request | Four at once (total) | Load time |
|---|---|---|---|---|
| Qwen3 Coder Next (80B-A3B, 4-bit) | 44.9 GB | 59.0 tok/s | 86.8 tok/s | 19 s |
| Laguna S 2.1 (118B MoE, Q4_K_M) | 68.3 GB | 57.5 tok/s | 67.7 tok/s | 28 s |

- **Concurrency scales badly.** Four parallel slots bought 1.2-1.5x, not 4x: Apple Silicon
  runs out of memory bandwidth before compute. Never estimate throughput as one-stream
  speed times slots.
- **Reading the prompt (prefill) is much faster than writing.** 388 tok/s read vs 56 tok/s
  written on Laguna; 204 vs 20 on Inkling. Long prompts with short answers are cheap,
  long answers are slow.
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
returns nothing while still generating 512 tokens. When you do leave thinking on, some
models put everything in `reasoning_content` and leave `content` empty, so read both.

Thinking off with constrained output plus one corrective retry ("answer with one of these
labels") matched thinking-on coverage on a hard classification set, 112x faster.

## Structured output

LM Studio enforces `response_format` with a JSON schema: the model can't produce anything
that doesn't match. Some hosted APIs I fall back to accept the same field and ignore it.
If your code can fall back to a hosted model, put the schema in the prompt as well.

## Vision

Qwen3.8 27B and the smaller Qwen3-VL models read photos and scans well. One trap cost me
most of an evening: **iPhone photos are often stored sideways** with an EXIF rotation tag,
and models are given the raw pixels. Rotate first (`PIL.ImageOps.exif_transpose`). A local
8B vision model went from 43% to 96% accuracy reading handwritten sheets on that change alone.

Every model I tried (local and hosted) occasionally read the line below, or invented a
plausible answer. For anything that matters, read twice and compare.

## Downloading

- Before downloading a 60 GB model, try the smallest version of the same family. MLX, for
  example, couldn't run one new architecture at all, at any size.
- `lms get <bare-repo-id>` can exit successfully without downloading anything when the
  name isn't in LM Studio's catalogue. Use the full Hugging Face URL, and check with `lms ls`.
