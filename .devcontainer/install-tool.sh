#!/usr/bin/env bash
# Installs one tool into the dev container image, at the version pinned in the repository, the way
# CI picks it. The Dockerfile mounts the files this script reads under the same root as the script.
#
#   uv    the lowest version allowed by required-version in server/pyproject.toml, into /usr/local
#   node  the newest release of the Node.js version in web/.node-version, into /usr/local, then
#         Corepack and pnpm the way CONTRIBUTING.md installs them
#   rust  rustup, then the toolchain in desktop/rust-toolchain.toml as the default, for the current
#         user, with the components rust-analyzer needs
#
# Every download is checked against the SHA-256 its publisher lists next to it.
#
# It stays in bash on purpose: it runs only inside the Linux dev container image, as the
# Dockerfile builds it, never on a contributor's own system. See docs/get-started/platforms.md.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

fail() {
  echo "install-tool.sh: $*" >&2
  exit 1
}

# download <url> <file>: save <url> as <file> in the work directory.
download() {
  curl --proto '=https' --tlsv1.2 -fsSL -o "${work_dir}/$2" "$1"
}

# verify <file> <sha256>: fail unless <file> in the work directory has that SHA-256.
verify() {
  local actual
  actual="$(sha256sum "${work_dir}/$1")"
  [[ "${actual%% *}" == "$2" ]] || fail "$1 has SHA-256 ${actual%% *}, expected $2"
}

install_uv() {
  local spec version target archive sha256
  spec="$(sed -n 's/^required-version *= *"\(.*\)"$/\1/p' "${root}/server/pyproject.toml")"
  version="$(sed -n 's/^>=\([0-9][0-9.]*\).*$/\1/p' <<<"$spec")"
  [[ -n "$version" ]] || fail "required-version in server/pyproject.toml must start with >=X.Y.Z"
  case "$(uname -m)" in
    x86_64) target=x86_64-unknown-linux-gnu ;;
    aarch64 | arm64) target=aarch64-unknown-linux-gnu ;;
    *) fail "no uv release for $(uname -m)" ;;
  esac
  archive="uv-${target}.tar.gz"
  download "https://github.com/astral-sh/uv/releases/download/${version}/${archive}" "$archive"
  download "https://github.com/astral-sh/uv/releases/download/${version}/${archive}.sha256" sums
  read -r sha256 _ <"${work_dir}/sums"
  verify "$archive" "$sha256"
  tar -xzf "${work_dir}/${archive}" -C "$work_dir"
  install -m 0755 "${work_dir}/uv-${target}/uv" "${work_dir}/uv-${target}/uvx" /usr/local/bin/
  uv --version
}

install_node() {
  local wanted dir arch line sha256 archive
  wanted="$(tr -d '[:space:]' <"${root}/web/.node-version")"
  wanted="${wanted#v}"
  # A major version means its newest release, as setup-node reads it. Otherwise, an exact one.
  if [[ "$wanted" =~ ^[0-9]+$ ]]; then
    dir="latest-v${wanted}.x"
  elif [[ "$wanted" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    dir="v${wanted}"
  else
    fail "web/.node-version must hold a major version or an exact X.Y.Z, not '${wanted}'"
  fi
  case "$(uname -m)" in
    x86_64) arch=x64 ;;
    aarch64 | arm64) arch=arm64 ;;
    *) fail "no Node.js release for $(uname -m)" ;;
  esac
  download "https://nodejs.org/dist/${dir}/SHASUMS256.txt" sums
  line="$(grep -E "  node-v[0-9.]+-linux-${arch}\.tar\.gz$" "${work_dir}/sums")" \
    || fail "no linux-${arch} archive in https://nodejs.org/dist/${dir}/"
  read -r sha256 archive <<<"$line"
  download "https://nodejs.org/dist/${dir}/${archive}" "$archive"
  verify "$archive" "$sha256"
  tar -xzf "${work_dir}/${archive}" -C /usr/local --strip-components=1 \
    --exclude='*/CHANGELOG.md' --exclude='*/README.md' --exclude='*/LICENSE'
  node --version
  # Node.js 25 and later no longer include Corepack. Corepack then provides the pnpm version
  # pinned in web/package.json.
  npm install --global corepack@latest
  corepack enable pnpm
}

install_rust() {
  local target sha256 toolchain
  case "$(uname -m)" in
    x86_64) target=x86_64-unknown-linux-gnu ;;
    aarch64 | arm64) target=aarch64-unknown-linux-gnu ;;
    *) fail "no rustup release for $(uname -m)" ;;
  esac
  download "https://static.rust-lang.org/rustup/dist/${target}/rustup-init" rustup-init
  download "https://static.rust-lang.org/rustup/dist/${target}/rustup-init.sha256" sums
  read -r sha256 _ <"${work_dir}/sums"
  verify rustup-init "$sha256"
  chmod +x "${work_dir}/rustup-init"
  "${work_dir}/rustup-init" -y --no-modify-path --profile minimal --default-toolchain none
  export PATH="${HOME}/.cargo/bin:${PATH}"
  # With no argument, rustup installs the toolchain that desktop/rust-toolchain.toml selects.
  # Making it the default means it is downloaded once and also used outside desktop/.
  cd "${root}/desktop"
  rustup toolchain install
  toolchain="$(rustup show active-toolchain)"
  toolchain="${toolchain%% *}"
  rustup default "$toolchain"
  rustup component add --toolchain "$toolchain" rust-analyzer rust-src
  cargo --version
}

case "${1:-}" in
  uv) install_uv ;;
  node) install_node ;;
  rust) install_rust ;;
  *)
    echo "usage: $0 uv|node|rust" >&2
    exit 2
    ;;
esac
