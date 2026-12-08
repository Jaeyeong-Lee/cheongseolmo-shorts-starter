"""중심 좌표와 실제 측정한 글상자 크기로 탐욕 배치. 좌표는 모두 화면 px."""
import math


def _rect(point, size):
    x, y = point
    w, h = size
    if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
        raise ValueError("유한한 좌표와 양의 글상자 크기가 필요합니다")
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def _area(a, b, padding):
    return max(0, min(a[2], b[2]) - max(a[0], b[0]) + padding) * max(
        0, min(a[3], b[3]) - max(a[1], b[1]) + padding)


def _outside(r, bounds):
    if bounds is None:
        return 0
    return max(0, bounds[0] - r[0]) + max(0, bounds[1] - r[1]) + max(
        0, r[2] - bounds[2]) + max(0, r[3] - bounds[3])


def _validate_boxes(obstacles, bounds, padding):
    if not math.isfinite(padding) or padding < 0:
        raise ValueError("padding은 0 이상이어야 합니다")
    for r in list(obstacles) + ([] if bounds is None else [bounds]):
        if len(r) != 4 or not all(math.isfinite(v) for v in r) or r[2] <= r[0] or r[3] <= r[1]:
            raise ValueError("장애물·화면 상자는 x0,y0,x1,y1이어야 합니다")


def check_collisions(positions, sizes, obstacles=(), *, bounds=None, padding=0):
    """남은 겹침을 label/obstacle/bounds 종류와 원래 입력 인덱스로 반환."""
    obstacles = list(obstacles)
    _validate_boxes(obstacles, bounds, padding)
    if len(positions) != len(sizes):
        raise ValueError("좌표와 글상자 수가 다릅니다")
    rects = [_rect(p, s) for p, s in zip(positions, sizes)]
    issues = []
    for i, r in enumerate(rects):
        if _outside(r, bounds):
            issues.append({"label": i, "kind": "bounds", "other": None})
        for j in range(i):
            if _area(r, rects[j], padding) > 0:
                issues.append({"label": i, "kind": "label", "other": j})
        for j, obstacle in enumerate(obstacles):
            if _area(r, obstacle, padding) > 0:
                issues.append({"label": i, "kind": "obstacle", "other": j})
    return issues


def place_labels(points, sizes, obstacles=(), *, offsets, bounds=None, padding=0):
    """후보 (dx,dy)는 호출자가 우선순위대로 전달. 실패해도 누락 없이 보고."""
    points, sizes, obstacles, offsets = map(list, (points, sizes, obstacles, offsets))
    _validate_boxes(obstacles, bounds, padding)
    if len(points) != len(sizes) or not offsets:
        raise ValueError("같은 수의 좌표·크기와 하나 이상의 후보가 필요합니다")
    if any(len(o) != 2 or not all(math.isfinite(v) for v in o) for o in offsets):
        raise ValueError("후보는 유한한 dx,dy 쌍이어야 합니다")
    positions, rects = [], []
    for point, size in zip(points, sizes):
        best = None
        for dx, dy in offsets:
            candidate = (point[0] + dx, point[1] + dy)
            r = _rect(candidate, size)
            areas = [_area(r, other, padding) for other in obstacles + rects]
            score = (_outside(r, bounds) > 0, sum(a > 0 for a in areas), sum(areas), _outside(r, bounds))
            if best is None or score < best[0]:
                best = (score, candidate, r)
            if score == (False, 0, 0, 0):
                break
        positions.append(best[1])
        rects.append(best[2])
    return positions, check_collisions(positions, sizes, obstacles, bounds=bounds, padding=padding)
