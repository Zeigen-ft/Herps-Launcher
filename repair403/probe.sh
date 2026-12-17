#!/bin/sh
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$(dirname "$0")/queue_probe.rs" "$tmp"
sed -n '/^const REMOTE_EVENT_WINDOW:/p; /^fn refill_allowed(/,/^}/p' "$1/crates/horizon-client/src/game/remote.rs" > "$tmp/refill.inc"
rustc --edition 2024 -O "$tmp/queue_probe.rs" -o "$tmp/probe"
"$tmp/probe" baseline
"$tmp/probe" candidate
