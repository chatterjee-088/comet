#!/bin/sh
set -eu

# Use the same default path as app.py when COMET_DB is not set.
COMET_DB="${COMET_DB:-/app/comet.db}"
export COMET_DB

ARCHIVE=/app/comet.db.gz
STAMP="$COMET_DB.seed"
archive_id="$(sha256sum "$ARCHIVE" | cut -d' ' -f1)"

# Ready means: a valid SQLite file whose "pages" table has rows.
db_ready() {
  [ -s "$1" ] || return 1
  python - "$1" <<'PY'
import sqlite3, sys
try:
    conn = sqlite3.connect(sys.argv[1])
    count = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    conn.close()
    sys.exit(0 if count > 0 else 1)
except Exception:
    sys.exit(1)
PY
}

# Re-seed when the database is missing, empty or corrupt, and also whenever
# comet.db.gz in the repo has changed since the last seeding. A new archive
# therefore replaces the old index on the next deploy.
if db_ready "$COMET_DB" && [ "$(cat "$STAMP" 2>/dev/null || true)" = "$archive_id" ]; then
  echo "Using existing database at $COMET_DB"
else
  echo "Seeding $COMET_DB from $ARCHIVE"
  mkdir -p "$(dirname "$COMET_DB")"
  rm -f "$COMET_DB" "$COMET_DB-wal" "$COMET_DB-shm" "$COMET_DB.tmp"
  # The archive is a tar.gz holding one file named comet.db.
  tar -xzOf "$ARCHIVE" comet.db > "$COMET_DB.tmp"
  mv "$COMET_DB.tmp" "$COMET_DB"
  printf '%s\n' "$archive_id" > "$STAMP"
fi

exec gunicorn --bind "0.0.0.0:${PORT:-8080}" --workers 2 --threads 4 app:app
