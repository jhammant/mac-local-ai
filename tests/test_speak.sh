#!/usr/bin/env bash
# End-to-end test for scripts/speak.py: generate a sentence, transcribe it back with
# diarize-lite, and check the key words survive the round trip.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

# Arrange
SENTENCE="Your new Mac is ready. Start with one mid sized model and a sensible context length."

# Act
"$ROOT/scripts/speak.py" "$SENTENCE" -o "$TMP/line.m4a"
HEARD="$("$ROOT/scripts/diarize-lite.py" "$TMP/line.m4a" --engine ecapa --speakers 1 2>/dev/null | grep "SPEAKER_" | tail -1)"
echo "heard: $HEARD"

# Assert
missing=()
for word in Mac ready model context length; do
  grep -qi "$word" <<<"$HEARD" || missing+=("$word")
done
if (( ${#missing[@]} )); then
  echo "FAIL: missing ${missing[*]}"; exit 1
fi
echo "PASS: speech generated and transcribed back"
