#!/usr/bin/env bash
# Saves everything Lectern stores into one file, or puts it back. Works with ./start.sh and with docker compose.
#   ./backup.sh                      writes backups/lectern-DATE.gz
#   ./backup.sh restore FILE         replaces what is there now (it saves that first)
set -euo pipefail
trap 'echo "FAILED. Nothing was saved or replaced." >&2' ERR
set -E
cd "$(dirname "$0")"
compose() { docker compose ${LECTERN_COMPOSE:-} "$@"; }
in_docker() { command -v docker >/dev/null && [ -n "$(compose ps -q db 2>/dev/null)" ]; }
sqlite_file=${DB_PATH:-$(sed -n 's/^DB_PATH=//p' .env 2>/dev/null | tail -1 || true)}
sqlite_file=${sqlite_file:-data/lessons.db}

save() {
  mkdir -p backups && chmod 700 backups
  local out="backups/lectern-$(date +%Y-%m-%d-%H%M%S)${1:-}.gz"
  if in_docker; then
    compose exec -T db pg_dump -U lectern --clean --if-exists --no-owner lectern | gzip > "$out.part"
  elif [ -f "$sqlite_file" ]; then
    backend/.venv/bin/python - "$sqlite_file" <<'PY' | gzip > "$out.part"
import sqlite3, sys, tempfile
with tempfile.NamedTemporaryFile() as copy:  # a consistent copy, even while Lectern is running
    source, target = sqlite3.connect(sys.argv[1]), sqlite3.connect(copy.name)
    source.backup(target)
    target.close()
    sys.stdout.buffer.write(open(copy.name, "rb").read())
PY
  else
    echo "Nothing to save yet: no running database and no $sqlite_file." >&2; exit 1
  fi
  mv "$out.part" "$out"
  echo "Saved $out ($(du -h "$out" | cut -f1)). It holds lessons and class results, so keep it private."
}

case "${1:-save}" in
  save) save ;;
  restore)
    file=${2:?Give the backup to restore, for example: ./backup.sh restore backups/lectern-2026-12-30-120000.gz}
    gzip -t "$file"
    if in_docker; then
      if ! { gunzip -c "$file" 2>/dev/null || true; } | head -c 400 | grep -a "PostgreSQL database dump" >/dev/null; then
        echo "This isn't a backup made with docker compose, so nothing was changed." >&2; exit 1
      fi
      save -before-restore
      compose stop api students worker worker-quick
      # All or nothing: if any part fails, the database stays as it was. Lectern is started again either way.
      worked=yes
      gunzip -c "$file" | compose exec -T db psql -q -v ON_ERROR_STOP=1 --single-transaction -U lectern lectern >/dev/null || worked=no
      compose start api students worker worker-quick
      if [ $worked = no ]; then echo "The backup couldn't be restored. Everything is as it was before." >&2; exit 1; fi
    else
      if [ "$(gunzip -c "$file" | head -c 15 | tr -d '\0')" != "SQLite format 3" ]; then echo "This isn't a backup made with ./start.sh. If it is from docker compose, start that first. Nothing was changed." >&2; exit 1; fi
      if curl -s -o /dev/null -m 2 "http://localhost:${PORT:-8420}/api/health"; then echo "Stop Lectern first." >&2; exit 1; fi
      [ ! -f "$sqlite_file" ] || save -before-restore
      rm -f "$sqlite_file-wal" "$sqlite_file-shm"
      gunzip -c "$file" > "$sqlite_file.part" && mv "$sqlite_file.part" "$sqlite_file"
    fi
    echo "Restored $file." ;;
  *) echo "Use: ./backup.sh   or   ./backup.sh restore FILE" >&2; exit 1 ;;
esac
