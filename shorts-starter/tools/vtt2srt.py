#!/usr/bin/env python3
"""YouTube 자동자막 VTT → SRT 변환기 (AutoClip ingest --srt용).

왜 필요한가: YouTube 자동자막 VTT는 '누적형'이다. 한 큐가 앞 문장 전체를 다시 담고
뒤에 새 단어를 붙이며, 0.01초짜리 중복 큐가 끼어 있다. 그대로 SRT로 바꾸면
AutoClip이 모든 줄을 한 화면에 겹쳐 굽는다(실측).

처리: ① 누적 접두어 제거 ② 같은 문장 중복 병합 ③ 최소 길이 0.9초 보정.

사용:
    python3 vtt2srt.py sub.ko.vtt out.srt
    autoclip ingest "<youtube url>" --srt out.srt
"""
import re
import sys

TIME_RE = re.compile(r"(\d\d:\d\d:\d\d\.\d\d\d)\s*-->\s*(\d\d:\d\d:\d\d\.\d\d\d)")
TAG_RE = re.compile(r"<[^>]+>")


def to_sec(t: str) -> float:
    h, m, s = t.split(":")
    s, ms = s.split(".")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def fmt(t: float) -> str:
    ms = int(round((t - int(t)) * 1000))
    t = int(t)
    return f"{t // 3600:02d}:{(t % 3600) // 60:02d}:{t % 60:02d},{ms:03d}"


def parse(raw: str):
    cues = []
    for block in re.split(r"\n\s*\n", raw):
        m = TIME_RE.search(block)
        if not m:
            continue
        lines = [TAG_RE.sub("", ln).strip() for ln in block.split("\n")]
        idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if idx is None:
            continue
        text = " ".join(ln for ln in lines[idx + 1:] if ln).strip()
        if text:
            cues.append([to_sec(m.group(1)), to_sec(m.group(2)), text])
    return cues


def trim_cumulative(cues):
    out, prev = [], ""
    for a, e, text in cues:
        if prev and text.startswith(prev):
            new = text[len(prev):].strip()
        elif prev and prev.startswith(text):
            continue
        else:
            new = text
        prev = text
        if new:
            out.append([a, e, new])
    return out


def merge_and_fix(cues):
    merged = []
    for a, e, text in cues:
        if merged and merged[-1][2] == text:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([a, e, text])
    for i in range(len(merged) - 1):
        if merged[i][1] > merged[i + 1][0]:
            merged[i][1] = merged[i + 1][0]
        if merged[i][1] - merged[i][0] < 0.9:
            merged[i][1] = min(merged[i][0] + 0.9, merged[i + 1][0])
    return merged


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else src.rsplit(".", 1)[0] + ".srt"
    raw = open(src, encoding="utf-8", errors="ignore").read()
    cues = merge_and_fix(trim_cumulative(parse(raw)))
    with open(dst, "w", encoding="utf-8") as f:
        for i, (a, b, text) in enumerate(cues, 1):
            f.write(f"{i}\n{fmt(a)} --> {fmt(b)}\n{text}\n\n")
    print(f"{dst}  cues={len(cues)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
