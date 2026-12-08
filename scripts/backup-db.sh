#!/bin/sh
# Run from repository root with the approved local Docker Compose stack.
set -eu
umask 077
dir="${1:-backups}"
mkdir -p "$dir"
out="$dir/trading-$(date -u +%Y%m%dT%H%M%SZ).dump"
tmp=$(mktemp "$dir/.trading-XXXXXX")
trap 'rm -f "$tmp"' EXIT HUP INT TERM
docker compose exec -T db pg_dump -U trading -d trading -Fc > "$tmp"
test -s "$tmp"
# Hard link fails instead of overwriting an existing backup.
ln "$tmp" "$out"
sha256sum "$out" > "$out.sha256"
printf '%s\n' "$out"
