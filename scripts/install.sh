#!/usr/bin/env sh
# Blood-Fabushi One-Line Installer (macOS & Linux)
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/bhrumom/blood-fabushi/main/scripts/install.sh | sh
# Optional env:
#   FABUSHI_VERSION=v4.0.0-beta.2
#   FABUSHI_INSTALL_DIR=$HOME/.local/bin

set -eu

REPO="bhrumom/blood-fabushi"
VERSION="${FABUSHI_VERSION:-v4.0.0-beta.2}"
VER_NO_V="${VERSION#v}"
INSTALL_DIR="${FABUSHI_INSTALL_DIR:-$HOME/.local/bin}"

OS="$(uname -s)"
ARCH="$(uname -m)"

case "$OS" in
  Darwin)
    if [ "$ARCH" != "arm64" ]; then
      echo "Unsupported macOS architecture: $ARCH (Apple Silicon arm64 supported)" >&2
      exit 1
    fi
    ASSET="Fabushi-${VER_NO_V}-macos-arm64.zip"
    URL="https://github.com/${REPO}/releases/download/${VERSION}/${ASSET}"
    TMPDIR="$(mktemp -d)"
    trap 'rm -rf "$TMPDIR"' EXIT
    echo "Downloading ${ASSET}..."
    curl -fsSL "$URL" -o "${TMPDIR}/${ASSET}"
    ditto -x -k "${TMPDIR}/${ASSET}" "${TMPDIR}/extracted"
    APP_SRC="$(find "${TMPDIR}/extracted" -maxdepth 2 -name '*.app' | head -n 1)"
    APP_NAME="$(basename "$APP_SRC")"
    TARGET_APP_DIR="${HOME}/Applications"
    if [ -w /Applications ]; then
      TARGET_APP_DIR="/Applications"
    fi
    mkdir -p "$TARGET_APP_DIR" "$INSTALL_DIR"
    rm -rf "${TARGET_APP_DIR}/${APP_NAME}"
    cp -R "$APP_SRC" "${TARGET_APP_DIR}/${APP_NAME}"
    for bin in fabushi-cli fabushi-server fabushi-miniapp-server fabushi-tui fabushi-remote-daemon fabushi-verify; do
      if [ -x "${TARGET_APP_DIR}/${APP_NAME}/Contents/MacOS/${bin}" ]; then
        ln -sf "${TARGET_APP_DIR}/${APP_NAME}/Contents/MacOS/${bin}" "${INSTALL_DIR}/${bin}"
      fi
    done
    if [ -x "${TARGET_APP_DIR}/${APP_NAME}/Contents/MacOS/fabushi-cli" ]; then
      ln -sf "${TARGET_APP_DIR}/${APP_NAME}/Contents/MacOS/fabushi-cli" "${INSTALL_DIR}/fabushi"
    fi
    echo "Installed ${APP_NAME} -> ${TARGET_APP_DIR}/${APP_NAME}"
    echo "CLI & services linked into ${INSTALL_DIR}"
    ;;
  Linux)
    if [ "$ARCH" != "x86_64" ]; then
      echo "Unsupported Linux architecture: $ARCH (x86_64 supported)" >&2
      exit 1
    fi
    ASSET="blood-fabushi-${VERSION}-linux-x86_64.tar.gz"
    URL="https://github.com/${REPO}/releases/download/${VERSION}/${ASSET}"
    TMPDIR="$(mktemp -d)"
    trap 'rm -rf "$TMPDIR"' EXIT
    echo "Downloading ${ASSET}..."
    curl -fsSL "$URL" -o "${TMPDIR}/${ASSET}"
    tar -xzf "${TMPDIR}/${ASSET}" -C "$TMPDIR"
    SRC_DIR="${TMPDIR}/blood-fabushi-${VERSION}-linux-x86_64"
    mkdir -p "$INSTALL_DIR"
    for bin in fabushi-desktop fabushi-cli fabushi-server fabushi-miniapp-server fabushi-tui fabushi-remote-daemon fabushi-verify; do
      if [ -x "${SRC_DIR}/${bin}" ]; then
        cp -f "${SRC_DIR}/${bin}" "${INSTALL_DIR}/${bin}"
        chmod +x "${INSTALL_DIR}/${bin}"
      fi
    done
    ln -sf "${INSTALL_DIR}/fabushi-cli" "${INSTALL_DIR}/fabushi"
    echo "Installed Blood-Fabushi ${VERSION} binaries into ${INSTALL_DIR}"
    echo "Run 'fabushi --help', 'fabushi-tui', 'fabushi-desktop', or 'fabushi-server --help'."
    ;;
  *)
    echo "Unsupported OS: $OS (use scripts/install.ps1 on Windows)" >&2
    exit 1
    ;;
esac
