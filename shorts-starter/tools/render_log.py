#!/usr/bin/env python3
"""Run one render in an episode directory and record its duration and result."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import time


def option(command, *names, default=None):
    for i, word in enumerate(command):
        for name in names:
            if word == name and i + 1 < len(command):
                return command[i + 1]
            if word.startswith(name + "="):
                return word.split("=", 1)[1]
    return default


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    parser.add_argument("--ver", required=True)
    argv = sys.argv[1:] if argv is None else argv
    if "--" not in argv:
        parser.error("put -- before the render command")
    divider = argv.index("--")
    args = parser.parse_args(argv[:divider])
    command = argv[divider + 1:]
    if not command or not args.episode.is_dir():
        parser.error("existing episode directory and a command after -- are required")
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    tick = time.monotonic()
    try:
        rc = subprocess.run(command, cwd=args.episode, check=False).returncode
    except OSError as error:
        print(f"render command could not start: {error}", file=sys.stderr)
        rc = 127
    row = {"start": started, "end": datetime.now().astimezone().isoformat(timespec="seconds"),
           "secs": round(time.monotonic() - tick, 3), "ver": args.ver,
           "quality": option(command, "-q", "--quality", default="looks"),
           "ok": rc == 0, "rc": rc, "out": option(command, "-o", "--output")}
    with (args.episode / "render-runs.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(row, ensure_ascii=False) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main())
