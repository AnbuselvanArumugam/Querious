#!/bin/sh
# Used by the Dockerfile. Volumes are mounted as root, so this hands the data
# folder to the "app" user first and then runs the server without root rights.
set -e
mkdir -p "$DATA_DIR"
chown -R app:app "$DATA_DIR"
# One worker only: DuckDB allows one process for each session file.
exec setpriv --reuid=app --regid=app --init-groups \
  uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
