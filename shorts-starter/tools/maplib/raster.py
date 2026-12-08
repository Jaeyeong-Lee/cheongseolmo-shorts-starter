"""numpy/scipy 래스터 부품. 포맷 읽기·CRS 재투영은 read_window 콜백으로 주입."""
import math
import numpy as np
from scipy import ndimage


def _grid(bounds, shape):
    x0, y0, x1, y1 = bounds
    h, w = shape
    if not np.isfinite(bounds).all() or x1 <= x0 or y1 <= y0 or h <= 0 or w <= 0:
        raise ValueError("유효한 지리 bounds와 양의 (height,width)가 필요합니다")
    x = x0 + (np.arange(w) + .5) * (x1 - x0) / w
    y = y1 - (np.arange(h) + .5) * (y1 - y0) / h
    return np.meshgrid(x, y)


def crop(tile, tile_bounds, bounds, shape, *, order=1, fill=0):
    """같은 CRS, 북쪽이 위인 배열을 bounds로 잘라 리샘플. 밴드는 CHW."""
    a = np.asarray(tile)
    if a.ndim not in (2, 3) or min(a.shape) == 0 or order not in (0, 1):
        raise ValueError("2D/CHW 배열, order=0(분류)/1(연속)이 필요합니다")
    _grid(tile_bounds, a.shape[-2:])
    xx, yy = _grid(bounds, shape)
    x0, y0, x1, y1 = tile_bounds
    h, w = a.shape[-2:]
    cols, rows = (xx - x0) * w / (x1 - x0) - .5, (y1 - yy) * h / (y1 - y0) - .5
    outside = (xx < x0) | (xx >= x1) | (yy <= y0) | (yy > y1)
    bands = a[None] if a.ndim == 2 else a
    out = np.stack([ndimage.map_coordinates(b.astype(float), [rows, cols], order=order,
                                             mode="nearest", prefilter=False) for b in bands])
    out[:, outside] = fill
    return out[0] if a.ndim == 2 else out


def read_s2(tiles, bounds, shape, *, read_window, bands=3, dtype=np.uint8, order=1):
    """read_window(tile,bounds,shape,order) -> CHW. 뒤 타일의 0 아닌 픽셀 우선.

    TCI=3밴드/order=1, SCL=1밴드/order=0. 읽기 오류는 원본처럼 전파합니다.
    """
    _grid(bounds, shape)
    out = np.zeros((bands, *shape), dtype=dtype)
    for tile in tiles:
        a = np.asarray(read_window(tile, bounds, shape, order))
        if a.shape != out.shape or not np.isfinite(a).all():
            raise ValueError("S2 reader는 유한한 (bands,height,width) 배열을 반환해야 합니다")
        mask = a.max(0) > 0
        out[:, mask] = a[:, mask]
    return out


def dem_tile(tile, bounds, shape, *, read_window):
    """read_window는 목적 CRS 격자로 읽음. 없는 바다 타일의 OSError는 None."""
    _grid(bounds, shape)
    try:
        z = np.asarray(read_window(tile, bounds, shape, 1), dtype=np.float32)
    except OSError:
        return None
    if z.shape != tuple(shape) or np.isinf(z).any():
        raise ValueError("DEM reader는 (height,width), nodata=NaN 배열을 반환해야 합니다")
    return z


def read_dem(tiles, bounds, shape, *, read_window):
    """먼저 읽은 유효 높이를 유지. 바다/nodata는 NaN 그대로 반환."""
    _grid(bounds, shape)
    out = np.full(shape, np.nan, np.float32)
    for tile in tiles:
        z = dem_tile(tile, bounds, shape, read_window=read_window)
        if z is not None:
            out = np.where(np.isnan(out), z, out)
    return out


def hillshade(z, res, *, az, alt, ex=1):
    """res는 m/px(또는 dy,dx), az/alt는 도. ex=1은 수직 과장 없음."""
    a = np.asarray(z, float)
    spacing = np.asarray(res, float)
    if a.ndim != 2 or min(a.shape) < 2 or spacing.size not in (1, 2) or not np.isfinite(spacing).all() or np.any(spacing <= 0):
        raise ValueError("2x2 이상 DEM과 양의 해상도가 필요합니다")
    if not all(math.isfinite(v) for v in (az, alt, ex)) or ex <= 0 or not 0 <= alt <= 90:
        raise ValueError("유효한 광원 각도와 양의 ex가 필요합니다")
    gy, gx = np.gradient(a * ex, *([float(spacing)] if spacing.ndim == 0 else spacing.ravel().tolist()))
    slope, aspect = np.arctan(np.hypot(gx, gy)), np.arctan2(-gx, gy)
    az, alt = np.radians(az), np.radians(alt)
    return np.clip(np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect), 0, 1)


def tone(tci, *, white=255, saturation=1, gamma=1, gain=(1, 1, 1), shade=None, relief=0):
    """CHW -> HWC float RGB 0..1. 기본값은 정규화만. 색·광원은 호출자가 선택."""
    a = np.asarray(tci, float)
    if a.ndim != 3 or a.shape[0] != 3 or not np.isfinite(a).all():
        raise ValueError("유한한 3밴드 CHW RGB가 필요합니다")
    if not all(math.isfinite(v) for v in (white, saturation, gamma, relief, *gain)) or white <= 0 or gamma <= 0 or saturation < 0 or not 0 <= relief <= 1 or len(gain) != 3:
        raise ValueError("유효한 톤 파라미터가 필요합니다")
    rgb = a.transpose(1, 2, 0) / white
    lum = rgb.mean(2, keepdims=True)
    rgb = np.clip(lum + (rgb - lum) * saturation, 0, 1) ** gamma * np.asarray(gain)
    if shade is not None:
        s = np.asarray(shade, float)
        if s.shape != rgb.shape[:2] or not np.isfinite(s).all() or np.any((s < 0) | (s > 1)):
            raise ValueError("shade는 RGB와 같은 크기의 유한한 0..1 배열이어야 합니다")
        rgb *= (1 - relief + relief * s)[..., None]
    return np.clip(rgb, 0, 1)
