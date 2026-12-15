#!/usr/bin/env bash
set -Eeuo pipefail
source /etc/os-release
if [[ $ID != ubuntu || ${VERSION_ID%%.*} -lt 22 || $(uname -m) != x86_64 ]]; then
  echo 'Cần Ubuntu 22.04 trở lên trên VPS x86_64.'; exit 1
fi
export DEBIAN_FRONTEND=noninteractive
packages=(git ca-certificates curl openssl iproute2 util-linux)
if ! command -v docker >/dev/null; then packages+=(docker.io); fi
apt-get update </dev/null
apt-get install -y --no-install-recommends "${packages[@]}" </dev/null
if ! docker info >/dev/null 2>&1; then systemctl enable --now docker; fi
version=$(docker version --format '{{.Server.Version}}')
if (( ${version%%.*} < 28 )); then echo 'Cần Docker Engine 28 trở lên để bảo vệ cổng nội bộ.'; exit 1; fi
if ! docker buildx version >/dev/null 2>&1; then export DOCKER_BUILDKIT=0; fi
src=$(mktemp -d)
trap 'rm -rf -- "$src"' EXIT
rev=__REVISION__
git init -q "$src"
git -C "$src" fetch -q --depth 1 https://github.com/__REPO__.git "$rev"
[[ $(git -C "$src" rev-parse FETCH_HEAD) == "$rev" ]]
git -C "$src" reset --soft FETCH_HEAD
git -C "$src" checkout HEAD -- installer
bash "$src/installer/install.sh" </dev/null
