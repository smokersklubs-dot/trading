#!/bin/sh
# CI-only restore drill. Never run against a production stack.
set -eu
[ "${CI:-}" = "true" ] || { echo "Refusing: CI disposable stack required"; exit 1; }
umask 077
dir=$(mktemp -d)
target="f03_restore_$(date +%s)_$$"
created=0
cleanup() {
  if [ "$created" = 1 ]; then
    docker compose exec -T db dropdb -U trading "$target" || true
  fi
  rm -rf "$dir"
}
trap cleanup EXIT HUP INT TERM
dump=$(sh scripts/backup-db.sh "$dir")
sha256sum -c "$dump.sha256"
docker compose exec -T db createdb -U trading "$target"
created=1
docker compose exec -T db pg_restore -U trading --exit-on-error --no-owner --no-acl -d "$target" < "$dump"
for table in research_events private_strategies experiment_jobs warehouse_snapshots paper_sessions paper_commands paper_events bot_sessions bot_commands bot_events; do
  before=$(docker compose exec -T db psql -X -A -t -v ON_ERROR_STOP=1 -U trading -d trading -c "SELECT count(*) FROM $table")
  after=$(docker compose exec -T db psql -X -A -t -v ON_ERROR_STOP=1 -U trading -d "$target" -c "SELECT count(*) FROM $table")
  [ "$before" = "$after" ] && [ "$before" -gt 0 ]
  docker compose exec -T db psql -X -A -t -v ON_ERROR_STOP=1 -U trading -d trading -c "SELECT row_to_json(t)::text FROM $table t ORDER BY id" > "$dir/original"
  docker compose exec -T db psql -X -A -t -v ON_ERROR_STOP=1 -U trading -d "$target" -c "SELECT row_to_json(t)::text FROM $table t ORDER BY id" > "$dir/restored"
  cmp "$dir/original" "$dir/restored"
  printf 'F03_RESTORE %s rows=%s identical=true\n' "$table" "$before"
done
printf 'F03_RESTORE verified: checksum, isolated restore, all ten populated tables identical\n'
