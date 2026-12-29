#!/usr/bin/env python3
"""Build Prune's release downloads into dist/.

    python tools/build_release.py [--skip-exe] [--no-icon] [--out dist]

What it produces:

  dist/Prune.exe           single-file Windows app (PyInstaller --onefile; includes Python,
                           Pillow and pypdf - no Python needed on the user's PC)
  dist/prune-windows.zip   source package: app, launchers, docs, tests, tools, README, LICENSE
  dist/SHA256SUMS.txt      SHA-256 of the two files above

The exe is deliberately unsigned (no code-signing certificate), so Windows SmartScreen may
show the usual warning on first run. `--skip-exe` rebuilds only the zip and checksums.

Needs for the exe: `pip install pillow pypdf pyinstaller` (Pillow also draws the app icon
from the same leaf as app/static/favicon.svg). The zip and checksums need only Python.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib import __version__ as VERSION  # noqa: E402

APP_NAME = "Prune"
ZIP_ROOT = "prune"

# Everything the source zip is allowed to contain. An allowlist (not an exclude list) so
# local scratch files, state/, demo/ and notes never leak into a release.
TOP_FILES = [
    "prune.py",
    "Setup.cmd",
    "Prune.cmd",
    "PruneCLI.cmd",
    "START-HERE.txt",
    "README.md",
    "CHANGELOG.md",
    "CREDITS.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "requirements-optional.txt",
    ".gitignore",
]
TOP_DIRS = ["app", "lib", "tests", "tools", "docs", ".github"]
SKIP_DIRS = {
    "__pycache__", "state", "demo", "dist", "build", ".git", ".venv", "venv",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".idea", ".vscode",
}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".pyd", ".log", ".tmp"}

VERSION_INFO = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={v4},
    prodvers={v4},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', 'virk404'),
        StringStruct('FileDescription', 'Prune - clean up your digital life, privately.'),
        StringStruct('FileVersion', '{version}'),
        StringStruct('InternalName', 'Prune'),
        StringStruct('LegalCopyright', 'MIT License'),
        StringStruct('OriginalFilename', 'Prune.exe'),
        StringStruct('ProductName', 'Prune'),
        StringStruct('ProductVersion', '{version}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def version_quad(version: str) -> tuple[int, int, int, int]:
    parts = []
    for piece in version.split(".")[:4]:
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits or 0))
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts)  # type: ignore[return-value]


# --- app icon (same leaf as app/static/favicon.svg) -------------------------------------

def _cubic(p0, p1, p2, p3, steps=48):
    points = []
    for i in range(1, steps + 1):
        t = i / steps
        u = 1 - t
        x = u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0]
        y = u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1]
        points.append((x, y))
    return points


def _stroke(draw, points, width, fill):
    radius = width / 2.0
    for x, y in points:
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        draw.line((x1, y1, x2, y2), fill=fill, width=int(round(width)))
        # Round the joints so thick strokes have no notches.
        for x, y in ((x1, y1), (x2, y2)):
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)


def make_icon(ico_path: Path) -> bool:
    """Draw a 256px RGBA icon from favicon.svg's leaf and save a multi-size .ico."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        print("  ! Pillow not found - building without a custom icon")
        return False

    size = 1024  # draw big, then downsample for clean edges
    scale = size / 64.0
    bg = (15, 20, 24, 255)       # #0f1418
    leaf = (123, 224, 143, 255)  # #7be08f
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    radius = 16 * scale
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=bg)

    def s(p):
        return (p[0] * scale, p[1] * scale)

    # Leaf body: M15 41 c0-15 10-25 34-27 c0 20 -11 31 -26 31 c-3 0 -6 -1 -8 -4 z
    start = (15.0, 41.0)
    outline = [s(start)]
    cur = start
    for c1, c2, end in (
        ((0, -15), (10, -25), (34, -27)),
        ((0, 20), (-11, 31), (-26, 31)),
        ((-3, 0), (-6, -1), (-8, -4)),
    ):
        seg = _cubic(cur, (cur[0] + c1[0], cur[1] + c1[1]), (cur[0] + c2[0], cur[1] + c2[1]),
                     (cur[0] + end[0], cur[1] + end[1]))
        outline.extend(s(p) for p in seg)
        cur = (cur[0] + end[0], cur[1] + end[1])
    draw.polygon(outline, fill=leaf)

    # Stem and two veins are cut in the background colour, like the favicon.
    def curve(cur, c1, c2, end):
        pts = _cubic((0, 0), c1, c2, end)
        return [s((cur[0] + x, cur[1] + y)) for x, y in pts]

    _stroke(draw, [s((13.0, 53.0))] + curve((13.0, 53.0), (8, -12), (18, -20), (30, -26)), 4 * scale, bg)
    _stroke(draw, [s((25.0, 39.0))] + curve((25.0, 39.0), (4, -1), (8, -3), (11, -6)), 2.6 * scale, bg)
    _stroke(draw, [s((29.0, 33.0))] + curve((29.0, 33.0), (1, -4), (3, -7), (6, -9)), 2.6 * scale, bg)

    sizes = [16, 24, 32, 48, 64, 128, 256]
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    img.resize((256, 256), Image.Resampling.LANCZOS).save(ico_path, format="ICO", sizes=[(n, n) for n in sizes])
    return True


# --- exe ---------------------------------------------------------------------------------

def build_exe(dist_dir: Path, build_dir: Path, icon: Path | None) -> Path:
    exe = dist_dir / f"{APP_NAME}.exe"
    if exe.exists():
        exe.unlink()

    version_file = build_dir / "version_info.txt"
    version_file.write_text(
        VERSION_INFO.format(v4=version_quad(VERSION), version=VERSION), encoding="utf-8"
    )

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile",
        "--name", APP_NAME,
        "--add-data", f"{ROOT / 'app' / 'static'}{os.pathsep}app/static",
        "--exclude-module", "tkinter",
        "--exclude-module", "unittest",
        "--exclude-module", "pydoc",
        "--distpath", str(dist_dir),
        "--workpath", str(build_dir / "pyinstaller"),
        "--specpath", str(build_dir / "pyinstaller"),
        "--version-file", str(version_file),
        "--log-level", "WARN",
    ]
    if icon is not None:
        cmd += ["--icon", str(icon)]
    cmd.append(str(ROOT / "prune.py"))

    print("  running PyInstaller (onefile; this takes a minute)…")
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode != 0 or not exe.is_file():
        raise SystemExit("PyInstaller failed. Install it with: python -m pip install pyinstaller")
    print(f"  built {exe.relative_to(ROOT)}  ({exe.stat().st_size / (1024 * 1024):.1f} MB)")

    probe = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=120)
    got = (probe.stdout or probe.stderr or "").strip()
    print(f"  {exe.name} --version -> {got}")
    if f"Prune {VERSION}" not in got:
        raise SystemExit(f"The built exe did not report Prune {VERSION} (got: {got!r})")
    return exe


# --- source zip --------------------------------------------------------------------------

def _zip_entries() -> list[Path]:
    entries: list[Path] = []
    for name in TOP_FILES:
        path = ROOT / name
        if not path.is_file():
            raise SystemExit(f"Missing release file: {name}")
        entries.append(path)
    for name in TOP_DIRS:
        base = ROOT / name
        if not base.is_dir():
            raise SystemExit(f"Missing release folder: {name}")
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(base)
            if any(part in SKIP_DIRS for part in rel.parts[:-1]):
                continue
            if path.name in SKIP_NAMES or path.suffix.lower() in SKIP_SUFFIXES:
                continue
            entries.append(path)
    return entries


def build_zip(dist_dir: Path) -> Path:
    out = dist_dir / "prune-windows.zip"
    entries = _zip_entries()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in entries:
            arcname = f"{ZIP_ROOT}/{path.relative_to(ROOT).as_posix()}"
            zf.write(path, arcname)
    print(f"  wrote {out.name}  ({len(entries)} files, {out.stat().st_size / (1024 * 1024):.1f} MB)")
    return out


def write_checksums(dist_dir: Path, files: list[Path]) -> Path:
    out = dist_dir / "SHA256SUMS.txt"
    lines = [f"{sha256_of(path)}  {path.name}" for path in files if path.is_file()]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    for line in lines:
        print(f"  sha256 {line.split()[0][:16]}…  {line.split()[-1]}")
    print(f"  wrote {out.name}")
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build Prune.exe, prune-windows.zip and SHA256SUMS.txt")
    parser.add_argument("--out", type=Path, default=ROOT / "dist", help="output folder (default dist/)")
    parser.add_argument("--skip-exe", action="store_true", help="keep the existing dist/Prune.exe and rebuild zip + checksums")
    parser.add_argument("--no-icon", action="store_true", help="build the exe without the generated app icon")
    args = parser.parse_args(argv)

    dist_dir = args.out.resolve()
    build_dir = ROOT / "build"
    dist_dir.mkdir(parents=True, exist_ok=True)
    build_dir.mkdir(parents=True, exist_ok=True)
    print(f"Building Prune {VERSION} into {dist_dir}")

    exe = dist_dir / f"{APP_NAME}.exe"
    if not args.skip_exe:
        # Never ship scratch state from a previous manual test run.
        leftover_state = dist_dir / "state"
        if leftover_state.exists():
            shutil.rmtree(leftover_state, ignore_errors=True)
        icon = None
        if not args.no_icon:
            ico_path = build_dir / "icon.ico"
            if make_icon(ico_path):
                icon = ico_path
        exe = build_exe(dist_dir, build_dir, icon)
    elif not exe.is_file():
        raise SystemExit("--skip-exe was given but dist/Prune.exe does not exist yet.")

    archive = build_zip(dist_dir)
    write_checksums(dist_dir, [exe, archive])
    print("Done. Attach Prune.exe, prune-windows.zip and SHA256SUMS.txt to the GitHub release.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
