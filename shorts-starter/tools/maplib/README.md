# 지도 쇼츠 부품

Python 모듈은 `numpy`를 사용한다. `raster.py`로 타일·고도 이미지를 합성할 때는 `scipy`도 설치한다. `maplib.js`는 GSAP과 함께 브라우저에서 쓴다.

| 파일 | 역할 |
| --- | --- |
| `geo.py` | 경도·위도를 Albers 좌표로 투영하고 영상 영역에 맞춘다 |
| `routes.py` | GeoJSON 노선을 화면 좌표, SVG path, 누적 거리로 바꾼다 |
| `labels.py` | 지정한 후보 위치에서 겹침이 적은 라벨 배치를 찾는다 |
| `raster.py` | 전달받은 타일을 원하는 창에 합치고 이미지 톤·고도 음영을 만든다. 타일 읽기와 목적 좌표계 변환은 호출하는 편에서 구성한다 |
| `maplib.js` | SVG 노선 그리기, 선단 이동, 카메라 따라가기, 라벨 등장 |

좌표는 `[경도, 위도]`, 경계 상자는 `[xmin, ymin, xmax, ymax]` 순서다. 영상 제작에 쓴 지도 데이터의 라이선스는 업로드 키트에 남긴다.

## 노선을 타임라인에 넣기

`index.html`에서 GSAP과 `tools/maplib/maplib.js`를 로드한다. 예제의 `#route`는 실제 노선을 그린 SVG path, `#head`는 같은 SVG 좌표계를 쓰는 마커다. 배경과 노선을 함께 움직일 때는 둘을 같은 SVG 그룹에 넣는다.

```js
const timeline = gsap.timeline({ paused: true });
const route = document.querySelector("#route");
const head = document.querySelector("#head");
MapLib.drawRoute(timeline, route, { at: 0, dur: 6, ease: "none" });
MapLib.followHead(timeline, route, head, { at: 0, dur: 6 });
window.__timelines = { ...window.__timelines, main: timeline };
```
