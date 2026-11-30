#!/bin/sh
# Konten ohne Browser verwalten (siehe abw/admin.py). Mit PUID wie der Server als dieser Benutzer, damit die Datenbank
# nicht root gehört.
cd /app
if [ "$(id -u)" = "0" ] && [ -n "${PUID:-}" ]; then
  exec setpriv --reuid="$PUID" --regid="${PGID:-$PUID}" --clear-groups python -m abw.admin "$@"
fi
exec python -m abw.admin "$@"
