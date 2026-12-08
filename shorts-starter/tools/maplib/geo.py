"""구면 Albers(km), 화면 맞춤, 선 단순화. 화면 상자는 x0,y0,x1,y1."""
import math
import numpy as np

R = 6371.0088


def _albers(par):
    p1, p2, p0, l0 = map(math.radians, par)
    n = (math.sin(p1) + math.sin(p2)) / 2
    if abs(n) < 1e-12:
        raise ValueError("Albers 표준위도는 적도에 대칭일 수 없습니다")
    c = math.cos(p1) ** 2 + 2 * n * math.sin(p1)
    return n, c, R * math.sqrt(c - 2 * n * math.sin(p0)) / n, l0


def project(lonlat, par):
    """par=(표준위도1, 표준위도2, 원점위도, 원점경도), 단위 도."""
    a = np.asarray(lonlat, float)
    if a.shape[-1] != 2 or not np.isfinite(a).all() or np.any(abs(a[..., 1]) > 90):
        raise ValueError("유한한 경도·위도 쌍이 필요합니다")
    n, c, r0, l0 = _albers(par)
    lon, lat = np.radians(a[..., 0]), np.radians(a[..., 1])
    r = R * np.sqrt(np.maximum(0, c - 2 * n * np.sin(lat))) / n
    th = n * (lon - l0)
    return np.stack([r * np.sin(th), r0 - r * np.cos(th)], axis=-1)


def unproject(points, par):
    """project의 역변환. 남반구 Albers도 지원합니다."""
    p = np.asarray(points, float)
    if p.shape[-1] != 2 or not np.isfinite(p).all():
        raise ValueError("유한한 xy 쌍이 필요합니다")
    n, c, r0, l0 = _albers(par)
    sign = math.copysign(1, n)
    x, y = p[..., 0], r0 - p[..., 1]
    rho = sign * np.hypot(x, y)
    th = np.arctan2(sign * x, sign * y)
    lat = np.arcsin(np.clip((c - (rho * n / R) ** 2) / (2 * n), -1, 1))
    return np.degrees(np.stack([l0 + th / n, lat], axis=-1))


def fit_bbox(bbox, box):
    """투영 bbox를 box 안에 같은 축척으로 가운데 맞춤. 선·점 bbox도 가능."""
    x0, y0, x1, y1 = map(float, bbox)
    a, b, c, d = map(float, box)
    if not np.isfinite([*bbox, *box]).all() or x1 < x0 or y1 < y0 or c <= a or d <= b:
        raise ValueError("올바른 bbox와 양의 화면 상자가 필요합니다")
    scales = [s / span for s, span in ((c - a, x1 - x0), (d - b, y1 - y0)) if span > 0]
    scale = min(scales) if scales else 1.0
    return {"S": scale, "OX": a + (c - a - (x1 - x0) * scale) / 2,
            "OY": b + (d - b - (y1 - y0) * scale) / 2, "mnx": x0, "mxy": y1}


def to_screen(frame, points):
    p = np.asarray(points, float)
    return np.stack([frame["OX"] + (p[..., 0] - frame["mnx"]) * frame["S"],
                     frame["OY"] + (frame["mxy"] - p[..., 1]) * frame["S"]], axis=-1)


def from_screen(frame, points):
    q = np.asarray(points, float)
    return np.stack([(q[..., 0] - frame["OX"]) / frame["S"] + frame["mnx"],
                     frame["mxy"] - (q[..., 1] - frame["OY"]) / frame["S"]], axis=-1)


def lonlat_to_screen(frame, lonlat, par):
    return to_screen(frame, project(lonlat, par))


def screen_to_lonlat(frame, points, par):
    return unproject(from_screen(frame, points), par)


def simplify_line(points, tolerance):
    """Douglas–Peucker. tolerance는 입력 좌표 단위, 양끝 보존."""
    p = np.asarray(points, float).reshape(-1, 2)
    if not np.isfinite(p).all() or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("유한한 좌표와 0 이상 tolerance가 필요합니다")
    if len(p) <= 2:
        return p.tolist()
    keep, stack = {0, len(p) - 1}, [(0, len(p) - 1)]
    while stack:
        start, end = stack.pop()
        if end <= start + 1:
            continue
        a, v = p[start], p[end] - p[start]
        middle = p[start + 1:end]
        t = np.clip((middle - a) @ v / (v @ v), 0, 1) if v @ v else np.zeros(len(middle))
        distances = np.linalg.norm(middle - a - t[:, None] * v, axis=1)
        i = int(np.argmax(distances))
        if distances[i] > tolerance:
            pivot = start + 1 + i
            keep.add(pivot)
            stack.extend([(start, pivot), (pivot, end)])
    return p[sorted(keep)].tolist()
