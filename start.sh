#!/bin/sh
set -eu

# A real SQLite file starts with the text "SQLite format 3".
# A leftover from the old gzip-only extraction (a raw tar blob) does not.
is_sqlite() {
  [ -s "$1" ] && [ "$(head -c 15 "$1")" = "SQLite format 3" ]
}

# Seed (or repair) the database from the archive baked into the image.
# The archive is a tar.gz containing a single file named comet.db.
# A valid database already on the persistent disk is always kept.
if [ -n "${COMET_DB:-}" ]; then
  if ! is_sqlite "$COMET_DB"; then
    echo "Seeding $COMET_DB from /app/comet.db.gz"
    mkdir -p "$(dirname "$COMET_DB")"
    rm -f "$COMET_DB" "$COMET_DB-wal" "$COMET_DB-shm" "$COMET_DB.tmp"
    # Extract to a temp file first so a failed extract never leaves a broken db.
    tar -xzOf /app/comet.db.gz comet.db > "$COMET_DB.tmp"
    mv "$COMET_DB.tmp" "$COMET_DB"
  else
    echo "Using existing database at $COMET_DB"
  fi
fi

exec gunicorn --bind "0.0.0.0:${PORT:-8080}" --workers 2 --threads 4 app:app
