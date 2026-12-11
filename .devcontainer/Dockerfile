# The dev container image. Python, uv, Node.js with Corepack, and Rust come from the Dev Container
# Features in devcontainer.json; this file adds what no Feature covers.
FROM mcr.microsoft.com/devcontainers/base:3.0.14-ubuntu24.04@sha256:88171bb581e19bbb45db77a16a3a5475e2f9ddce025b044c2e5a69a6a1e24fa1

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# The system packages Tauri 2 needs to build on Debian and Ubuntu, as listed on
# https://v2.tauri.app/start/prerequisites/
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        file \
        libayatana-appindicator3-dev \
        librsvg2-dev \
        libssl-dev \
        libwebkit2gtk-4.1-dev \
        libxdo-dev \
        wget \
    && rm -rf /var/lib/apt/lists/*

# just, the task runner, from its GitHub release. The checksums come from the release's SHA256SUMS.
ARG JUST_VERSION=1.59.0
ARG JUST_SHA256_AMD64=409044617b6f06517c1035e55ca38c8c856ff8b650e41bc2aa1ef82d5903a23e
ARG JUST_SHA256_ARM64=23871b1702bfd550fb5f901778fd4290ecf2ee034a45a889fbe96d89b188086d
RUN case "$(dpkg --print-architecture)" in \
        amd64) target=x86_64; sha256="${JUST_SHA256_AMD64}" ;; \
        arm64) target=aarch64; sha256="${JUST_SHA256_ARM64}" ;; \
        *) echo "No just release for $(dpkg --print-architecture)" >&2; exit 1 ;; \
    esac \
    && archive="just-${JUST_VERSION}-${target}-unknown-linux-musl.tar.gz" \
    && curl -fsSL -o "/tmp/${archive}" \
        "https://github.com/casey/just/releases/download/${JUST_VERSION}/${archive}" \
    && echo "${sha256}  /tmp/${archive}" | sha256sum --check --strict - \
    && tar -xzf "/tmp/${archive}" -C /usr/local/bin just \
    && rm "/tmp/${archive}" \
    && just --version
