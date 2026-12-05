# Local AI on an Apple Silicon Mac

How I run local models on my Mac every day: what runs locally and what doesn't, the tools
that decide where each job goes, and the traps that each cost me an evening. I wrote it for
a friend who has just got a new M5 Mac, but it applies to any Apple Silicon Mac.

My machine is an M5 Max with 128 GB. Every number here was measured on it unless it says
otherwise. Smaller Macs run the same stack with smaller models, and
[`scripts/mac-check.sh`](scripts/mac-check.sh) tells you what fits on yours.

## The rules I've ended up with

1. **Local is for volume and the cheap tail, not the hard middle.** A local 27B model is a
   poor substitute for a frontier model on one hard task, and an excellent substitute for
   running one easy prompt four thousand times. Hard, one-off work goes to Claude or Codex.
   Bulk, private and offline work stays on the Mac.
2. **Memory is the budget, not money.** Local has no quota and no bill. What runs out is
   unified memory, and it's shared with everything else you have open.
3. **On a Mac, reading the prompt is the slow part.** Models read prompts at roughly
   200-1,300 tokens/s and write at 9-45. A short system prompt matters as much as which
   model you pick: the same coding task on the same model took 55 s in one agent harness and
   285 s in another.
4. **Private stays on the machine.** Call recordings, voice notes, anything personal:
   transcription, speaker diarization and speech all run locally. This is where local
   earns its keep.
5. **Background jobs don't get to load big models.** A scheduled job of mine loaded a 78 GB
   model every hour. The Mac swapped 29 GB, the disk filled up and Time Machine stopped.
   Scheduled jobs now try a hosted model first and use local only as the last resort.

## Start here (about 30 minutes)

```bash
git clone https://github.com/jhammant/mac-local-ai && cd mac-local-ai
scripts/mac-check.sh                        # what fits on this Mac, what's installed, what's loaded

brew install --cask lm-studio && brew install uv   # open LM Studio once, then:
~/.lmstudio/bin/lms bootstrap               # puts `lms` on your PATH
```

Download one model from LM Studio's Discover tab ([docs/models.md](docs/models.md) has
what to pick for your memory), then:

```bash
lms server start
lms load <model-key> -c 32768 --ttl 3600 -y # 32k context, unload after an idle hour
lms ps                                      # what is loaded, and how big

curl -s localhost:1234/v1/chat/completions -H 'Content-Type: application/json' -d '{
  "model": "<model-key>",
  "messages": [{"role": "user", "content": "Say hello in five words."}],
  "reasoning_effort": "none"
}' | jq -r '.choices[0].message.content'
```

Anything that speaks the OpenAI API can now use `http://localhost:1234/v1`. Then try the
two scripts in this repo:

```bash
scripts/diarize-lite.py ~/Downloads/call.m4a -o call.md   # who said what, all local
scripts/speak.py "Your build finished." --play            # a natural voice, generated locally
```

## What runs where

```mermaid
flowchart TD
  T[A task] --> R{route}
  R -->|hard, needs judgement| F[Frontier model: Claude Code, Codex]
  R -->|hundreds of easy items| B[local-llm batch → LM Studio]
  R -->|private data| P[local only, never a hosted API]
  R -->|delay-tolerant, nothing private| FREE[free-llm: hosted free tiers]
  R -->|too big for the Mac| G[rented GPU by the hour]
  A[call recording] --> D[diarize: Whisper + speaker embeddings, on the Mac]
  D --> S[transcript with names]
```

## The toolkit

| Job | Tool | Where |
|---|---|---|
| Run models | **LM Studio** (llama.cpp and MLX engines, OpenAI-compatible server on :1234). Ollama works too. | [lmstudio.ai](https://lmstudio.ai) |
| Batch jobs, one-shots, a local coding agent | **local-llm**: picks a model that fits memory, evicts what it must, resumes batches, constrains output | [jhammant/local-llm-skill](https://github.com/jhammant/local-llm-skill) |
| Decide where each task runs | **route**: task shape, live quota and data sensitivity, and it learns from how each result turned out | [jhammant/route-skill](https://github.com/jhammant/route-skill) |
| Hosted free tiers | **free-llm**: pools several free tiers behind one endpoint, never exceeds a published limit | [jhammant/free-llm-skill](https://github.com/jhammant/free-llm-skill) |
| How much Claude quota is left | **quotamax**: live limits, burn-rate forecast, advice for agents | [jhammant/quotamax](https://github.com/jhammant/quotamax) |
| Bigger than the Mac | **AIonDemandCluster**: rent a GPU by the hour, serve any open model | [jhammant/AIonDemandCluster](https://github.com/jhammant/AIonDemandCluster) |
| Coding agent on a local model | **pi** (fastest here) or **opencode** | [docs/coding-and-batch.md](docs/coding-and-batch.md) |
| Claude Code with a local model as the brain | **Claude Code Router** | [docs/coding-and-batch.md](docs/coding-and-batch.md) |
| Who said what in a recording | [`scripts/diarize-lite.py`](scripts/diarize-lite.py): Whisper + pyannote, or a no-account fallback | [docs/audio.md](docs/audio.md) |
| Speech | [`scripts/speak.py`](scripts/speak.py): Qwen3-TTS, voice described in plain English | [docs/audio.md](docs/audio.md) |

local-llm, route and free-llm are also Claude Code skills: link each repo's `skill` folder
into `~/.claude/skills/` and Claude can hand work to them itself.

## The guide

1. [Setup](docs/setup.md): LM Studio, the memory ceiling, context length, idle unloads, Ollama and MLX
2. [Models](docs/models.md): what I keep loaded and why, what fits by memory size, thinking control, vision
3. [Coding and batch](docs/coding-and-batch.md): local-llm, agent harnesses, Claude Code on a local model
4. [Routing](docs/routing.md): deciding where work runs across Claude, Codex, local, free tiers and rented GPUs
5. [Audio](docs/audio.md): transcription, diarization, voiceprints and local speech
6. [Gotchas](docs/gotchas.md): everything that bit me, in one list

## Tests

```bash
tests/test_diarize_lite.py                    # synthetic two-voice conversation, local fallback
tests/test_diarize_lite.py --engine pyannote  # same, with pyannote (needs Hugging Face access)
tests/test_speak.sh                           # generate speech, transcribe it back, compare
```

The diarize test builds a conversation with two macOS system voices, so it needs no recordings.

## Licence

MIT. See [LICENSE](LICENSE).
