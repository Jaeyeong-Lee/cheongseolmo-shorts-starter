#!/usr/bin/env python3
"""One-take Gemini narration: generate a take, then split and assemble it offline."""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np


def config(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("sentences", "model", "voice", "tempo", "gap"):
        if key not in data:
            raise ValueError(f"설정에 {key} 없음")
    lines = data["sentences"]
    if not isinstance(lines, list) or not lines or any(not isinstance(s, str) or not s.strip() for s in lines):
        raise ValueError("sentences는 빈 문장이 없는 문자열 목록이어야 함")
    if not isinstance(data["model"], str) or not re.fullmatch(r"[A-Za-z0-9._-]+", data["model"]):
        raise ValueError("model 형식 오류")
    if not isinstance(data["voice"], str) or not data["voice"].strip():
        raise ValueError("voice 형식 오류")
    if any(isinstance(data[key], bool) or not isinstance(data[key], (int, float)) for key in ("tempo", "gap")):
        raise ValueError("tempo/gap은 숫자여야 함")
    if not 0.5 <= data["tempo"] <= 2.0 or not 0 <= data["gap"] <= 2:
        raise ValueError("tempo/gap 범위 오류")
    for key in ("lead", "tail", "silence_min", "silence_merge", "boundary_pre", "boundary_post", "last_trim"):
        if key in data and (isinstance(data[key], bool) or not isinstance(data[key], (int, float)) or not 0 <= data[key] <= 2):
            raise ValueError(f"{key} 범위 오류")
    if "internal_silence_keep" in data and (isinstance(data["internal_silence_keep"], bool) or not isinstance(data["internal_silence_keep"], (int, float)) or not 0 <= data["internal_silence_keep"] <= 2):
        raise ValueError("internal_silence_keep 범위 오류")
    order = data.get("take_order", list(range(len(lines))))
    if not isinstance(order, list) or any(type(i) is not int for i in order) or sorted(order) != list(range(len(lines))):
        raise ValueError("take_order는 문장 인덱스의 순열이어야 함")
    if not isinstance(data.get("gap_after_last", False), bool):
        raise ValueError("gap_after_last는 true/false여야 함")
    return data


def get_key():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ValueError("GEMINI_API_KEY 환경변수가 비어 있음")
    return key


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def tts_once(cfg):
    body = {
        "contents": [{"parts": [{"text": "\n\n".join(cfg["sentences"])}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": cfg["voice"]}}},
        },
    }
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['model']}:generateContent",
        json.dumps(body).encode("utf-8"),
        {"Content-Type": "application/json", "x-goog-api-key": get_key()},
    )
    with urllib.request.urlopen(req, timeout=180) as response:
        result = json.load(response)
    try:
        inline = result["candidates"][0]["content"]["parts"][0]["inlineData"]
        audio = base64.b64decode(inline["data"])
    except (KeyError, IndexError, ValueError) as exc:
        raise ValueError("TTS 응답에 오디오 없음") from exc
    if audio[:4] != b"RIFF":
        match = re.search(r"rate=(\d+)", inline.get("mimeType", ""))
        rate = int(match.group(1)) if match else 24000
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(audio)
        audio = buffer.getvalue()
    return audio


def tts(cfg, take, choice_path):
    if take.exists():
        raise ValueError(f"원테이크 보존: 이미 존재함: {take}")
    choice = {"model": cfg["model"], "voice": cfg["voice"], "file": str(take.resolve()), "requests": 0,
              "sentences": len(cfg["sentences"])}
    if choice_path.exists():
        old = json.loads(choice_path.read_text(encoding="utf-8"))
        if old.get("model") != cfg["model"] or old.get("voice") != cfg["voice"]:
            raise ValueError("기존 tts_choice와 모델/목소리 다름 — 혼합 중단")
        choice["requests"] = int(old.get("requests", 0))
    if choice["requests"] >= 3:
        raise ValueError("TTS 요청 상한 3회 도달")
    for attempt in range(choice["requests"], 3):
        choice["requests"] = attempt + 1
        write_json(choice_path, choice)
        try:
            audio = tts_once(cfg)
            with wave.open(io.BytesIO(audio), "rb") as wav:
                if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
                    raise ValueError("TTS WAV는 mono s16이어야 함")
                choice["raw_sec"] = round(wav.getnframes() / wav.getframerate(), 3)
            take.parent.mkdir(parents=True, exist_ok=True)
            with take.open("xb") as out:
                out.write(audio)
            choice["sha256"] = hashlib.sha256(audio).hexdigest()
            write_json(choice_path, choice)
            return
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 2:
                time.sleep(70)
                continue
            raise ValueError(f"TTS HTTP {exc.code}") from exc
    raise ValueError("TTS 요청 실패")


def detect_silences(take, minimum=0.25, merge=0.15):
    proc = subprocess.run(
        ["ffmpeg", "-i", str(take), "-af", f"silencedetect=noise=-38dB:d={minimum}", "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr[-1000:])
    starts = [float(v) for v in re.findall(r"silence_start: ([\d.]+)", proc.stderr)]
    ends = [float(v) for v in re.findall(r"silence_end: ([\d.]+)", proc.stderr)]
    silences = []
    for start, end in zip(starts, ends):
        if silences and start - silences[-1][1] < merge:
            silences[-1][1] = end
        else:
            silences.append([start, end])
    return silences


def read_wav(path):
    with wave.open(str(path), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != "NONE":
            raise ValueError("입력은 mono 16-bit PCM WAV여야 함")
        sr = wav.getframerate()
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return samples, sr


def split_dp(samples, sr, silences, lines, last_trim=0.05):
    n = len(lines)
    total = len(samples) / sr
    inner = [s for s in silences if s[0] > 0.5 and s[1] < total - 0.3]
    if len(inner) < n - 1:
        raise ValueError(f"문장 수 불일치: 필요한 경계 {n-1}, 감지한 경계 {len(inner)}")
    lead = silences[0][1] if silences and silences[0][0] < 0.05 else 0.0
    if n == 1:
        return [(lead, total - last_trim)]
    weights = np.cumsum([len(s.replace(" ", "")) for s in lines])[:-1] / sum(len(s.replace(" ", "")) for s in lines)
    expected = lead + weights * (total - lead)
    m = len(inner)
    cost = [[abs((s[0] + s[1]) / 2 - expected[k]) / 2 - (s[1] - s[0]) for s in inner] for k in range(n - 1)]
    best = [[float("inf")] * m for _ in range(n - 1)]
    prev = [[-1] * m for _ in range(n - 1)]
    for j in range(m):
        best[0][j] = cost[0][j]
    for k in range(1, n - 1):
        for j in range(k, m):
            i = min(range(k - 1, j), key=lambda i: best[k - 1][i])
            best[k][j] = best[k - 1][i] + cost[k][j]
            prev[k][j] = i
    j = min(range(m), key=lambda j: best[n - 2][j])
    chosen = []
    for k in range(n - 2, -1, -1):
        chosen.append(inner[j])
        j = prev[k][j]
    segments, start = [], lead
    for cut in reversed(chosen):
        segments.append((start, cut[0]))
        start = cut[1]
    segments.append((start, total - last_trim))
    if any(end <= start for start, end in segments):
        raise ValueError("문장 수 불일치: 빈 오디오 구간")
    return segments


def extract(samples, sr, start, end, silences, cfg):
    start0 = max(start - cfg.get("boundary_pre", 0.03), 0)
    end0 = min(end + cfg.get("boundary_post", 0.04), len(samples) / sr)
    keep = cfg.get("internal_silence_keep")
    if keep is None:
        return samples[int(start0 * sr):int(end0 * sr)]
    parts, current = [], start0
    for a, b in silences:
        if a > start + 0.05 and b < end - 0.05 and b - a > 0.14:
            left, right = min(b, a + keep / 2), max(a, b - keep / 2)
            if right > left:
                parts.append(samples[int(current * sr):int(left * sr)])
                current = right
    parts.append(samples[int(current * sr):int(end0 * sr)])
    segment = np.concatenate(parts)
    fade = min(int(0.005 * sr), len(segment) // 4)
    if fade:
        ramp = np.linspace(0, 1, fade, dtype=np.float32)
        segment[:fade] *= ramp
        segment[-fade:] *= ramp[::-1]
    return segment


def atempo(samples, sr, speed):
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "-",
         "-af", f"atempo={speed}", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-"],
        input=(np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes(), capture_output=True,
    )
    if proc.returncode or not proc.stdout:
        raise RuntimeError(f"atempo 실패: {proc.stderr.decode(errors='replace')[-500:]}")
    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def assemble(cfg, take, out_dir, source_choice=None):
    if not take.is_file():
        raise ValueError(f"원테이크 없음: {take}")
    source = json.loads(source_choice.read_text(encoding="utf-8")) if source_choice else None
    if source:
        if source.get("model") != cfg["model"] or source.get("voice") != cfg["voice"]:
            raise ValueError("원테이크 tts_choice와 설정의 모델/목소리 다름 — 혼합 중단")
        count = source.get("sentences", source.get("lines"))
        if count is not None and count != len(cfg["sentences"]):
            raise ValueError(f"문장 수 불일치: 설정 {len(cfg['sentences'])}, tts_choice {count}")
        if not source.get("file") or Path(source["file"]).resolve() != take.resolve():
            raise ValueError("tts_choice의 원테이크 파일이 입력과 다름")
        if source.get("sha256") and source["sha256"] != hashlib.sha256(take.read_bytes()).hexdigest():
            raise ValueError("원테이크 해시 불일치")
    samples, sr = read_wav(take)
    silences = detect_silences(take, cfg.get("silence_min", 0.25), cfg.get("silence_merge", 0.15))
    order = cfg.get("take_order", list(range(len(cfg["sentences"]))))
    recorded = [None] * len(order)
    for playback, recording in enumerate(order):
        recorded[recording] = cfg["sentences"][playback]
    segments = split_dp(samples, sr, silences, recorded, cfg.get("last_trim", 0.05))
    segments = [segments[j] for j in order]
    lead, tail, gap = cfg.get("lead", 0.08), cfg.get("tail", 0.9), cfg["gap"]
    chunks = [np.zeros(int(lead * sr), dtype=np.float32)]
    timing, t = [], lead
    for i, (start, end) in enumerate(segments):
        sound = atempo(extract(samples, sr, start, end, silences, cfg), sr, cfg["tempo"])
        duration = len(sound) / sr
        timing.append({"id": f"S{i+1}", "start": round(t, 3), "end": round(t + duration, 3)})
        chunks.append(sound)
        t += duration
        if i < len(segments) - 1 or cfg.get("gap_after_last", False):
            chunks.append(np.zeros(int(gap * sr), dtype=np.float32))
            t += gap
    chunks.append(np.zeros(int(tail * sr), dtype=np.float32))
    t += tail
    output = np.concatenate(chunks)
    out_dir.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_dir / "narration.wav"), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sr)
        wav.writeframes((np.clip(output, -1, 1) * 32767).astype(np.int16).tobytes())
    write_json(out_dir / "timing.json", {"total": round(t, 3), "tempo": cfg["tempo"], "gap": gap,
                                         "lead": lead, "tail": tail, "model": cfg["model"], "lines": timing})
    write_json(out_dir / "tts_choice.json", {"model": cfg["model"], "voice": cfg["voice"],
                                             "file": str(take.resolve()), "requests": source.get("requests") if source else None,
                                             "sha256": hashlib.sha256(take.read_bytes()).hexdigest(),
                                             "sentences": len(segments), "provenance": "choice" if source else "declared"})
    return timing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("tts", "assemble"):
        cmd = commands.add_parser(name)
        cmd.add_argument("config", type=Path)
        cmd.add_argument("--take", type=Path, required=True)
        if name == "tts":
            cmd.add_argument("--choice", type=Path, required=True)
        else:
            cmd.add_argument("--out-dir", type=Path, required=True)
            cmd.add_argument("--choice", type=Path)
    args = parser.parse_args()
    try:
        cfg = config(args.config)
        if args.command == "tts":
            tts(cfg, args.take, args.choice)
            print(f"원테이크 저장: {args.take}")
        else:
            lines = assemble(cfg, args.take, args.out_dir, args.choice)
            print(f"{len(lines)}문장 조립: {args.out_dir / 'narration.wav'}")
    except (ValueError, RuntimeError, OSError, json.JSONDecodeError, wave.Error) as exc:
        print(f"오디오 제작 실패: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
