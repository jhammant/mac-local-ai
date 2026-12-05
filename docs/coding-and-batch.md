# Coding and batch

## local-llm: batch work, one-shots, a local agent

[local-llm](https://github.com/jhammant/local-llm-skill) turns LM Studio (or Ollama) into a
batch worker that looks after memory for you. Node 18+, no dependencies.

```bash
git clone https://github.com/jhammant/local-llm-skill && cd local-llm-skill && npm link
ln -s "$PWD/skill" ~/.claude/skills/local-llm      # optional: lets Claude Code use it

local-llm budget              # memory ceiling, what's loaded, what's free
local-llm models --fit        # what's on disk, and what can load right now
local-llm ask "Summarise this in one line: ..."
```

**Batch** is the main event: hundreds or thousands of similar items, each a small judgement.

```bash
local-llm plan  items.jsonl --template classify.md                 # times a real sample first
local-llm batch items.jsonl --template classify.md --out out.jsonl \
  --allow feature,bugfix,refactor,docs,test,infra,release
```

- One JSON object per line in, `{{field}}` placeholders in the template.
- Results are written as it goes, and re-running the same `--out` resumes where it stopped.
  An overnight run survives a crash, a sleep or a power cut.
- `--allow` constrains the answer to your labels and re-asks when the model drifts. That
  re-ask is what makes thinking-off fast *and* accurate.
- Admission control picks a model that fits the memory budget and unloads the least
  recently used ones to make room. `local-llm pin <model>` protects one you're using.

On my Mac it classified 3,803 git commits into seven labels with nothing failing.

## Coding agents on a local model

`local-llm agent` runs a real coding harness against a local model, on a fresh branch,
with a time limit, and never commits:

```bash
local-llm agent --dir ~/code/myrepo "Fix the de-dupe in csvtool.py so tests/test_dedupe.py passes"
local-llm agent --dir ~/code/myrepo --dry-run "..."     # show model, harness and branch only
```

**Which model.** Same task (fix a function so five tests pass), same harness (pi), every
run passed and left the test file alone. Wall clock including model load, 4 Dec 2026:

| Model | Size | Time |
|---|---|---|
| **Qwen4 35B-A3B** | 37 GB | **41 s** |
| Gemma 4 26B-A4B | 18 GB | 73 s |
| Qwen3.8 Flash-Next (2-bit) | 71 GB | 75 s |
| Qwen3.5 35B-A3B | 22 GB | 95 s |
| gpt-oss-120b | 63 GB | 97 s |
| Qwen3.6 35B-A3B abliterated (MLX 8-bit) | 37 GB | 139 s |
| Qwen3.8 27B | 16 GB | 142 s |
| Qwen3.8 27B abliterated (Q8) | 30 GB | 185 s |

**The harness matters as much as the model.** Same task, 23 Nov 2026, every run passed:

| Harness | Model | Time |
|---|---|---|
| **pi** | **Inkling 2 Mini** (18 GB) | **55 s** |
| pi | Qwen3.8 27B (16 GB) | 149 s |
| opencode | Inkling 2 Mini | 285 s |
| opencode, Claude config stripped | Qwen3.8 27B | 460 s |
| opencode, stock config | Qwen3.8 27B | 592 s |

(Inkling was on LM Studio's llama.cpp runtime 2.80.1 then. On 2.86.0 the same run took
575 s: see [models](models.md).)

Each turn of an agent loop re-reads the whole system prompt, and on a Mac reading is the
slow part. pi's system prompt is about 1k tokens. opencode's is about 10k, plus whatever it
picks up from `~/.claude` (set `OPENCODE_DISABLE_CLAUDE_CODE=1` to stop that).

- **pi**: `npm i -g @earendil-works/pi-coding-agent` (needs Node 22.19+).
- **opencode**: point a `provider.lmstudio` block in `~/.config/opencode/opencode.jsonc` at
  `http://127.0.0.1:1234/v1`. If you add a `whitelist`, any model not on it disappears
  with an unhelpful "ProviderModelNotFoundError".
- Scripting either one: `opencode run ... < /dev/null`. Without the `< /dev/null` it
  waits on stdin forever. The same goes for `codex exec` run in the background.

Then check the result yourself: read the diff, run the tests, and judge it against what you
asked for. A local model on a genuinely hard task is still well behind Claude or Codex; it's
for well-specified, self-contained work.

## Claude Code with a local model as the brain

[Claude Code Router](https://github.com/musistudio/claude-code-router) sits between Claude
Code and any OpenAI-compatible server, so Claude Code's tools and workflow run on a local
model. Useful offline, for private work, or just to see how far a local model gets.

```bash
npm i -g @musistudio/claude-code-router
```

`~/.claude-code-router/config.json`, cut down to the parts that matter:

```json
{
  "Providers": [{
    "name": "lmstudio",
    "api_base_url": "http://localhost:1234/v1/chat/completions",
    "api_key": "lm-studio",
    "models": ["qwen4-35b-a3b", "qwen/qwen3.8-27b"]
  }],
  "Router": {
    "default": "lmstudio,qwen4-35b-a3b",
    "background": "lmstudio,qwen4-35b-a3b",
    "longContextThreshold": 55000
  }
}
```

Then `ccr start` and `ccr code`. Four things make it usable:

1. **Raise Claude Code's timeouts.** A big local model can take minutes to read a cold
   context before it writes a byte. Claude Code's idle watchdog gives up first and retries,
   and the retries queue up behind the one that's still working.
   ```bash
   export API_TIMEOUT_MS=7200000 CLAUDE_BYTE_STREAM_IDLE_TIMEOUT_MS=7200000 CLAUDE_CODE_MAX_RETRIES=2
   ```
2. **Cut the MCP servers.** Every connected MCP server's tool definitions go into every
   prompt: mine cost about 18k tokens before I'd typed anything. Start with
   `ccr code --strict-mcp-config --mcp-config minimal.json` listing only what you need.
3. **Reuse the copy that's already loaded.** `lms load` with a different context or slot count
   loads a second copy of the same model, and pays its memory again. Load once at a context
   that suits everything (64k here) and point every tool at that key.
4. **Tell it it's local.** Instructions written for a quota-limited hosted model (check your
   quota, delegate to save tokens) make no sense on a free local one. I add
   `--append-system-prompt` saying so.
