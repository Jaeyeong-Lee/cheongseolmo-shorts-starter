#!/usr/bin/env python3
"""Generate a still image or a Gemini speech take via OpenRouter."""

import argparse
import base64
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


IMAGE_FORMATS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}


def request(endpoint, body):
    token = os.environ.get("OPENROUTER_API_KEY")
    if not token:
        raise ValueError("OPENROUTER_API_KEY 환경변수가 비어 있음")
    req = Request(
        f"https://openrouter.ai/api/v1/{endpoint}",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=240) as response:
            return response.read()
    except HTTPError as error:
        raise RuntimeError(f"OpenRouter HTTP {error.code}") from None
    except (URLError, TimeoutError):
        raise RuntimeError("OpenRouter 응답을 받지 못했습니다. 재실행 전에 호출 기록을 확인하세요.") from None


def still(args):
    prompt = args.prompt.strip()
    if not prompt:
        raise ValueError("이미지 프롬프트를 입력하세요.")
    content = [{"type": "text", "text": prompt}]
    for ref in args.ref:
        kind = IMAGE_FORMATS.get(ref.suffix.lower())
        if not kind:
            raise ValueError("참조 이미지는 PNG, JPEG, WebP 형식이어야 합니다.")
        data = base64.b64encode(ref.read_bytes()).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": f"data:image/{kind};base64,{data}"}})
    result = json.loads(request("chat/completions", {
        "model": args.model, "messages": [{"role": "user", "content": content}],
        "modalities": ["image", "text"], "image_config": {"aspect_ratio": "9:16"},
    }))
    images = result["choices"][0]["message"].get("images")
    if not images:
        raise ValueError("응답에 이미지가 없습니다.")
    header, _, data = images[0]["image_url"]["url"].partition(",")
    kind = IMAGE_FORMATS[args.output.suffix.lower()]
    if header != f"data:image/{kind};base64" or not data:
        raise ValueError("응답 이미지 형식과 출력 확장자를 확인하세요.")
    cost = (result.get("usage") or {}).get("cost")
    if isinstance(cost, (float, int)):
        print(f"보고된 이번 이미지 호출 비용: ${cost:.4f}")
    return base64.b64decode(data, validate=True)


def speech(args):
    cfg = json.loads(args.narration.read_text(encoding="utf-8"))
    lines = cfg["sentences"]
    if not isinstance(lines, list) or not lines or any(not isinstance(line, str) or not line.strip() for line in lines):
        raise ValueError("sentences에는 읽을 문장이 필요합니다.")
    model = args.model or "google/" + cfg["model"]
    audio = request("audio/speech", {
        "model": model, "input": "\n\n".join(lines), "voice": cfg["voice"], "response_format": "wav",
    })
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise ValueError("응답이 WAV 파일이 아닙니다. WAV 출력을 지원하는 Gemini 음성 모델을 선택하세요.")
    return audio


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    image = commands.add_parser("image")
    image.add_argument("output", type=Path)
    image.add_argument("prompt")
    image.add_argument("--ref", type=Path, action="append", default=[])
    image.add_argument("--model", default="google/gemini-3-pro-image")
    audio = commands.add_parser("speech")
    audio.add_argument("narration", type=Path)
    audio.add_argument("output", type=Path)
    audio.add_argument("--model")
    args = parser.parse_args(argv)
    try:
        if args.output.exists():
            raise ValueError("출력 파일이 이미 있습니다.")
        allowed = IMAGE_FORMATS if args.action == "image" else (".wav",)
        if args.output.suffix.lower() not in allowed:
            raise ValueError("출력 확장자를 확인하세요.")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        result = still(args) if args.action == "image" else speech(args)
        with args.output.open("xb") as output:
            output.write(result)
        print(args.output)
    except (OSError, KeyError, ValueError, TypeError, IndexError, RuntimeError) as error:
        print(f"OpenRouter: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
