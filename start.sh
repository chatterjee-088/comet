#!/bin/sh
set -eu

# Seed a newly attached persistent disk with the index baked into the image.
# The archive is a tar.gz that contains a single file named comet.db.
# Subsequent starts always retain the persistent copy.
if [ -n "${COMET_DB:-}" ] && [ ! -e "$COMET_DB" ]; then
  mkdir -p "$(dirname "$COMET_DB")"
  # Extract to a temp file first so a failed or partial extract never
  # leaves a broken database that blocks re-seeding on the next start.
  tar -xzOf /app/comet.db.gz comet.db > "$COMET_DB.tmp"
  mv "$COMET_DB.tmp" "$COMET_DB"
fi

exec gunicorn --bind "0.0.0.0:${PORT:-8080}" --workers 2 --threads 4 app:app