# 청설모 잡학 쇼츠 만드는 방법

아이디어 한 줄에서 대본, 스틸, 렌더, 업로드 키트까지 이어가는 제작 예제다. 실제 청설모 잡학에서 쓴 코드와 템플릿을 옮겼다.

**[제작 가이드 열기](https://jaeyeong-lee.github.io/cheongseolmo-shorts-starter/)** · **[영상 사례 10편](https://jaeyeong-lee.github.io/cheongseolmo-shorts-starter/#samples)** · **[스타터 ZIP 받기](https://jaeyeong-lee.github.io/cheongseolmo-shorts-starter/shorts-starter.zip)**

## 아이디어로 한 편 만드는 방법

1. ZIP을 풀거나 이 저장소를 복제한다. 스타터 폴더의 [IDEA.md](shorts-starter/IDEA.md)에 아이디어 한 줄을 적는다.
2. 에이전트를 `shorts-starter/`에서 열고 아래 문장을 보낸다. [AGENTS.md](shorts-starter/AGENTS.md)에 소재, 연출, 초벌, 납품 순서와 확인 기준이 있다.
3. [제작 브리프](shorts-starter/BRIEF.md)의 핵심 근거와 컷 구성을 읽고, 에이전트가 만든 스틸과 초벌을 폰에서 확인한다. 최종 MP4와 [업로드 키트](shorts-starter/UPLOAD.md)를 받아 올릴 판을 정한다.

> IDEA.md의 아이디어로 쇼츠 한 편을 만들어 줘. AGENTS.md 순서대로 근거, 컷별 대본, 스틸, 초벌 MP4를 준비해 줘. 피드백을 반영한 뒤 최종 MP4와 업로드 키트를 정리해 줘.

## 첫 렌더 확인

Node.js 22.19 이상, Python 3, FFmpeg 및 ffprobe, Chrome 계열 브라우저를 쓴다. 첫 실행에서 npm과 GSAP을 받는다. 아래 명령으로 API 키 없이 1080×1920, 30fps, 6초 무음 예제와 스틸 3장을 만들 수 있다.

```sh
git clone https://github.com/Jaeyeong-Lee/cheongseolmo-shorts-starter.git
cd cheongseolmo-shorts-starter/shorts-starter
mkdir -p renders
npx hyperframes@0.10.23 check
npx hyperframes@0.10.23 render --fps 30 --quality draft -o renders/demo-draft.mp4
python3 tools/make_sheet.py . --times 0.5,2.8,4.5 --ver demo --out stills
```

영상은 `renders/demo-draft.mp4`, 스틸 시트는 `stills/stills-demo.jpg`에 생긴다. [스타터 사용법](shorts-starter/README.md)에서 설치와 렌더, 음성 조립, 최종 검수를 따라갈 수 있다.

## 실제 제작 도구

| 작업 | 찾아볼 곳 |
| --- | --- |
| 어떤 에이전트와 구독을 쓰는지 | [Claude Code·Codex·Antigravity·OpenCode Go와 생성 API](shorts-starter/README.md#구독과-도구) |
| 지도·열차·그래픽을 움직이기 | [HyperFrames 컴포지션](shorts-starter/index.html) · [지도 부품](shorts-starter/tools/maplib/README.md) |
| OpenRouter 이미지와 Gemini 내레이션 | [Nano Banana Pro 이미지 및 OpenRouter WAV](shorts-starter/README.md#openrouter로-이미지음성-만들기) · [Gemini API와 FFmpeg 조립](shorts-starter/README.md#음성최종본) |
| YouTube · Instagram 올리기 | [Chrome에서 YouTube Studio 조작](shorts-starter/README.md#youtube-studio로-올리기) · [Instagram Reels API](shorts-starter/README.md#instagram-reels-api로-연결하기) |

생성·게시 API를 쓸 때는 [.env.example](shorts-starter/.env.example)의 이름으로 본인 계정 키를 실행 환경에 넣는다. 공개 영상의 출처·이미지·지도 표기는 [제작 사례 아래의 자산 출처](https://jaeyeong-lee.github.io/cheongseolmo-shorts-starter/#samples)에서 확인할 수 있다.

`shorts-starter/`에서 `python3 -m unittest discover -s tools`를 실행하면 OpenRouter·Instagram의 모의 API 테스트를 돌린다. Instagram 릴스 게시 흐름은 모의 응답까지 검증했다.
