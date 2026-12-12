# The dev container image. Every tool comes at the version pinned in the repository, read from the
# same file CI reads, so no version is written here or in devcontainer.json.
FROM mcr.microsoft.com/devcontainers/base:3.0.14-ubuntu24.04@sha256:88171bb581e19bbb45db77a16a3a5475e2f9ddce025b044c2e5a69a6a1e24fa1

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# The build context is the repository root (see devcontainer.json). Each step mounts only the files
# it reads, for that step alone, so nothing from the repository is copied into the image and a step
# reruns only when its own files change.

# The system packages Tauri 2 needs to build on Debian and Ubuntu, listed in
# desktop/linux-packages.txt.
RUN --mount=type=bind,source=desktop/linux-packages.txt,target=/tmp/linux-packages.txt \
    apt-get update \
    && sed -e 's/#.*//' /tmp/linux-packages.txt \
        | DEBIAN_FRONTEND=noninteractive xargs apt-get install -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# uv, at the lowest version required-version in server/pyproject.toml allows. uv installs the
# Python version in server/.python-version when `just setup` first runs it.
RUN --mount=type=bind,source=.devcontainer/install-tool.sh,target=/tmp/horkos/.devcontainer/install-tool.sh \
    --mount=type=bind,source=server/pyproject.toml,target=/tmp/horkos/server/pyproject.toml \
    bash /tmp/horkos/.devcontainer/install-tool.sh uv

# just, the task runner, at the version in .just-version, checked against .just-checksums, with
# scripts/install-just.py, as CI installs it. The base image has no Python, so uv downloads one
# for this step only, into a temporary folder that the step deletes again.
RUN --mount=type=bind,source=.just-version,target=/tmp/horkos/.just-version \
    --mount=type=bind,source=.just-checksums,target=/tmp/horkos/.just-checksums \
    --mount=type=bind,source=scripts/install-just.py,target=/tmp/horkos/scripts/install-just.py \
    UV_PYTHON_INSTALL_DIR=/tmp/uv-python UV_CACHE_DIR=/tmp/uv-cache \
        uv run --no-project python /tmp/horkos/scripts/install-just.py /usr/local/bin \
    && rm -rf /tmp/uv-python /tmp/uv-cache

# Node.js, at the version in web/.node-version, with Corepack, which provides the pnpm version
# pinned in web/package.json.
RUN --mount=type=bind,source=.devcontainer/install-tool.sh,target=/tmp/horkos/.devcontainer/install-tool.sh \
    --mount=type=bind,source=web/.node-version,target=/tmp/horkos/web/.node-version \
    bash /tmp/horkos/.devcontainer/install-tool.sh node

# rustup and the toolchain in desktop/rust-toolchain.toml, for vscode, the base image's user.
USER vscode
ENV PATH=/home/vscode/.cargo/bin:${PATH}
RUN --mount=type=bind,source=.devcontainer/install-tool.sh,target=/tmp/horkos/.devcontainer/install-tool.sh \
    --mount=type=bind,source=desktop/rust-toolchain.toml,target=/tmp/horkos/desktop/rust-toolchain.toml \
    bash /tmp/horkos/.devcontainer/install-tool.sh rust
USER root
