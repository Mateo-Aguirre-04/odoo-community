#!/bin/sh
cd "$(dirname "$0")" || exit 1
docker info >/dev/null 2>&1 || { echo "Docker is not running (or you lack permission to use it)."; exit 1; }
docker compose up -d --build || exit 1
PORT=$(grep -s '^ODOO_PORT=' .env | cut -d= -f2 | tr -d '\r')
URL="http://localhost:${PORT:-8069}"
sleep 5
if command -v open >/dev/null 2>&1; then open "$URL"
elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1
fi
echo "Open $URL"
