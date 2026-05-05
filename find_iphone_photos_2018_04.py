#!/usr/bin/env python3
"""Backward-compat shim. Real logic moved to scan_iphone_media.py."""
from scan_iphone_media import main

if __name__ == "__main__":
    raise SystemExit(main())
