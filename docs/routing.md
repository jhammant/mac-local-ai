# Routing: where each job runs

I have four kinds of capacity, and each runs out differently:

| Pool | Runs out of | Resets |
|---|---|---|
| Subscriptions (Claude, Codex) | quota | weekly, and unused quota is lost |
| The Mac | memory and time | never: it's free, just slow |
| Hosted free tiers | rate limits | every minute or day |
| Pay-as-you-go APIs and rented GPUs | money | when you stop paying |

The whole idea is to send each job to whichever constraint is loosest right now, without
thinking about it every time. That's what route does.

## route

[route](https://github.com/jhammant/route-skill) reads a task, works out its shape
(coding, batch classification, summarising, research...) and difficulty, checks live quota,
and picks where it should run: Claude, Codex, Kimi, a local model, the free-tier proxy, or a
paid API as the very last resort.

```bash
pip install "route-skill @ git+https://github.com/jhammant/route-skill"
ln -s "$PWD/skill" ~/.claude/skills/route       # from a clone: /route inside Claude Code
```

macOS already has a `/sbin/route` (the network one), so call it by its full path or make
sure `~/.local/bin` comes first in your PATH.

```bash
$ route --host claude --plan-only "classify 4000 support emails into 6 categories overnight"
{
  "shape": "batch:classify",
  "tier": "hard",
  "horizon": "long",
  "eligible": ["claude", "local-batch"],
  "removed_by_cost": ["deepseek"],
  "chosen": "local-batch",
  "why": "prior+long-horizon"
}
dispatch: plan only (nothing launched)
```

What it does with that:

- **Vetoes first.** `--sensitive` (or a path list in `~/.config/route/sensitive.toml`) removes
  every remote provider except the one you're already in, and prefers local: private data
  belongs on your own machine. A task that needs this conversation's context stays here.
- **Quota next.** It asks [quotamax](https://github.com/jhammant/quotamax) how much Claude
  quota is left and how fast it's going, and nudges work towards pools that would otherwise
  reset with quota unused.
- **Paid only as a backstop.** Pay-as-you-go APIs are only eligible when nothing included,
  free or local survives.
- **It learns.** After you check a delegated result, `route settle --decision <id> --fix-passes 1 --merged`
  records how much fixing it needed. Over time it learns which pool is actually good at
  which kind of task, rather than which one sounds good.

`/route` explains the decision and waits for a yes. `/auto` routes and dispatches
straight away. Both come with the repo as Claude Code skills.

## free-llm: hosted free tiers

[free-llm](https://github.com/jhammant/free-llm-skill) pools the free tiers of several
providers behind one OpenAI-compatible endpoint on `127.0.0.1:8080`. It never goes over a
provider's published limit, and it records which provider and model answered each request.

```bash
free-llm check && free-llm serve
```

It gets roughly 60-150 requests a minute across five free tiers: good for overnight batch
work, not for anything interactive. **Several free tiers train on what you send**, so nothing
private goes there. route enforces that for you.

## quotamax: how much Claude is left

[quotamax](https://github.com/jhammant/quotamax) reads your Claude Code limits and forecasts
the burn rate. `quotamax agent` gives an agent advice it can act on (how many sub-agents to
run in parallel, which model tier, how much thinking), and route uses it to gate pools.

```bash
npm install -g quotamax
quotamax
```

## Bigger than the Mac: rent a GPU

[AIonDemandCluster](https://github.com/jhammant/AIonDemandCluster) rents a GPU (vast.ai or
RunPod), serves an open model with vLLM or llama.cpp, and hands you an OpenAI-compatible
endpoint that local-llm and Claude Code Router treat like any other. My rules for it:

- Show the $/hour and the estimated total before starting anything, every time.
- Always set an idle timeout and a time-to-live, and tear down in a `finally`.
- Private data doesn't go to a rented box without an explicit per-run flag.

## A second Claude subscription

If you have two Claude accounts, [claude-work](https://github.com/jhammant/claude-work)
runs a Claude Code process on the second one without touching your main login, and route
treats it as another pool.

## The rule for background jobs

Interactive work can take its chances with memory. Scheduled jobs can't: nobody is
watching when a cron job loads a 78 GB model at 3am. My scheduled jobs use a hosted model
first and local last, except where the data is private, and they never pick "whatever model
is loaded".
