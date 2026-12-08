#!/usr/bin/env python3
"""Prepare and publish a Reel through Meta Graph API (Facebook/Unified Login)."""

import argparse
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


def graph(path, *, data=None):
    token = os.environ.get("IG_ACCESS_TOKEN")
    version = os.environ.get("IG_GRAPH_VERSION", "v22.0")
    if not token or not re.fullmatch(r"v\d+\.\d+", version):
        raise ValueError("IG_ACCESS_TOKEN과 IG_GRAPH_VERSION 설정을 확인하세요.")
    body = urlencode(data).encode() if data is not None else None
    request = Request(
        f"https://graph.facebook.com/{version}/{path}",
        data=body,
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        try:
            detail = json.load(error).get("error", {})
        except (ValueError, OSError):
            detail = {}
        code = detail.get("code")
        hint = f", Meta 코드 {code}" if isinstance(code, int) else ""
        raise RuntimeError(f"Meta API HTTP {error.code}{hint}") from None
    except (URLError, TimeoutError):
        raise RuntimeError("Meta 응답을 받지 못했습니다. 게시 상태를 확인하세요.") from None


def account():
    user_id = os.environ.get("IG_USER_ID", "")
    if not re.fullmatch(r"[0-9]+", user_id):
        raise ValueError("IG_USER_ID에 프로페셔널 계정 ID가 필요합니다.")
    return user_id


def status(container):
    if not re.fullmatch(r"[0-9]+", container):
        raise ValueError("컨테이너 ID에 숫자가 필요합니다.")
    return graph(f"{container}?fields=status_code")["status_code"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("create", help="릴스 컨테이너 생성")
    create.add_argument("video_url")
    create.add_argument("--caption-file", type=Path)
    for action in ("status", "publish"):
        commands.add_parser(action).add_argument("container")
    args = parser.parse_args(argv)

    try:
        if args.action == "create":
            url = urlsplit(args.video_url)
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("Meta가 가져갈 수 있는 HTTPS 영상 URL이 필요합니다.")
            fields = {"media_type": "REELS", "video_url": args.video_url}
            if args.caption_file:
                fields["caption"] = args.caption_file.read_text(encoding="utf-8").strip()
            result = {"container_id": graph(f"{account()}/media", data=fields)["id"]}
        else:
            state = status(args.container)
            if args.action == "status":
                result = {"status_code": state}
            else:
                if state != "FINISHED":
                    raise ValueError(f"게시 가능한 상태가 아닙니다 ({state}).")
                published = graph(f"{account()}/media_publish", data={"creation_id": args.container})
                result = {"media_id": published["id"]}
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError, KeyError, RuntimeError) as error:
        print(f"Instagram: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
