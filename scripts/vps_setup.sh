#!/usr/bin/env bash
# Richtet einen frischen Debian- oder Ubuntu-Server einmalig ein. Als root ausführen.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Bitte als root ausführen." >&2
  exit 1
fi
. /etc/os-release
case "$ID" in
  debian|ubuntu) ;;
  *) echo "Nur für Debian und Ubuntu gedacht, gefunden: $ID" >&2; exit 1 ;;
esac

apt-get update
apt-get install -y ca-certificates curl git ufw unattended-upgrades

if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker

# Der Bot baut nur ausgehende Verbindungen auf, von aussen braucht es allein SSH.
# Läuft SSH auf einem anderen Port, vorher SSH_PORT setzen, sonst sperrst du dich aus.
ufw allow "${SSH_PORT:-22}/tcp"
ufw --force enable

dpkg-reconfigure -f noninteractive unattended-upgrades
docker --version
echo "Fertig. Weiter mit DEPLOY.md, Schritt 3."
