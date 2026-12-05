#!/usr/bin/env bash
set -euo pipefail

# Standalone zero-dependency installer for agy-sync (macOS / Linux / Git Bash)
# Installs package to ~/.local/share/agy-sync and executable shim to ~/.local/bin/agy-sync.

REPO="${AGY_SYNC_REPO:-Bowen-0x00/agy-sync}"
REF="${AGY_SYNC_REF:-main}"
INSTALL_DIR="${AGY_SYNC_INSTALL_DIR:-$HOME/.local/share/agy-sync}"
BIN_DIR="${AGY_SYNC_BIN_DIR:-$HOME/.local/bin}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 (3.10+) is required." >&2
  exit 1
fi

python3 -c 'import sys; assert sys.version_info >= (3, 10)' 2>/dev/null || {
  echo "Error: Python 3.10 or newer is required." >&2
  exit 1
}

SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

mkdir -p "$INSTALL_DIR" "$BIN_DIR"

if [ -n "$SCRIPT_DIR" ] && [ -d "$SCRIPT_DIR/../src/agy_sync" ]; then
  echo "Installing agy-sync from local repository..."
  rm -rf "$INSTALL_DIR/agy_sync"
  cp -R "$SCRIPT_DIR/../src/agy_sync" "$INSTALL_DIR/agy_sync"
else
  echo "Downloading agy-sync ($REPO@$REF)..."
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "$TMP_DIR"' EXIT
  TARBALL="https://github.com/$REPO/archive/refs/heads/$REF.tar.gz"
  curl -fsSL "$TARBALL" -o "$TMP_DIR/agy-sync.tar.gz"
  tar -xzf "$TMP_DIR/agy-sync.tar.gz" -C "$TMP_DIR"
  SRC_PKG="$(find "$TMP_DIR" -maxdepth 3 -type d -path '*/src/agy_sync' | head -n 1)"
  if [ -z "$SRC_PKG" ]; then
    echo "Error: failed to locate src/agy_sync in downloaded archive." >&2
    exit 1
  fi
  rm -rf "$INSTALL_DIR/agy_sync"
  cp -R "$SRC_PKG" "$INSTALL_DIR/agy_sync"
fi

cat > "$BIN_DIR/agy-sync" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$INSTALL_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
export PYTHONUTF8=1
exec python3 -m agy_sync -- "\$@"
EOF
chmod 755 "$BIN_DIR/agy-sync"

echo "Installed agy-sync to $BIN_DIR/agy-sync"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    echo ""
    echo "Note: $BIN_DIR is not in your PATH. Add this to your shell profile (~/.bashrc or ~/.zshrc):"
    echo "  export PATH=\"$BIN_DIR:\$PATH\""
    ;;
esac
echo "Verify with: agy-sync --help"
