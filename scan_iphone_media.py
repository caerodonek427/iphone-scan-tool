#!/usr/bin/env python3
"""
scan_iphone_media.py

Cross-platform (Windows / macOS / Linux) scanner that looks for photos and
videos taken by Apple iPhone devices within a configurable time window.

Matching rules (a file is reported if EITHER of these matches AND the
capture time falls in the window):
  1) EXIF Make contains "apple" or Model contains "iphone" (images).
  2) Video metadata "Make" / "Com.Apple.*" tags indicate Apple, OR the
     container is a .mov/.heic (strong Apple hint) with a plausible
     capture time.

For files without trustworthy capture metadata we fall back to the file
system mtime, but we ONLY report them if the extension is one of the
typical iPhone ones (.heic .mov) so we don't drown the user in random
jpegs whose EXIF was stripped.

Usage:
    python scan_iphone_media.py [--root DIR]... [--year-month 2018-04]
                                [--days-slack 15] [--include-hidden]
                                [--out-json PATH] [--out-txt PATH]

Default roots: every fixed drive on Windows, $HOME on mac/linux.

No network access. Uses Pillow (preferred) + hachoir (for video/mov) when
available, with graceful degradation.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import platform
import re
import string
import sys
import time
from pathlib import Path
from typing import Iterable, Iterator, Optional

# ----- optional deps -------------------------------------------------------
try:
    from PIL import Image, ExifTags  # type: ignore
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False

try:
    from hachoir.parser import createParser  # type: ignore
    from hachoir.metadata import extractMetadata  # type: ignore
    _HAS_HACHOIR = True
except Exception:
    _HAS_HACHOIR = False


IMAGE_EXTS = {".jpg", ".jpeg", ".heic", ".heif", ".png", ".tif", ".tiff"}
VIDEO_EXTS = {".mov", ".mp4", ".m4v", ".3gp", ".hevc"}
APPLE_STRONG_EXTS = {".heic", ".heif", ".mov"}  # iPhone signature formats

# System / tooling dirs we never descend into regardless of --include-hidden
SKIP_DIR_NAMES = {
    # Windows system
    "$recycle.bin", "system volume information", "windows", "windows.old",
    "$windows.~bt", "$windows.~ws", "programdata", "program files",
    "program files (x86)", "appdata",
    # XP-era junction points that loop into AppData
    "documents and settings", "local settings", "application data",
    "recent", "sendto", "printhood", "nethood", "templates", "cookies",
    "my documents",
    # SCM / package / build / IDE
    "node_modules", ".git", ".svn", ".hg",
    ".gradle", ".m2", ".android", ".cache", ".venv", "venv", "env",
    "__pycache__", "build", "out", "target", "dist", ".idea", ".vscode",
    ".tox", ".pytest_cache", ".mypy_cache",
    # our own dev playgrounds known to not host iPhone photos
    "platform-tools", "gradle-home", "home-claude-setup",
}

# Dot-prefixed dirs that are guaranteed to NOT contain user media.
# These are skipped even when --include-hidden is on.
HIDDEN_DIRS_ALWAYS_SKIP = {
    # macOS system metadata
    ".spotlight-v100", ".fseventsd", ".documentrevisions-v100",
    ".temporaryitems", ".trashes", ".apdisk", ".vol",
    # Linux / XDG
    ".local", ".config", ".cache",
    # editors / shells
    ".zsh_sessions", ".bash_sessions",
}

MAX_PATH_DEPTH = 25   # prune anything deeper (Windows junction recursion guard)

# ----- helpers -------------------------------------------------------------

def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def parse_window(year_month: str, slack_days: int) -> tuple[dt.datetime, dt.datetime]:
    y, m = [int(x) for x in year_month.split("-", 1)]
    center_start = dt.datetime(y, m, 1)
    if m == 12:
        next_month = dt.datetime(y + 1, 1, 1)
    else:
        next_month = dt.datetime(y, m + 1, 1)
    center_end = next_month - dt.timedelta(seconds=1)
    lo = center_start - dt.timedelta(days=slack_days)
    hi = center_end + dt.timedelta(days=slack_days)
    return lo, hi


def default_roots() -> list[Path]:
    sysname = platform.system().lower()
    if sysname == "windows":
        roots: list[Path] = []
        for letter in string.ascii_uppercase:
            p = Path(f"{letter}:/")
            try:
                if p.exists():
                    roots.append(p)
            except OSError:
                pass
        return roots
    home = Path(os.path.expanduser("~"))
    return [home]


def iter_files(roots: Iterable[Path], include_hidden: bool = False) -> Iterator[Path]:
    WIN_LEGACY_JUNCTIONS = {
        "all users", "default user", "my documents",
        "application data", "local settings", "cookies",
        "nethood", "printhood", "recent", "sendto", "templates",
        "documents and settings",
    }
    for root in roots:
        root_str = str(root)
        root_depth = root_str.count(os.sep)
        try:
            walker = os.walk(root, followlinks=False, onerror=lambda e: None)
        except TypeError:
            walker = os.walk(root, followlinks=False)
        for dirpath, dirnames, filenames in walker:
            depth = dirpath.count(os.sep) - root_depth
            if depth >= MAX_PATH_DEPTH:
                dirnames[:] = []
                continue
            segs = [s.lower() for s in dirpath.replace("/", "\\").split("\\") if s]
            if any(s in SKIP_DIR_NAMES for s in segs):
                dirnames[:] = []
                continue
            if any(s in WIN_LEGACY_JUNCTIONS for s in segs):
                dirnames[:] = []
                continue
            if any(s in HIDDEN_DIRS_ALWAYS_SKIP for s in segs):
                dirnames[:] = []
                continue
            pruned = []
            for d in dirnames:
                low = d.lower()
                if low in SKIP_DIR_NAMES or low in WIN_LEGACY_JUNCTIONS:
                    continue
                if low in HIDDEN_DIRS_ALWAYS_SKIP:
                    continue
                # Dot-prefixed filtering: skip by default, allow when include_hidden
                if low.startswith(".") and not include_hidden:
                    continue
                full = os.path.join(dirpath, d)
                if len(full) > 240:
                    continue
                pruned.append(d)
            dirnames[:] = pruned
            for name in filenames:
                # Hidden file filtering: by default skip dot-prefix, but always
                # allow the extension-whitelisted media names (covers `.DS_Store`
                # implicitly since it's not in IMAGE/VIDEO_EXTS anyway).
                if not include_hidden and name.startswith(".") and not name.lower() in (".ds_store",):
                    # If a media file is literally named `.something.jpg`, that
                    # is extremely rare but legitimate — let --include-hidden
                    # pick it up. Default behavior stays strict.
                    continue
                ext = os.path.splitext(name)[1].lower()
                if ext in IMAGE_EXTS or ext in VIDEO_EXTS:
                    full = os.path.join(dirpath, name)
                    if len(full) > 240:
                        continue
                    yield Path(full)


# ----- exif / metadata readers --------------------------------------------

_DATE_KEYS_IMAGE = ("DateTimeOriginal", "DateTimeDigitized", "DateTime")


def _exif_to_dt(value: object) -> Optional[dt.datetime]:
    if not value:
        return None
    s = str(value).strip()
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d %H:%M:%S.%f"):
        try:
            return dt.datetime.strptime(s.split("+")[0].split("Z")[0], fmt)
        except ValueError:
            continue
    return None


def read_image_metadata(path: Path) -> dict:
    out = {"capture_time": None, "make": "", "model": "", "source": ""}
    if not _HAS_PIL:
        return out
    try:
        with Image.open(path) as img:
            exif = img.getexif() if hasattr(img, "getexif") else None
            if not exif:
                return out
            data = {}
            for tag_id, val in exif.items():
                tag = ExifTags.TAGS.get(tag_id, tag_id)
                data[tag] = val
            out["make"] = str(data.get("Make", "") or "").strip()
            out["model"] = str(data.get("Model", "") or "").strip()
            for key in _DATE_KEYS_IMAGE:
                if key in data:
                    dto = _exif_to_dt(data.get(key))
                    if dto:
                        out["capture_time"] = dto
                        out["source"] = f"exif:{key}"
                        break
    except Exception:
        pass
    return out


_HACHOIR_APPLE_HINTS = ("apple", "iphone", "com.apple")


def read_video_metadata(path: Path) -> dict:
    out = {"capture_time": None, "make": "", "model": "", "source": ""}
    if not _HAS_HACHOIR:
        return out
    parser = None
    try:
        parser = createParser(str(path))
        if not parser:
            return out
        meta = extractMetadata(parser)
        if not meta:
            return out
        try:
            created = meta.get("creation_date")
            if created:
                if isinstance(created, dt.datetime):
                    out["capture_time"] = created
                else:
                    try:
                        out["capture_time"] = dt.datetime.fromisoformat(str(created))
                    except Exception:
                        pass
                if out["capture_time"]:
                    out["source"] = "video:creation_date"
        except (ValueError, KeyError):
            pass
        text = ""
        try:
            text = "\n".join(meta.exportPlaintext())
        except Exception:
            pass
        low = text.lower()
        if any(h in low for h in _HACHOIR_APPLE_HINTS):
            out["make"] = "Apple"
            out["model"] = out["model"] or "iPhone?"
        if not out["capture_time"]:
            m = re.search(r"(20\d{2})[-:/](\d{2})[-:/](\d{2})[ T](\d{2}):(\d{2}):(\d{2})", text)
            if m:
                try:
                    out["capture_time"] = dt.datetime(*[int(x) for x in m.groups()])
                    out["source"] = "video:text-regex"
                except ValueError:
                    pass
    except Exception:
        pass
    finally:
        if parser is not None:
            try:
                parser.close()
            except Exception:
                pass
    return out


def is_apple_by_meta(md: dict) -> bool:
    blob = f"{md.get('make','')} {md.get('model','')}".lower()
    return ("apple" in blob) or ("iphone" in blob)


# ----- main scan -----------------------------------------------------------

def scan(
    roots: list[Path],
    window: tuple[dt.datetime, dt.datetime],
    include_hidden: bool = False,
    progress_every: int = 2000,
) -> tuple[list[dict], dict]:
    lo, hi = window
    hits: list[dict] = []
    counters = {
        "scanned": 0,
        "images": 0,
        "videos": 0,
        "window_candidates": 0,
        "apple_hits": 0,
        "apple_ext_fallback": 0,
        "errors": 0,
        "started": time.time(),
    }
    last_log = counters["started"]

    for path in iter_files(roots, include_hidden=include_hidden):
        counters["scanned"] += 1
        ext = path.suffix.lower()
        is_image = ext in IMAGE_EXTS
        is_video = ext in VIDEO_EXTS
        if is_image:
            counters["images"] += 1
        if is_video:
            counters["videos"] += 1

        now = time.time()
        if now - last_log > 5 or counters["scanned"] % progress_every == 0:
            msg = (
                f"[scan] {counters['scanned']:>7} files "
                f"(img {counters['images']}, vid {counters['videos']}) "
                f"-> hits {counters['apple_hits']+counters['apple_ext_fallback']} "
                f"cur={path}"
            )
            log(msg[:220])
            last_log = now

        try:
            st = path.stat()
        except OSError:
            counters["errors"] += 1
            continue

        mtime = dt.datetime.fromtimestamp(st.st_mtime)
        ctime = dt.datetime.fromtimestamp(st.st_ctime)

        two_years = dt.timedelta(days=730)
        if (mtime < lo - two_years and ctime < lo - two_years) or (
            mtime > hi + two_years and ctime > hi + two_years
        ):
            continue

        md = {"capture_time": None, "make": "", "model": "", "source": ""}
        try:
            if is_image:
                md = read_image_metadata(path)
            elif is_video:
                md = read_video_metadata(path)
        except Exception:
            counters["errors"] += 1

        cap = md.get("capture_time")
        effective = cap or mtime
        if not (lo <= effective <= hi):
            continue
        counters["window_candidates"] += 1

        apple = is_apple_by_meta(md)
        apple_fallback = False
        if not apple and ext in APPLE_STRONG_EXTS:
            apple_fallback = True

        if not (apple or apple_fallback):
            continue

        if apple:
            counters["apple_hits"] += 1
        else:
            counters["apple_ext_fallback"] += 1

        hits.append({
            "path": str(path),
            "kind": "image" if is_image else "video",
            "ext": ext,
            "size_bytes": st.st_size,
            "capture_time": cap.isoformat() if cap else None,
            "mtime": mtime.isoformat(),
            "ctime": ctime.isoformat(),
            "make": md.get("make", ""),
            "model": md.get("model", ""),
            "source": md.get("source", ""),
            "apple_match": "meta" if apple else "ext-fallback",
        })

    counters["elapsed_sec"] = round(time.time() - counters["started"], 1)
    return hits, counters


# ----- output --------------------------------------------------------------

def write_outputs(
    hits: list[dict],
    counters: dict,
    out_json: Path,
    out_txt: Path,
    out_csv: Path,
    window: tuple[dt.datetime, dt.datetime],
    roots: list[Path],
) -> None:
    lo, hi = window
    payload = {
        "generated_at": dt.datetime.now().isoformat(),
        "window_start": lo.isoformat(),
        "window_end": hi.isoformat(),
        "roots": [str(r) for r in roots],
        "counters": counters,
        "hits": hits,
    }
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "path", "kind", "ext", "capture_time", "mtime", "make",
            "model", "apple_match", "size_bytes",
        ])
        for h in hits:
            w.writerow([
                h["path"], h["kind"], h["ext"], h["capture_time"] or "",
                h["mtime"], h["make"], h["model"], h["apple_match"],
                h["size_bytes"],
            ])

    lines = []
    lines.append("iPhone photo/video scan report")
    lines.append("=" * 60)
    lines.append(f"window: {lo.date()} ~ {hi.date()}")
    lines.append(f"roots : {', '.join(str(r) for r in roots)}")
    lines.append("")
    lines.append("counters:")
    for k, v in counters.items():
        lines.append(f"  {k:>20}: {v}")
    lines.append("")
    lines.append(f"TOTAL hits: {len(hits)}")
    lines.append("")
    if hits:
        hits_sorted = sorted(hits, key=lambda h: (h["capture_time"] or h["mtime"]))
        for h in hits_sorted:
            t = h["capture_time"] or ("mtime:" + h["mtime"])
            lines.append(
                f"- [{h['apple_match']:>12}] {h['kind']:>5} {t}  "
                f"{h['make']!r:<10} {h['model']!r:<20}  {h['path']}"
            )
    out_txt.write_text("\n".join(lines), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", default=None,
                    help="scan root (repeatable). Default: all fixed drives on Windows / $HOME on mac/linux")
    ap.add_argument("--year-month", default="2018-04", help="target year-month, format YYYY-MM")
    ap.add_argument("--days-slack", type=int, default=15, help="days to extend before/after the month")
    ap.add_argument("--include-hidden", action="store_true",
                    help="descend into dot-prefixed directories and read dot-prefixed files")
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--out-txt", default=None)
    ap.add_argument("--out-csv", default=None)
    args = ap.parse_args(argv)

    window = parse_window(args.year_month, args.days_slack)
    if args.root:
        roots = [Path(r) for r in args.root]
    else:
        roots = default_roots()

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    default_dir = Path(os.getcwd())
    out_json = Path(args.out_json) if args.out_json else default_dir / f"iphone_scan_{args.year_month}_{stamp}.json"
    out_txt = Path(args.out_txt) if args.out_txt else default_dir / f"iphone_scan_{args.year_month}_{stamp}.txt"
    out_csv = Path(args.out_csv) if args.out_csv else default_dir / f"iphone_scan_{args.year_month}_{stamp}.csv"

    log(f"[start] python={sys.version.split()[0]} os={platform.system()} PIL={_HAS_PIL} hachoir={_HAS_HACHOIR}")
    log(f"[start] window={window[0]} ~ {window[1]} include_hidden={args.include_hidden}")
    log(f"[start] roots={roots}")

    hits, counters = scan(roots, window, include_hidden=args.include_hidden)
    write_outputs(hits, counters, out_json, out_txt, out_csv, window, roots)

    log(f"[done] hits={len(hits)} elapsed={counters['elapsed_sec']}s")
    log(f"[done] json={out_json}")
    log(f"[done] txt ={out_txt}")
    log(f"[done] csv ={out_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
