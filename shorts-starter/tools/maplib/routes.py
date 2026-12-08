"""GeoJSON 노선의 화면 선·SVG·길이·정류장 분할. 길이 단위는 화면 px."""
import math
from dataclasses import dataclass
import numpy as np


@dataclass
class Route:
    parts: list

    def __post_init__(self):
        self.parts = [np.asarray(p, float).reshape(-1, 2) for p in self.parts]
        if not self.parts or any(len(p) < 2 or not np.isfinite(p).all() for p in self.parts):
            raise ValueError("각 노선 조각은 유한한 점 2개 이상이어야 합니다")
        self._cum_parts, self._starts, offset = [], [], 0.0
        for p in self.parts:
            c = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
            self._cum_parts.append(c)
            self._starts.append(offset)
            offset += float(c[-1])
        self.total_length = offset
        self.cumulative = np.concatenate([c + s for c, s in zip(self._cum_parts, self._starts)])
        self.d = " ".join("M" + "L".join(f"{x:.6f},{y:.6f}" for x, y in p) for p in self.parts)

    def point_at_fraction(self, fraction):
        """불연속 조각 사이 이동 거리는 제외. 경계에서는 다음 조각 시작점."""
        if not math.isfinite(fraction) or not 0 <= fraction <= 1:
            raise ValueError("fraction은 0..1이어야 합니다")
        if fraction == 0:
            return tuple(self.parts[0][0])
        if fraction == 1:
            return tuple(self.parts[-1][-1])
        distance = fraction * self.total_length
        for p, c, start in zip(self.parts, self._cum_parts, self._starts):
            if distance < start + c[-1]:
                return _point(p, c, distance - start)
        return tuple(self.parts[0][0])


def _point(p, cumulative, distance):
    return tuple(float(np.interp(distance, cumulative, p[:, axis])) for axis in (0, 1))


def from_geojson(geojson, project):
    """geometry 또는 Feature. project(lon,lat)->(x,y); 조각을 임의로 잇지 않음."""
    g = geojson["geometry"] if geojson.get("type") == "Feature" else geojson
    if g.get("type") not in ("LineString", "MultiLineString"):
        raise ValueError("LineString/MultiLineString만 지원합니다")
    parts = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
    return Route([[project(*p[:2]) for p in part] for part in parts])


def split_route(route, stops):
    """순서 있는 {이름: 화면 xy}의 인접 정류장 사이를 분할. 가장 가까운 선에 스냅."""
    if len(stops) < 2:
        raise ValueError("시작·끝을 포함해 정류장이 2개 이상 필요합니다")
    located = []
    # shortcut: 순환 노선의 같은 좌표는 첫 최단거리 위치, 회차 구별이 필요하면 거리 입력으로 확장.
    for name, xy in stops.items():
        q = np.asarray(xy, float)
        if q.shape != (2,) or not np.isfinite(q).all():
            raise ValueError("정류장은 유한한 화면 xy여야 합니다")
        best = None
        for p, c, start in zip(route.parts, route._cum_parts, route._starts):
            for i, (a, b) in enumerate(zip(p, p[1:])):
                v = b - a
                t = float(np.clip((q - a) @ v / (v @ v), 0, 1)) if v @ v else 0.0
                d2 = float(np.sum((q - (a + t * v)) ** 2))
                distance = start + c[i] + t * (c[i + 1] - c[i])
                if best is None or d2 < best[0]:
                    best = d2, float(distance)
        located.append((name, best[1]))
    if any(b[1] < a[1] for a, b in zip(located, located[1:])):
        raise ValueError("정류장은 노선 진행 순서로 전달해야 합니다")
    out = []
    for (name0, d0), (name1, d1) in zip(located, located[1:]):
        parts = []
        for p, c, start in zip(route.parts, route._cum_parts, route._starts):
            lo, hi = max(d0 - start, 0), min(d1 - start, float(c[-1]))
            if hi < lo or (hi == lo and d1 > d0):
                continue
            inside = p[(c > lo) & (c < hi)]
            parts.append([_point(p, c, lo), *inside, _point(p, c, hi)])
        if not parts:
            q = route.point_at_fraction(d0 / route.total_length if route.total_length else 0)
            parts = [[q, q]]
        out.append({"from": name0, "to": name1, "route": Route(parts)})
    return out
