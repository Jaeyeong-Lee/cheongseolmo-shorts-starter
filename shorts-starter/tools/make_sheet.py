#!/usr/bin/env python3
"""Make a labelled stills sheet from a HyperFrames episode."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

FONT = next((path for path in (Path("/System/Library/Fonts/AppleSDGothicNeo.ttc"),
                               Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")) if path.exists()), None)


def run(command, cwd=None, timeout=None):
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False, timeout=timeout)


def times(args):
    if args.timetable:
        rows = json.loads(args.timetable.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ValueError("timetable must be a list")
        rows = [(float(row["t"]), str(row.get("scene", ""))) for row in rows]
    else:
        rows = [(float(value), "") for value in args.times.split(",")]
    if not rows or any(not math.isfinite(t) or t < 0 for t, _ in rows):
        raise ValueError("times must be non-negative finite seconds")
    return rows


def source_video(episode, ver):
    videos = [p for p in (episode / "renders").glob("*.mp4") if "upload" not in p.stem]
    if ver:
        videos = [p for p in videos if ver in p.stem]
    videos.sort(key=lambda p: ("draft" in p.stem, p.stat().st_mtime), reverse=True)
    if not videos:
        raise ValueError("snapshot unavailable and no matching render exists in renders/")
    return videos[0]


def frames(episode, rows, ver, scratch):
    captured = []
    for i, (t, _) in enumerate(rows):
        folder = scratch / f"snapshot-{i}"
        try:
            result = run(["npx", "hyperframes@0.10.23", "snapshot",
                          "--at", str(t), "--output", str(folder)], cwd=episode, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            captured = []
            break
        found = list(folder.rglob("*.png")) if result.returncode == 0 else []
        if not found:
            captured = []
            break
        captured.append(found[0])
    if captured:
        return captured, "snapshot"
    video = source_video(episode, ver)
    for i, (t, _) in enumerate(rows):
        path = scratch / f"source-{i:03d}.png"
        result = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", str(t),
                      "-i", str(video), "-frames:v", "1", "-y", str(path)])
        if result.returncode or not path.exists():
            raise ValueError(f"frame extraction failed at {t:g}s: {result.stderr.strip()}")
        captured.append(path)
    return captured, str(video.relative_to(episode))


def make_sheet(episode, rows, ver, out):
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"stills-{ver or 'latest'}"
    with tempfile.TemporaryDirectory() as temp:
        scratch = Path(temp)
        sources, method = frames(episode, rows, ver, scratch)
        for i, ((t, scene), source) in enumerate(zip(rows, sources)):
            label = scratch / f"label-{i:03d}.txt"
            label.write_text(f"{t:g}s  {scene}".strip(), encoding="utf-8")
            font = f"fontfile={FONT}:" if FONT else ""
            result = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(source),
                          "-vf", f"scale=360:-2,pad=iw:ih+42:0:42:black,drawtext={font}textfile={label}:fontcolor=white:fontsize=23:x=12:y=8",
                          "-frames:v", "1", "-y", str(scratch / f"tile-{i:03d}.jpg")])
            if result.returncode:
                raise ValueError(f"label failed: {result.stderr.strip()}")
        cols = min(3, len(rows))
        result = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-framerate", "1", "-i",
                      str(scratch / "tile-%03d.jpg"), "-vf", f"tile={cols}x{math.ceil(len(rows) / cols)}",
                      "-frames:v", "1", "-y", str(target.with_suffix(".jpg"))])
        if result.returncode or not target.with_suffix(".jpg").exists():
            raise ValueError(f"sheet assembly failed: {result.stderr.strip()}")
    lines = [f"# Stills {ver or 'latest'}", "", f"Source: {method}", "", "| Time | Scene |", "|---:|---|"]
    lines += [f"| {t:g}s | {scene.replace('|', '&#124;')} |" for t, scene in rows]
    target.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target.with_suffix(".jpg")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--times")
    source.add_argument("--timetable", type=Path)
    parser.add_argument("--ver")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        episode = args.episode.resolve()
        if not episode.is_dir():
            raise ValueError(f"no episode directory: {episode}")
        print(make_sheet(episode, times(args), args.ver, args.out or episode / "renders"))
        return 0
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
