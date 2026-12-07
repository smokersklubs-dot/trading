#!/bin/sh
# Explicit optional OS package install for a fresh supported Debian/Ubuntu machine.
# Does NOT replace an existing Docker installation, add users to docker group or curl scripts.
set -eu
[ "${1:-}" = "--install" ] || { echo "Usage: sh scripts/install_prerequisites_f09.sh --install (review apt transaction)"; exit 1; }
[ "$(uname -s)" = Linux ] || exit 1
. /etc/os-release
case "${ID:-}" in ubuntu|debian) ;; *) echo "Use your distribution's official Docker instructions"; exit 1;; esac
command -v apt-get >/dev/null
command -v sudo >/dev/null
sudo apt-get update
if command -v docker >/dev/null; then
  docker compose version || { echo "Install the matching Compose v2 plugin for your existing Docker distribution; no automatic replacement"; exit 1; }
  sudo apt-get install --no-remove --no-install-recommends git python3
else
  # Only distro-packaged Docker/Compose pair; do not mix vendor repositories.
  case "$ID" in ubuntu) plugin=docker-compose-v2;; debian) plugin=docker-compose;; esac
  apt-cache show "$plugin" >/dev/null 2>&1 || { echo "Compose package unavailable; follow official Docker instructions"; exit 1; }
  version=$(apt-cache policy "$plugin" | awk '/Candidate:/{print $2;exit}')
  case "$version" in 2.*|*:2.*|3.*|*:3.*) ;; *) echo "No supported Compose v2+ candidate; follow official Docker instructions"; exit 1;; esac
  sudo apt-get install --no-remove --no-install-recommends git python3 docker.io "$plugin"
fi
echo "Check Docker access as your own user. No group or daemon configuration modified by this script."
docker compose version
