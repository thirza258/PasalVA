#!/bin/sh
set -e

# The named data volume is created by Docker as root. Give the unprivileged
# application user ownership before dropping privileges, so research history,
# ingestion versions and benchmark snapshots survive container restarts.
if [ "$(id -u)" = "0" ]; then
  mkdir -p /app/data
  chown -R pasal:pasal /app/data
  exec gosu pasal "$@"
fi

exec "$@"