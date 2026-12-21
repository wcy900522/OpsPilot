#!/usr/bin/env bash
set -euo pipefail

VERSION="v3.18.4"
ARCHIVE="helm-${VERSION}-linux-amd64.tar.gz"
SHA256="f8180838c23d7c7d797b208861fecb591d9ce1690d8704ed1e4cb8e2add966c1"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMP="$(mktemp -d)"
trap 'rm -rf "${TEMP}"' EXIT

if [[ "$(uname -m)" != "x86_64" ]]; then
  echo "This pinned installer currently supports x86_64 only." >&2
  exit 1
fi

curl -fL "https://get.helm.sh/${ARCHIVE}" -o "${TEMP}/${ARCHIVE}"
echo "${SHA256}  ${TEMP}/${ARCHIVE}" | sha256sum -c -
tar --no-same-owner -xzf "${TEMP}/${ARCHIVE}" -C "${TEMP}"
mkdir -p "${ROOT}/bin"
install -m 0755 "${TEMP}/linux-amd64/helm" "${ROOT}/bin/helm"
"${ROOT}/bin/helm" version --short
