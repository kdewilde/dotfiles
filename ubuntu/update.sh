#!/usr/bin/env bash
set -Eeuo pipefail

echo "==> Ubuntu version"
lsb_release -ds

echo
echo "==> Disk space"
df -h /

echo
echo "==> Updating package lists"
sudo apt-get update

echo
echo "==> Upgrading Ubuntu packages"
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y

echo
echo "==> Cleaning APT cache"
sudo apt-get autoclean -y

echo
echo "==> Checking for reboot requirement"
if [ -f /var/run/reboot-required ]; then
    echo "REBOOT REQUIRED"
    cat /var/run/reboot-required.pkgs 2>/dev/null || true
else
    echo "No reboot required."
fi

echo
echo "==> Docker status"
sudo systemctl is-active --quiet docker \
    && echo "Docker: running" \
    || echo "WARNING: Docker is not running"

echo
echo "==> openGym containers"
cd "$HOME/opengym"

docker compose ps

echo
echo "==> openGym health check"
if curl --fail --silent --show-error --max-time 10 \
    http://localhost:8080/api/health; then
    echo
    echo "openGym: healthy"
else
    echo
    echo "WARNING: openGym health check failed"
fi

echo
echo "==> Server update finished"
