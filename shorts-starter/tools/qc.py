#!/usr/bin/env python3
"""쇼츠 출고 검사: python3 tools/qc.py {video,loudnorm,encode,kit} ..."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

LIMIT = 10_400_000


def run(*args):
    p = subprocess.run(args, text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(map(str, args[:2]))}: {p.stderr[-800:]}")
    return p.stdout, p.stderr


def probe(path):
    out, _ = run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path))
    return json.loads(out)


def intervals(log, kind, duration):
    if kind == "freeze":
        starts = re.findall(r"freeze_start: ([\d.]+)", log)
        ends = re.findall(r"freeze_end: ([\d.]+)", log)
    elif kind == "black":
        starts = re.findall(r"black_start:([\d.]+)", log)
        ends = re.findall(r"black_end:([\d.]+)", log)
    else:
        starts = re.findall(r"silence_start: ([\d.]+)", log)
        ends = re.findall(r"silence_end: ([\d.]+)", log)
    return [{"start": float(a), "end": float(ends[i]) if i < len(ends) else duration,
             "duration": round((float(ends[i]) if i < len(ends) else duration) - float(a), 3)}
            for i, a in enumerate(starts)]


def measure(path, has_audio=True):
    command = ["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(path),
               "-vf", "blackdetect=d=1:pic_th=0.98:pix_th=0.10,freezedetect=n=-60dB:d=2"]
    if has_audio:
        command += ["-af", "silencedetect=n=-50dB:d=1,ebur128=peak=true:framelog=quiet"]
    _, log = run(*command, "-f", "null", "-")
    if not has_audio:
        return None, None, log
    summary = log.rsplit("Summary:", 1)[-1]
    loud = re.search(r"Integrated loudness:\s*I:\s*([\d.+-]+) LUFS", summary)
    peak = re.search(r"True peak:\s*Peak:\s*([\d.+-]+|[-+]inf) dBFS", summary)
    if not loud or not peak:
        raise RuntimeError("ebur128 음량/true peak 결과를 읽지 못함")
    return float(loud[1]), None if "inf" in peak[1] else float(peak[1]), log


def ssim(a, b):
    _, log = run("ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(a), "-i", str(b),
                 "-filter_complex", "[0:v]scale=1080:1920,setsar=1,setpts=PTS-STARTPTS[x];"
                 "[1:v]scale=1080:1920,setsar=1,setpts=PTS-STARTPTS[y];[x][y]ssim",
                 "-an", "-f", "null", "-")
    match = re.search(r"All:([\d.]+)", log)
    if not match:
        raise RuntimeError("SSIM 결과를 읽지 못함")
    return float(match[1])


def video(path, ref=None):
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError(f"영상 없음: {path}")
    info = probe(path)
    streams = info["streams"]
    v = next((s for s in streams if s["codec_type"] == "video"), None)
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    if not v:
        raise ValueError("영상 스트림 없음")
    duration = float(info["format"]["duration"])
    num, den = map(int, v["avg_frame_rate"].split("/"))
    fps = num / den if den else 0
    loud, peak, log = measure(path, bool(a))
    measures = {"video_codec": v["codec_name"], "audio_codec": a["codec_name"] if a else None,
                "width": v["width"], "height": v["height"], "fps": round(fps, 3),
                "duration_s": round(duration, 3), "size_bytes": path.stat().st_size,
                "lufs": loud, "true_peak_dbtp": peak,
                "freeze": intervals(log, "freeze", duration),
                "black": intervals(log, "black", duration),
                "silence": intervals(log, "silence", duration) if a else [{"start": 0, "end": duration, "duration": round(duration, 3)}]}
    fail, warn = [], []
    if v["codec_name"] != "h264" or not a or a["codec_name"] != "aac":
        fail.append("h264/aac 스트림이 아님")
    if (v["width"], v["height"]) != (1080, 1920) or abs(fps - 30) > 0.01:
        fail.append("1080×1920 30fps가 아님")
    if duration > 60:
        fail.append("길이 60초 초과")
    if loud is None or abs(loud + 14) > 1:
        fail.append(f"음량 {loud:.2f} LUFS (허용 −15~−13)" if loud is not None else "오디오 없음")
    if peak is not None and peak > -1:
        fail.append(f"true peak {peak:.2f} dBTP (상한 −1)")
    for key, label, threshold in (("freeze", "정지", 2), ("black", "검정", 1), ("silence", "무음", 1)):
        warn.extend(f"{label} {item['start']:.2f}~{item['end']:.2f}s ({item['duration']:.2f}s)"
                    for item in measures[key] if item["duration"] > threshold)
    if measures["size_bytes"] > LIMIT:
        warn.append(f"크기 {measures['size_bytes']}B > 10.4MB")
    if ref:
        measures["ssim"] = ssim(path, Path(ref).resolve())
    result = {"file": str(path), "at": datetime.now().astimezone().isoformat(),
              "measures": measures, "fail": fail, "warn": warn}
    qc_path = path.with_suffix(".qc.json")
    if qc_path.exists():
        result = {**json.loads(qc_path.read_text()), **result}
    qc_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"{path.name}: {loud if loud is not None else '없음'} LUFS, TP {peak if peak is not None else '−∞/없음'} dBTP, {duration:.2f}s, {measures['size_bytes']}B")
    if ref:
        print(f"SSIM: {measures['ssim']:.4f}")
    for label, items in (("FAIL", fail), ("WARN", warn)):
        for item in items[:5]:
            print(f"{label}: {item}")
        if len(items) > 5:
            print(f"{label}: 그 외 {len(items)-5}건 (JSON 참조)")
    print(f"결과: {'FAIL' if fail else 'PASS'} · {path.with_suffix('.qc.json')}")
    return 1 if fail else 0


def loudnorm(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if not source.is_file() or target.exists() or source == target:
        raise ValueError("입력 없음 또는 출력 파일이 이미 있음")
    _, log = run("ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(source),
                 "-vn", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-")
    match = re.search(r"\{\s*\"input_i\".*?\}", log, re.S)
    if not match:
        raise RuntimeError("loudnorm 1차 측정 실패")
    stats = json.loads(match[0])
    keys = {"measured_I": "input_i", "measured_TP": "input_tp", "measured_LRA": "input_lra",
            "measured_thresh": "input_thresh"}
    filt = "loudnorm=I=-14:TP=-1.5:LRA=11:" + ":".join(f"{k}={stats[v]}" for k, v in keys.items())
    filt += f":offset={stats['target_offset']}"
    target.parent.mkdir(parents=True, exist_ok=True)
    run("ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(source), "-map", "0:v:0", "-map", "0:a:0",
        "-c:v", "copy", "-af", filt + ":linear=true,aresample=48000", "-c:a", "aac", "-b:a", "192k", str(target))
    return video(target)


def encode(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if not source.is_file() or target.exists() or source == target:
        raise ValueError("입력 없음 또는 출력 파일이 이미 있음")
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.stat().st_size <= LIMIT:
        shutil.copyfile(source, target)
        print(f"재인코딩 불필요: {source.stat().st_size}B · {target}")
        return 0
    run("ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(source), "-c:v", "libx264",
        "-preset", "slow", "-b:v", "1500k", "-maxrate", "1900k", "-bufsize", "3200k",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(target))
    score = ssim(target, source)
    size = target.stat().st_size
    duration_gap = abs(float(probe(target)["format"]["duration"]) - float(probe(source)["format"]["duration"]))
    print(f"인코딩: {size}B, SSIM {score:.4f} · {target}")
    fail = score < 0.97 or size > LIMIT or duration_gap > 0.1
    if fail:
        print("FAIL: SSIM < 0.97, 크기 > 10.4MB 또는 길이 차이 > 0.1초")
    return int(fail)


def kit_text(text, directory):
    errors = []
    videos = re.findall(r"renders/[\w.-]+\.mp4", text)
    if not videos:
        errors.append("영상 파일 참조 없음")
    for name in dict.fromkeys(videos):
        if not (directory / name).is_file():
            errors.append(f"영상 없음: {name}")
    match = re.search(r"^##\s*설명란[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    description = match[1] if match else ""
    if not description:
        errors.append("설명란 없음")
    if not re.search(r"https?://\S+", description):
        errors.append("설명란 사실 출처 URL 없음")
    if not re.search(r"20\d{2}-\d{2}-\d{2}\s*확인", description):
        errors.append("설명란 출처 확인일 없음")
    asset = re.search(r"(?m)^\s*(?:자산:|\[자산\])\s*\n((?:.*\n)*)", description)
    if not asset or not re.search(r"(?m)^\s*-\s+", asset[1]):
        errors.append("설명란 자산·라이선스 줄 없음")
    if not re.search(r"(?m)^##\s*고정\s*댓글", text):
        errors.append("고정 댓글 절 없음")
    if re.search(r"화면\s*크레딧\s*띠|사진\s*크레딧|컷마다\s*출처|ONE.line.credit", text, re.I):
        errors.append("금지된 화면 출처 표기 지시")
    return errors


def kit(path):
    path = Path(path).resolve()
    errors = kit_text(path.read_text(), path.parent)
    print(f"{path.name}: {'FAIL' if errors else 'PASS'}")
    for error in errors:
        print("FAIL:", error)
    return int(bool(errors))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    v = sub.add_parser("video"); v.add_argument("mp4"); v.add_argument("--ref")
    for name in ("loudnorm", "encode"):
        x = sub.add_parser(name); x.add_argument("source"); x.add_argument("target")
    k = sub.add_parser("kit"); k.add_argument("path")
    a = p.parse_args()
    try:
        return {"video": lambda: video(a.mp4, a.ref),
                "loudnorm": lambda: loudnorm(a.source, a.target),
                "encode": lambda: encode(a.source, a.target), "kit": lambda: kit(a.path)}[a.command]()
    except (OSError, ValueError, KeyError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
