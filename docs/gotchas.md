# Gotchas

Everything that bit me, roughly in order of how much time it cost.

## Memory

- **A big model loaded by a background job.** A scheduled job asked LM Studio for a 78 GB
  model every hour. LM Studio loaded it on demand, the Mac swapped 29 GB, free disk dropped
  by nearly 40 GB (swap plus a temporary prompt cache), Time Machine failed for lack of
  snapshot space, and the CPU ran hot. Fix: scheduled jobs use a hosted model first and local
  last, and big models only load when a person asks for them.
- **"Use whatever's loaded" keeps a model awake.** Two small helpers sent their requests to
  whichever model happened to be loaded. That reset its idle timer, so a 78 GB model stayed
  loaded four hours past its TTL. It had gone entirely to swap, so its process showed almost
  no memory. Check `lms ps`, not Activity Monitor.
- **Context costs memory too.** A 1M-token context costs more memory than the weights do.
  Load at the context you need (32k-64k), not the model's maximum.
- **Over the GPU ceiling, it still loads, just slowly.** About 3x slower for me. Pick a
  smaller model, or raise `iogpu.wired_limit_mb` for that one job.
- **PyTorch hoards GPU memory.** Call `torch.mps.empty_cache()` between jobs in long-running
  Python processes (see [audio](audio.md)).

## Speed

- **The system prompt decides agent speed.** Reading the prompt is the slow part on a Mac,
  and agents re-read it every turn. 55 s with pi vs 285 s with opencode, same task and same
  model ([coding](coding-and-batch.md)).
- **A runtime update can make a model 3-5x slower.** LM Studio's llama.cpp runtime 2.86.0
  took Inkling 2 Mini from 17 tok/s to 3-6. It's also the first runtime that runs Qwen4, and
  LM Studio runs one llama.cpp runtime at a time. Re-measure after an update; older runtimes
  stay installed (`lms runtime ls`, `lms runtime select`).
- **Don't benchmark while something else is using the GPU.** A speaker-diarization job in
  the background made a model read prompts at 10 tok/s instead of 200. It went idle between
  stages, so a quick check said the GPU was free. Watch
  `ioreg -r -d 1 -c IOAccelerator | grep "Device Utilization"` for a full minute first.
- **MCP tools are prompt too.** My connected MCP servers added about 18k tokens to every
  Claude Code prompt. On a local model, connect only the ones the job needs.
- **Parallel slots don't multiply speed.** Four slots gave 1.2-1.5x, not 4x.
- **Don't estimate from tokens/s.** Time a sample of the real job (`local-llm plan`).

## Thinking models

- `enable_thinking: false` returned an empty string and still generated 512 tokens, and
  through LM Studio it made no difference on any of eight models. Use
  `reasoning_effort: "none"`, and check `reasoning_content` once: three of the eight think
  anyway ([models](models.md#turning-thinking-off)).
- With thinking on, some models leave `content` empty and put everything in
  `reasoning_content`. Read both.

## LM Studio

- **The default context was 8k**, smaller than an agent's system prompt. Set a per-model
  default, or pass `-c` when loading.
- **`lms load <ambiguous name>` opens an interactive picker** and hangs forever in a script.
  Use the exact key and `-y`.
- **`lms get <name>` can succeed without downloading anything.** Check `lms ls`.
- **A model one folder too deep is invisible.** LM Studio reads `models/<publisher>/<repo>/`.
  A split download that kept the repo's own `UD-Q2_0/` subfolder never appeared in `lms ls`
  until the files moved up a level.
- **Model keys aren't predictable.** Qwen4 from lmstudio-community is `qwen4-35b-a3b`; the
  Qwen3 models from the same uploader are `qwen/...`. Copy the key from `lms ls`.
- **Loading the same model twice costs its memory twice.** `lms load` with a different
  context or slot count makes a second copy. Load once, and point every tool at that key.
- **Structured output is enforced locally, not always remotely.** If your code can fall back
  to a hosted API, put the JSON schema in the prompt too.
- **It reports no tool-calling support for some models that call tools fine**
  (Inkling 2 Mini). Test it before you believe either answer.

## Command-line tools in scripts

- **`opencode run` and `codex exec` wait for stdin** when run from a script or in the
  background. Add `< /dev/null`.
- **macOS has its own `route`** (`/sbin/route`). Put `~/.local/bin` first in your PATH.
- **A shell function can hide a binary.** `pi` was a ping alias in my zsh. Scripts got the
  real one, my terminal didn't.

## Vision and audio

- **iPhone photos are often stored sideways** with an EXIF rotation tag. Rotate before
  sending to a vision model: 43% to 96% accuracy on one job.
- **Average-linkage clustering of speaker embeddings put a whole two-person call into one
  speaker.** Ward linkage got 87% agreement with pyannote on the same call.
- **Whisper stretches a turn's first word back into the silence before it**, so it lands on
  the previous speaker unless you assign by overlap.
- **Whisper repeats itself through silence.** `condition_on_previous_text=False` stops most
  of it.

## Disk

- **Duplicates pile up.** Downloading the same model as GGUF and MLX, or at two
  quantisations, took me to 928 GB. After removing duplicates it was 608 GB.
- **Keep 100 GB free.** Time Machine needs room for local snapshots and fails quietly.
- **Deleting a model doesn't free the space straight away.** Time Machine's local snapshots
  still hold the files until macOS expires them, usually within a day.
- **Big downloads stall without an error.** `hf download` sat at 14 GB of 36 for 25 minutes.
  `curl` resumes and gives up on a stalled connection, so a loop around it finishes:
  ```bash
  until curl -L --fail -C - --speed-limit 100000 --speed-time 120 -o model.gguf.part \
      "https://huggingface.co/<repo>/resolve/main/<file>.gguf"; do sleep 10; done
  shasum -a 256 model.gguf.part   # compare with the SHA-256 on the file's Hugging Face page
  mv model.gguf.part model.gguf
  ```
