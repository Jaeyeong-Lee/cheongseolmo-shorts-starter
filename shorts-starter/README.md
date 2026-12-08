# 청설모 잡학 쇼츠 스타터

세로 영상 한 편을 아이디어에서 업로드 키트까지 만드는 예제다. `IDEA.md`에 아이디어 한 줄을 적고 폴더를 에이전트에게 준다. 에이전트는 `AGENTS.md`에서 시작한다. `index.html`은 6초짜리 무음 연출 예제다.

## 구독과 도구

| 실제 사용 경로 | 맡긴 일 |
| --- | --- |
| Claude 구독 · Claude Code | Opus로 대본·연출 판단, Sonnet으로 편집 수정·출고 준비 |
| ChatGPT 구독 · Codex | 독립 감수, 초벌 화면과 구현 점검 |
| Google 구독 · Antigravity | Gemini로 초안, 반복 작업. 버크셔 편은 Antigravity 내장 이미지 생성 도구로 배경 8장 제작 |
| OpenCode Go | 웹 자료 조사와 출처 후보 찾기 |
| Hermes 줍줍 | 테크 피드 수집, 소재 백로그와 연출 레퍼런스 정리 |
| OpenRouter 종량 API | 이미지 생성과 Jev 프레임 감수. 이미지·음성 호출은 `OPENROUTER_API_KEY`로 연결 |
| Gemini API | Fenrir로 내레이션을 한 번 생성한 뒤 FFmpeg로 컷별 음성·타이밍 조립 |

편마다 판단이 필요한 일과 반복 작업의 범위를 먼저 보고, 남은 구독 한도를 확인해 에이전트를 고른다. 스타터의 로컬 체크·렌더·스틸은 생성 API 키 없이 실행할 수 있다.

## 에이전트에 붙여넣기

> IDEA.md를 읽고 내 아이디어로 쇼츠 한 편을 만들어 줘. 시청자가 가져갈 답과 첫 문장을 잡고, 원문으로 확인한 핵심 근거 2~3개와 컷마다 보일 화면을 BRIEF.md에 적어 줘. 이번 소재에 맞게 index.html을 만들고 폰에서 읽히는 스틸과 초벌 MP4를 보여 줘. 검토 의견을 반영한 뒤 최종 MP4와 UPLOAD.md를 준비해 줘. 게시할 버전과 시각은 내 지시를 받아서 진행해 줘.

## 바로 실행해 보기

Node.js 22.19 이상, Python 3, FFmpeg와 ffprobe, Chrome 계열 브라우저가 필요하다. 스틸 시트는 `drawtext` 지원 FFmpeg를 쓴다. 첫 실행은 npm 패키지와 GSAP를 받으므로 인터넷이 필요하다. Chrome이 없는 환경에서는 `npx hyperframes@0.10.23 browser ensure`로 설정한다.

```sh
mkdir -p renders
npx hyperframes@0.10.23 check
python3 tools/render_log.py . --ver demo -- npx hyperframes@0.10.23 render --fps 30 --quality draft -o renders/demo-draft.mp4
python3 tools/make_sheet.py . --times 0.5,2.8,4.5 --ver demo --out stills
ffprobe -v error -show_entries stream=width,height,avg_frame_rate:format=duration -of json renders/demo-draft.mp4
```

샘플은 세로 1080×1920, 30fps, 6초다. 새 편에서는 `index.html`의 문구와 각 컷의 `data-start`, `data-duration`을 바꾼다. 루트의 `data-duration`은 마지막 컷과 오디오가 끝나는 시각에 맞춘다. GSAP에 같은 시작 시각을 주고 일시정지된 타임라인을 루트 ID에 등록한다. 컷이 늘어나면 장면별 컴포지션 파일을 둔다. 지도를 그리는 편은 Canvas와 지리 데이터, 3D 차량처럼 공간 이동이 필요한 편은 Three.js를 추가한다.

## 음성·최종본

녹음 파일이 있으면 그대로 쓰면 된다. Gemini TTS를 쓸 때는 `narration.json`의 문장, 모델·음성을 이번 편에 맞게 바꾸고 셸이나 비밀 관리 도구에서 `GEMINI_API_KEY`를 주입한다.

```sh
python3 -m pip install numpy
python3 tools/audio_make.py tts narration.json --take assets/audio/take.wav --choice assets/audio/choice.json
python3 tools/audio_make.py assemble narration.json --take assets/audio/take.wav --choice assets/audio/choice.json --out-dir assets/audio
```

조립 시 생성되는 `narration.wav`와 `timing.json`으로 컷과 자막 시각을 맞춘다. `index.html`의 주석에 있는 `audio` 요소에 `assets/audio/narration.wav`와 음성 실측 길이를 넣는다. 검토를 마친 영상은 `--quality high`로 최종 렌더한다.

```sh
python3 tools/qc.py video renders/final.mp4
python3 tools/qc.py encode renders/final.mp4 renders/final-upload.mp4
python3 tools/qc.py video renders/final-upload.mp4 --ref renders/final.mp4
python3 tools/qc.py kit UPLOAD.md
```

`qc video`는 배포용 H.264/AAC, 화질·길이·음량을 확인한다. 무음 예제에는 오디오 항목이 실패로 찍힌다. 60초는 스튜디오의 QC 기준이다. `encode`의 10.4MB는 기존 브라우저 파일 전송 도구에서 쓰던 한도다. 압축하면 원본과 SSIM으로 비교한다. `UPLOAD.md`는 실제 원문 링크와 자산 라이선스를 채운 뒤 검사한다.

## OpenRouter로 이미지·음성 만들기

12월 8일 제작 편의 이미지 로그에서 `google/gemini-3-pro-image`(Nano Banana Pro)를 사용한 것이 확인된다. `tools/openrouter_media.py image`는 이 요청의 9:16 설정과 선택 참조 이미지를 옮겼다. 다른 예로 `--model google/gemini-3.1-flash-image-preview`(Nano Banana 2)를 지정할 수 있다. 출력 확장자는 API가 돌려주는 이미지 형식에 맞춘다. 요청 전에 토큰과 비용 한도·모델을 확인한다. [Nano Banana Pro](https://openrouter.ai/google/gemini-3-pro-image) · [Nano Banana 2](https://openrouter.ai/google/gemini-3.1-flash-image-preview) · [이미지 API 안내](https://openrouter.ai/docs/guides/overview/multimodal/image-generation)

```sh
python3 tools/openrouter_media.py image assets/still.png '세로 9:16. 제목 공간이 있는 도로 지도용 배경'
```

채널에서 쓴 음성 경로는 위의 Google Gemini API다. OpenRouter의 Gemini 음성은 같은 `narration.json`의 문장과 음성 이름을 써서 WAV로 받는 대체 경로다. 입력은 독립된 내레이션 문장 목록이며, 출력 WAV는 기존 `assemble`에 넘긴다. [OpenRouter의 Gemini 3.1 Flash TTS](https://openrouter.ai/google/gemini-3.1-flash-tts-preview) · [OpenRouter TTS API](https://openrouter.ai/docs/guides/overview/multimodal/tts)

```sh
python3 tools/openrouter_media.py speech narration.json assets/audio/take-or.wav
python3 tools/audio_make.py assemble narration.json --take assets/audio/take-or.wav --out-dir assets/audio
```

이미지와 음성 명령의 요청·응답 형식은 `python3 -m unittest discover -s tools`의 모의 API로 검증할 수 있다.

## 지도·자막·전환

- 지도와 이동하는 노선을 만들 때는 [지도 부품](tools/maplib/README.md)을 연다. 투영, 타일 톤·DEM 음영, 라벨 배치, SVG 노선과 GSAP 카메라 이동 코드가 들어 있다.
- 자료 영상의 YouTube 자동자막을 정리할 때는 `python3 tools/vtt2srt.py source.ko.vtt source.ko.srt`를 쓴다. 누적 중복을 줄여 AutoClip에 넣을 SRT를 만든다.
- `tools/transitions.css`는 전환 7종의 브라우저 예제다. 이 기법을 HyperFrames에 쓸 때는 GSAP 타임라인에 맞춰 장면별 시작·끝 프레임을 확인한다.

## YouTube Studio로 올리기

기존 청설모 잡학 방식은 로그인된 Chrome의 [YouTube Studio](https://studio.youtube.com/)에서 에이전트의 브라우저·컴퓨터 사용 도구로 올리는 것이다.

1. 올릴 판, 업로드 키트, 공개 범위와 예약 시각을 맞춘다. **만든 영상**과 **올릴 파일**이 같은 판인지 먼저 확인한다.
2. Studio에서 **만들기 → 동영상 업로드**. 파일 선택창이나 브라우저 도구의 업로드 입력에 MP4를 준다. 제목·설명은 클립보드로 붙여넣고 실제 화면에서 읽어서 확인한다.
3. 썸네일 또는 첫 프레임을 지정하고 시청자층·합성 콘텐츠 표시를 해당 영상에 맞춰 선택한다. 검사를 확인하고 공개 범위를 고른다.
4. 예약은 달력 날짜를 확인하고 시간 드롭다운에서 선택한다. 확인 화면의 타임존·시각과 받은 URL·ID를 `UPLOAD.md`에 남긴다. 공개되면 키트의 출처 댓글을 고정한다.

[YouTube의 업로드 안내](https://support.google.com/youtube/answer/57407)

## Instagram Reels API로 연결하기

2026-12-08 작업 기록의 Meta Unified Login은 `graph.facebook.com/v22.0`에서 댓글 읽기와 답글 게시에 사용했다. 이 저장소의 릴스 CLI는 같은 호스트와 `instagram_content_publish` 권한을 쓰는 **공개 HTTPS URL 방식**이다. Meta가 MP4를 가져올 수 있는 호스팅이 있어야 한다. 상대에게는 저장소와 설정 이름을 넘기고, 상대 계정의 토큰은 해당 계정에서 발급받아 로컬에 주입한다.

`.env.example`에는 필요한 변수 이름이 있다. `IG_ACCESS_TOKEN`에는 게시 권한이 있는 토큰을, `IG_USER_ID`에는 대상 Instagram 프로페셔널 계정 ID를 넣는다. 앱 설정에 따라 현재 쓰는 Graph 버전을 `IG_GRAPH_VERSION`으로 지정한다. 명령은 환경변수를 읽으므로 별도 파일을 만들어 쓰면 실행할 셸로 불러온다.

```sh
python3 tools/ig_reels.py create 'https://your-host.example/final-upload.mp4' --caption-file caption.txt
python3 tools/ig_reels.py status CONTAINER_ID
# FINISHED 상태와 올릴 계정·판을 확인한 뒤 실행
python3 tools/ig_reels.py publish CONTAINER_ID
```

`create`의 `container_id`와 `publish`의 `media_id`를 기록한다. 요청 중 연결이 끊겼다면 계정의 게시 상태와 컨테이너 상태부터 확인한다. 발행 호출은 `python3 -m unittest discover -s tools`로 모의 응답 검증을 할 수 있다. [Meta Reels Publishing](https://www.postman.com/meta/instagram/request/gabnx7r/publish-reel)

## 실제 제작 코드에서 가져온 것

| 파일 | 작업 |
| --- | --- |
| `index.html` | 서울→부산 자동차 편의 컴포지션·GSAP 타임라인 구조로 만든 두 컷 예제 |
| `tools/make_sheet.py` | 클릭할 시점을 PNG로 캡처해, 시간 라벨이 있는 한 장으로 합침. 캡처가 실패하면 `renders/`의 영상에서 FFmpeg로 추출 |
| `tools/render_log.py` | 판·화질·경과 시간·성공 여부를 `render-runs.jsonl`에 기록 |
| `tools/audio_make.py` | Gemini 원테이크를 자르고 간격·속도를 맞춰 WAV와 타이밍 생성 |
| `tools/qc.py` | 스튜디오 QC 코드에서 로컬 검사·인코딩·키트 검사 부분을 옮김 |
| `tools/look-lavender.css` | 스튜디오 라벤더 룩의 실제 코드. 새 편에서 이 룩을 쓸 때 선택 |
| `tools/ig_reels.py` | 로그북의 인증 경로를 바탕으로 추가한 릴스 게시 CLI |
| `tools/openrouter_media.py` | 실제 이미지 생성 요청과 OpenRouter WAV 요청을 읽기 쉬운 CLI로 정리 |
| `tools/maplib/` | 도시·교통 쇼츠에서 추출한 지도 투영·래스터·라벨·노선 코드 |

[HyperFrames HTML 스키마](https://github.com/heygen-com/hyperframes/blob/main/docs/reference/html-schema.mdx) · [FFmpeg 문서](https://ffmpeg.org/documentation.html)
