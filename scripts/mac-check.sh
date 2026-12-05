#!/usr/bin/env bash
# mac-check.sh: what can this Mac run locally, and is anything already eating memory?
#
# Read-only. Prints the chip, memory, the GPU memory ceiling, a model-size budget,
# which local AI tools are installed, what LM Studio / Ollama have loaded, swap and disk.
# Usage: scripts/mac-check.sh
set -uo pipefail

bold() { printf '\033[1m%s\033[0m\n' "$*"; }
gb() { awk -v b="$1" 'BEGIN { printf "%.1f", b / 1073741824 }'; }
have() { command -v "$1" >/dev/null 2>&1; }

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "This script is for Apple Silicon Macs (arm64 macOS)." >&2
  exit 1
fi

chip=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo "unknown")
mem_bytes=$(sysctl -n hw.memsize)
mem_gb=$(gb "$mem_bytes")
cores=$(sysctl -n hw.perflevel0.physicalcpu 2>/dev/null || echo "?")
ecores=$(sysctl -n hw.perflevel1.physicalcpu 2>/dev/null || echo "?")

bold "Machine"
echo "  Chip:            $chip ($cores performance + $ecores efficiency cores)"
echo "  Unified memory:  ${mem_gb} GB"

# The GPU may only wire part of unified memory. Metal reports the recommended
# working set; reading it needs Swift (Xcode Command Line Tools). Without it, estimate.
ceiling_bytes=""
ceiling_src=""
if have swift; then
  ceiling_bytes=$(echo 'import Metal; print(MTLCreateSystemDefaultDevice()!.recommendedMaxWorkingSetSize)' \
    | swift - 2>/dev/null | tail -1)
  [[ "$ceiling_bytes" =~ ^[0-9]+$ ]] && ceiling_src="Metal recommendedMaxWorkingSetSize" || ceiling_bytes=""
fi
if [[ -z "$ceiling_bytes" ]]; then
  ceiling_bytes=$(awk -v m="$mem_bytes" 'BEGIN { printf "%.0f", m * (m > 38654705664 ? 0.75 : 0.67) }')
  ceiling_src="estimate (install Xcode Command Line Tools for the real figure)"
fi
wired_limit=$(sysctl -n iogpu.wired_limit_mb 2>/dev/null || echo 0)

# Budget for model weights + context on a Mac you are also working on: ~62% of RAM.
budget_bytes=$(awk -v m="$mem_bytes" 'BEGIN { printf "%.0f", m * 0.62 }')
budget_gb=$(gb "$budget_bytes")

echo "  GPU ceiling:     $(gb "$ceiling_bytes") GB ($ceiling_src)"
if [[ "$wired_limit" != "0" ]]; then
  echo "  Wired limit:     ${wired_limit} MB (raised by hand with sysctl; resets at reboot)"
fi
echo "  Model budget:    ~${budget_gb} GB for weights + context, leaving room for macOS and your apps"
echo

bold "What fits (4-bit weights, with working room for context)"
awk -v b="$budget_gb" 'BEGIN {
  n = split("4|8|16|24|36|64|80", sz, "|")
  split("4B-class models (classify, tag, extract)|8B-class, e.g. a small vision model for OCR|one 26-27B model (16-18 GB), e.g. Gemma 4 26B-A4B or Qwen3.8 27B: the sweet spot|a 35B MoE (22 GB) with long context, or a 27B plus a small one alongside|Qwen4 35B-A3B (37 GB), the best local coder here, or two mid-size models at once|gpt-oss-120b class (63 GB)|78 GB models: possible, but they take the whole machine", what, "|")
  for (i = 1; i <= n; i++) {
    mark = (b + 0 >= sz[i] + 0) ? "yes" : " - "
    printf "  [%s] >= %2d GB budget: %s\n", mark, sz[i], what[i]
  }
}'
echo

bold "Tools"
check_tool() {
  local name="$1" cmd="$2" hint="$3"
  if have "$cmd" || [[ -x "$cmd" ]]; then
    printf '  %-14s yes\n' "$name"
  else
    printf '  %-14s no   (%s)\n' "$name" "$hint"
  fi
}
lms_bin=$(command -v lms 2>/dev/null || echo "$HOME/.lmstudio/bin/lms")
check_tool "LM Studio CLI" "$lms_bin" "brew install --cask lm-studio, open it once, then ~/.lmstudio/bin/lms bootstrap"
check_tool "Ollama" ollama "optional: brew install ollama"
check_tool "llama.cpp" llama-server "optional: brew install llama.cpp"
check_tool "uv" uv "brew install uv (runs the Python scripts here)"
check_tool "Node" node "brew install node (local-llm, free-llm, quotamax)"
check_tool "ffmpeg" ffmpeg "optional: brew install ffmpeg (afconvert is built in)"
check_tool "Claude Code" claude "https://claude.com/claude-code"
check_tool "local-llm" local-llm "github.com/jhammant/local-llm-skill"
check_tool "route" "$HOME/.local/bin/route" "github.com/jhammant/route-skill"
echo

bold "Loaded right now"
if curl -s -m 2 http://127.0.0.1:1234/v1/models >/dev/null 2>&1; then
  echo "  LM Studio server is up on :1234"
  if [[ -x "$lms_bin" ]]; then "$lms_bin" ps 2>/dev/null | sed 's/^/  /' | head -20; fi
else
  echo "  LM Studio server not running (start it: lms server start)"
fi
if have ollama && curl -s -m 2 http://127.0.0.1:11434/api/ps >/dev/null 2>&1; then
  echo "  Ollama is up on :11434"
  ollama ps 2>/dev/null | sed 's/^/  /' | head -10
fi
echo

bold "Pressure"
echo "  Swap:            $(sysctl -n vm.swapusage | sed 's/  */ /g')"
free_disk=$(df -k "$HOME" | awk 'NR==2 { printf "%.0f", $4 / 1048576 }')
echo "  Free disk:       ${free_disk} GB (models are 5-80 GB each; keep 100 GB+ free)"
if [[ -d "$HOME/.lmstudio/models" ]]; then
  echo "  LM Studio models: $(du -sh "$HOME/.lmstudio/models" 2>/dev/null | cut -f1)"
fi
if [[ -d "$HOME/.cache/huggingface/hub" ]]; then
  echo "  Hugging Face cache: $(du -sh "$HOME/.cache/huggingface/hub" 2>/dev/null | cut -f1)"
fi
