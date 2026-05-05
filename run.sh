#!/usr/bin/env bash
# Path-B one-shot runner for macOS / Linux.
# Detects python3, installs Pillow+hachoir if missing, runs the scanner.
# Forwards all CLI args to scan_iphone_media.py.

set -euo pipefail

TOOL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CALLER_CWD="$PWD"

if ! command -v python3 >/dev/null 2>&1; then
    echo "[error] python3 not found."
    echo
    case "$(uname -s)" in
        Darwin)
            echo "  Install with Homebrew:"
            echo "    /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
            echo "    brew install python"
            ;;
        Linux)
            echo "  Install with your distro package manager:"
            echo "    sudo apt install python3 python3-pip        # Debian/Ubuntu"
            echo "    sudo dnf install python3 python3-pip        # Fedora/RHEL"
            echo "    sudo pacman -S python python-pip            # Arch"
            ;;
    esac
    exit 1
fi

if ! python3 -c "import PIL, hachoir" >/dev/null 2>&1; then
    echo "[setup] installing Pillow and hachoir (first run only) ..."
    python3 -m pip install --upgrade pip >/dev/null 2>&1 || true
    # Try --user first (works without sudo / inside homebrew), fall back to plain
    python3 -m pip install --quiet --user Pillow hachoir 2>/dev/null || \
        python3 -m pip install --quiet --break-system-packages --user Pillow hachoir 2>/dev/null || \
        python3 -m pip install --quiet Pillow hachoir || {
            echo "[error] pip install failed. Check network/proxy."
            exit 1
        }
fi

if [ $# -eq 0 ]; then
    echo "[run] no args given, scanning 2018-04 default window on \$HOME."
    echo "      Tip: pass --year-month YYYY-MM and --include-hidden as needed."
    echo
fi

python3 "$TOOL_DIR/scan_iphone_media.py" "$@"
RC=$?

echo
echo "[done] reports written to: $CALLER_CWD"
exit $RC
