#!/bin/sh
set -eu

# Use the same default path as app.py when COMET_DB is not set,
# so the seeded database is always the one the app reads.
COMET_DB="${COMET_DB:-/app/comet.db}"
export COMET_DB

# The database is ready only if it is a valid SQLite file whose "pages"
# table has at least one row. This also catches the empty database that
# app.py creates on its own when it runs before seeding, and any corrupt
# leftover from the old gzip-only extraction.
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

if db_ready "$COMET_DB"; then
  echo "Using existing database at $COMET_DB"
else
  echo "Seeding $COMET_DB from /app/comet.db.gz"
  mkdir -p "$(dirname "$COMET_DB")"
  rm -f "$COMET_DB" "$COMET_DB-wal" "$COMET_DB-shm" "$COMET_DB.tmp"
  # The archive is a tar.gz holding one file named comet.db.
  # Extract to a temp file first so a failed extract never leaves a broken db.
  tar -xzOf /app/comet.db.gz comet.db > "$COMET_DB.tmp"
  mv "$COMET_DB.tmp" "$COMET_DB"
fi

exec gunicorn --bind "0.0.0.0:${PORT:-8080}" --workers 2 --threads 4 app:app
