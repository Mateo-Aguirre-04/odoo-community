# Publish HTTPS only after the installation is finished, so that the setup
# wizard is never exposed to the network.
echo "Waiting for the initial setup to finish..."
until [ -f /shared/initialized ] && [ -f /shared/websocket_upstream ]; do sleep 3; done
WEBSOCKET_UPSTREAM=$(cat /shared/websocket_upstream)
export WEBSOCKET_UPSTREAM
exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
