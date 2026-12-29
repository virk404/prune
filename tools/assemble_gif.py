#!/usr/bin/env python3
"""Assemble the JPEG frames from tools/capture_demo_gif.js into one compact GIF.

    python tools/assemble_gif.py <framesDir> <out.gif>
        [--fps 12.5] [--width 960] [--colors 256] [--tail-hold 1.1] [--no-ffmpeg]

The timeline is resampled to a steady frame rate. When ffmpeg is on PATH the GIF is
encoded with ffmpeg's palettegen + paletteuse (bayer dithering): sharp text, faithful
accent colours and a small file. Without ffmpeg it falls back to Pillow (median-cut
palette), which works everywhere but shifts bright accent colours slightly.
"""

from __future__ import annotations

import argparse
import bisect
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image


def _timeline(frames_dir: Path, fps: float, tail_hold: float) -> tuple[list[dict], int, list[int]]:
    """Return (captured frames, timeline length, source-frame index for each tick)."""
    meta = json.loads((frames_dir / "frames.json").read_text(encoding="utf-8"))
    shots = meta.get("frames") or []
    if not shots:
        raise ValueError(f"No frames listed in {frames_dir / 'frames.json'}")
    interval = 1.0 / fps
    times = [f["t"] / 1000.0 for f in shots]
    total = times[-1] + max(0.0, tail_hold)
    count = max(2, int(round(total * fps)))
    picks = []
    for i in range(count):
        t = i * interval
        # A captured frame is on screen from the moment it arrived until the next one;
        # t < times[0] holds the first frame.
        idx = bisect.bisect_right(times, t) - 1
        picks.append(min(len(shots) - 1, max(0, idx)))
    return shots, count, picks


def _write_sequence(frames_dir: Path, shots: list[dict], picks: list[int], seq_dir: Path, width: int, height: int) -> None:
    cache: dict[int, Image.Image] = {}
    for i, idx in enumerate(picks):
        if idx not in cache:
            with Image.open(frames_dir / shots[idx]["file"]) as im:
                cache[idx] = im.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
        cache[idx].save(seq_dir / f"f-{i:05d}.png")


def _encode_ffmpeg(seq_dir: Path, out_path: Path, fps: float, colors: int, dither: str) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found")
    dither_opt = f"dither={dither}"
    if dither == "bayer":
        dither_opt += ":bayer_scale=4"
    elif dither == "none":
        dither_opt = "dither=none"
    graph = (
        "[0:v]split[s0][s1];"
        f"[s0]palettegen=max_colors={colors}:stats_mode=full:reserve_transparent=0[p];"
        f"[s1][p]paletteuse={dither_opt}:diff_mode=rectangle"
    )
    cmd = [
        ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps),
        "-i", str(seq_dir / "f-%05d.png"),
        "-filter_complex", graph, "-loop", "0", str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not out_path.is_file():
        raise RuntimeError((result.stderr or "ffmpeg failed").strip()[-400:])


def _encode_pillow(seq_dir: Path, picks: list[int], out_path: Path, interval: float, colors: int) -> None:
    # Merge runs of ticks that show the same captured frame so the GIF need not store repeats.
    runs: list[list[int]] = []  # [first tick, source frame index, how many ticks]
    for tick, idx in enumerate(picks):
        if runs and runs[-1][1] == idx:
            runs[-1][2] += 1
        else:
            runs.append([tick, idx, 1])
    tick_ms = int(round(interval * 1000))
    # Per-frame palettes cost more bytes than ffmpeg's shared palette, so cap them here.
    qcolors = max(16, min(int(colors), 128))
    frames: list[Image.Image] = []
    durations: list[int] = []
    for first_tick, _idx, ticks in runs:
        with Image.open(seq_dir / f"f-{first_tick:05d}.png") as im:
            frames.append(im.convert("RGB").quantize(colors=qcolors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
        durations.append(ticks * tick_ms)
    frames[0].save(
        out_path, format="GIF", save_all=True, append_images=frames[1:],
        duration=durations, loop=0, optimize=True, disposal=1,
    )


def assemble(
    frames_dir: Path,
    out_path: Path,
    fps: float = 12.5,
    width: int = 960,
    colors: int = 256,
    tail_hold: float = 1.1,
    use_ffmpeg: bool = True,
    dither: str = "bayer",
) -> dict:
    frames_dir = Path(frames_dir)
    out_path = Path(out_path)
    meta = json.loads((frames_dir / "frames.json").read_text(encoding="utf-8"))
    src_w, src_h = int(meta["width"]), int(meta["height"])
    height = int(round(width * src_h / src_w))
    shots, count, picks = _timeline(frames_dir, fps, tail_hold)
    interval = 1.0 / fps

    out_path.parent.mkdir(parents=True, exist_ok=True)
    encoder = "pillow"
    with tempfile.TemporaryDirectory(prefix="prune-gif-") as tmp:
        seq_dir = Path(tmp)
        _write_sequence(frames_dir, shots, picks, seq_dir, width, height)
        try:
            if not use_ffmpeg:
                raise RuntimeError("ffmpeg disabled")
            _encode_ffmpeg(seq_dir, out_path, fps, colors, dither)
            encoder = "ffmpeg"
        except RuntimeError as exc:
            if use_ffmpeg and "not found" in str(exc):
                print("  (ffmpeg not found - falling back to Pillow; colours will be slightly softer)")
            elif use_ffmpeg:
                print(f"  (ffmpeg failed: {exc} - falling back to Pillow)")
            _encode_pillow(seq_dir, picks, out_path, interval, colors)

    return {
        "path": str(out_path),
        "bytes": out_path.stat().st_size,
        "width": width,
        "height": height,
        "frames": count,
        "seconds": round(count / fps, 2),
        "colors": colors,
        "fps": fps,
        "encoder": encoder,
        "scores": meta.get("scores", {}),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Assemble captured demo frames into a GIF.")
    parser.add_argument("frames_dir", type=Path)
    parser.add_argument("out_gif", type=Path)
    parser.add_argument("--fps", type=float, default=12.5, help="timeline frame rate (default 12.5)")
    parser.add_argument("--width", type=int, default=960, help="output width in pixels (default 960)")
    parser.add_argument("--colors", type=int, default=256, help="palette size (default 256)")
    parser.add_argument("--tail-hold", type=float, default=1.1, help="extra seconds to hold the last frame")
    parser.add_argument("--dither", default="bayer", choices=["bayer", "sierra2_4a", "none"], help="ffmpeg dithering")
    parser.add_argument("--no-ffmpeg", action="store_true", help="use the Pillow encoder even if ffmpeg is installed")
    args = parser.parse_args(argv)

    info = assemble(
        args.frames_dir, args.out_gif, fps=args.fps, width=args.width, colors=args.colors,
        tail_hold=args.tail_hold, use_ffmpeg=not args.no_ffmpeg, dither=args.dither,
    )
    print(
        f"  wrote {args.out_gif.name}  ({info['width']}x{info['height']}, {info['seconds']}s, "
        f"{info['frames']} frames, {info['bytes'] / (1024 * 1024):.2f} MB, {info['encoder']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
