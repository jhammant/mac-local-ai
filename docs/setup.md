# Setup

## LM Studio

LM Studio is the model server I use for everything. It runs GGUF models through llama.cpp
and MLX models through Apple's MLX, has a decent app for browsing and trying models, and
serves an OpenAI-compatible API on `localhost:1234`.

```bash
brew install --cask lm-studio
open -a "LM Studio"                     # once, so it sets itself up
~/.lmstudio/bin/lms bootstrap           # adds `lms` to your PATH (new shells)
lms server start
```

The `lms` commands you'll use all the time:

| Command | What it does |
|---|---|
| `lms ls` | models on disk |
| `lms ps` | models loaded in memory, and how big they are. **Run this first when the Mac feels slow.** |
| `lms load <key> -c 32768 --ttl 3600 -y` | load with a 32k context, unload after an idle hour, no interactive prompts |
| `lms unload --all` | free the memory |
| `lms get <name>` | search for and download a model |
| `lms load <key> --estimate-only` | how much memory a load would take, without loading |

## Memory: the only budget that matters

Apple Silicon shares one pool of memory between the CPU and GPU, which is why a laptop can
run a 60 GB model at all. But the GPU may only use part of it, and the rest of your day
needs some too.

- **The GPU ceiling.** macOS lets the GPU wire roughly two-thirds to three-quarters of
  memory by default. `scripts/mac-check.sh` reads the real figure from Metal (107.5 GB of
  128 on mine).
- **The practical budget.** On a Mac you're also working on, plan on about 60-65% of memory
  for model weights plus context. I run with 84 GB of 128.
- **Raising the ceiling.** `sudo sysctl iogpu.wired_limit_mb=<MB>` lets the GPU wire more,
  until the next reboot. Only do it for one specific big model and leave headroom: a model
  plus its context that doesn't fit under the ceiling still loads, but it ran about 3x
  slower for me (a 91 GB model).
- **Swap is the warning light.** `sysctl vm.swapusage`. If swap climbs into tens of GB, a
  model too big for what else is running is the usual cause: `lms ps`, then `lms unload`.

## Context length

LM Studio's global default context is small (8k when I set this up), and anything agentic
needs more: an agent's system prompt plus tool definitions alone can be bigger than 8k.

- Set a per-model default in LM Studio (My Models, then the model's settings). Models that
  load on demand, when an API request names them, use it.
- Or pass `-c` when you load: 32k for chat and batch, 64k for coding agents.
- **Don't load at the model's advertised maximum.** A 1M-token context needs more memory
  for its cache than the weights take, and nothing warns you first.

## Idle unloads, and who keeps a model awake

`--ttl 3600` unloads a model after an hour with no requests. Watch out for anything that
"uses whatever model is loaded": every call it makes resets the idle timer. Two small
helpers of mine did that, and a 78 GB model stayed loaded four hours past its TTL. It had
gone entirely to swap, so it didn't even show up as using memory.

## Ollama, llama.cpp and MLX (optional)

You don't need these to start, but they're all good:

```bash
brew install ollama && ollama serve           # :11434, OpenAI-compatible under /v1
brew install llama.cpp                        # llama-server, for running a GGUF by hand
uv tool install mlx-lm                        # mlx_lm.generate, mlx_lm.server: Apple's own engine
```

local-llm talks to LM Studio and Ollama, and works out which ones are running. MLX is
often faster than llama.cpp for the same model on a Mac. Not every architecture has been
ported to it yet, so try the smallest version of a model before downloading a big one.

## Disk

Models are 5-80 GB each, and they pile up. I had 928 GB of models before I removed
duplicates (608 GB after). Keep 100 GB or more free: Time Machine needs room for local
snapshots and fails quietly without it.

- LM Studio keeps its models in `~/.lmstudio/models`.
- Python tools (Whisper, pyannote, MLX) cache theirs in `~/.cache/huggingface/hub`.
