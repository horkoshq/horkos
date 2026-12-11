#!/usr/bin/env bash
# Installs just, the task runner, at the version in .just-version, into the directory given as the
# only argument. It downloads the release archive from GitHub and checks it against the SHA-256
# below before it installs anything. The dev container and CI both install just with this script,
# and you can too, for example: scripts/install-just.sh ~/.local/bin
#
# To move to another version, change .just-version, then replace each checksum below with the one
# for the same archive in that release's SHA256SUMS file.
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 <install-directory>" >&2
  exit 2
fi
install_dir="$1"

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
version="$(tr -d '[:space:]' <"${root}/.just-version")"

case "$(uname -s)-$(uname -m)" in
  Linux-x86_64)
    target=x86_64-unknown-linux-musl
    sha256=409044617b6f06517c1035e55ca38c8c856ff8b650e41bc2aa1ef82d5903a23e
    ;;
  Linux-aarch64 | Linux-arm64)
    target=aarch64-unknown-linux-musl
    sha256=23871b1702bfd550fb5f901778fd4290ecf2ee034a45a889fbe96d89b188086d
    ;;
  Darwin-x86_64)
    target=x86_64-apple-darwin
    sha256=036ead9df9bc31dbae9934ae3b4236ed124d0bafcffd33439460ae084d5c9cb7
    ;;
  Darwin-arm64)
    target=aarch64-apple-darwin
    sha256=6574cea774ed4cae12e24b6aa11857de33e80dab4667cf628fd5840df96a2a9d
    ;;
  *)
    echo "This script has no just release for $(uname -s) on $(uname -m)." >&2
    echo "Install just ${version} another way: https://just.systems/man/en/packages.html" >&2
    exit 1
    ;;
esac

archive="just-${version}-${target}.tar.gz"
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

curl --proto '=https' --tlsv1.2 -fsSL -o "${work_dir}/${archive}" \
  "https://github.com/casey/just/releases/download/${version}/${archive}"

if command -v sha256sum >/dev/null; then
  actual="$(sha256sum "${work_dir}/${archive}")"
else
  actual="$(shasum -a 256 "${work_dir}/${archive}")"
fi
actual="${actual%% *}"
if [[ "$actual" != "$sha256" ]]; then
  echo "${archive} has SHA-256 ${actual}, but this script expects ${sha256}." >&2
  echo "If you changed .just-version, update the checksums in $0 to match." >&2
  exit 1
fi

tar -xzf "${work_dir}/${archive}" -C "$work_dir" just
mkdir -p "$install_dir"
install -m 0755 "${work_dir}/just" "${install_dir}/just"
"${install_dir}/just" --version
