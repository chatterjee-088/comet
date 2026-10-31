#!/bin/sh
set -eu

# Seed a newly attached persistent disk with the index baked into the image.
# Subsequent starts always retain the persistent copy.
if [ -n "${COMET_DB:-}" ] && [ ! -e "$COMET_DB" ]; then
  mkdir -p "$(dirname "$COMET_DB")"
  python -c 'import gzip, shutil; source = gzip.open("/app/comet.db.gz", "rb"); target = open("'"$COMET_DB"'", "wb"); shutil.copyfileobj(source, target); source.close(); target.close()'
fi

exec gunicorn --bind "0.0.0.0:${PORT:-8080}" --workers 2 --threads 4 app:app
