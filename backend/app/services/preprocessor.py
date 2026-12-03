from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def assess_page_quality(img: np.ndarray, hint_quality: str = "unknown") -> dict[str, Any]:
    """Inspect illumination variance, sharpness, saturation, and skew to classify document condition."""
    if hint_quality == "electronic":
        return {"quality": "electronic", "sharpness": 999.0, "illumination_std": 0.0, "skew_angle": 0.0}

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    scale = min(1.0, 1200.0 / max(h, w))
    small = cv2.resize(gray, (int(w * scale), int(h * scale))) if scale < 1.0 else gray

    # Sharpness via Laplacian variance
    sharpness = float(cv2.Laplacian(small, cv2.CV_64F).var())

    # Uneven lighting: standard deviation of heavily blurred background brightness
    bg = cv2.GaussianBlur(small, (51, 51), 0)
    illumination_std = float(np.std(bg))

    # Color saturation: photos tend to have warm/tinted ambient lighting cast
    hsv = cv2.cvtColor(
        cv2.resize(img, (small.shape[1], small.shape[0])), cv2.COLOR_BGR2HSV
    )
    mean_sat = float(np.mean(hsv[:, :, 1]))

    # High-white background ratio: electronic renders have uniform pure-white canvas
    near_white_ratio = float(np.mean(small > 246))

    skew_angle = estimate_skew_angle(small)

    if near_white_ratio > 0.65 and illumination_std < 14.0 and mean_sat < 12.0:
        quality = "electronic"
    elif illumination_std > 28.0 or mean_sat > 24.0 or abs(skew_angle) > 2.2:
        quality = "photo"
    else:
        quality = "scan"

    return {
        "quality": quality,
        "sharpness": round(sharpness, 2),
        "illumination_std": round(illumination_std, 2),
        "mean_saturation": round(mean_sat, 2),
        "skew_angle": round(skew_angle, 2),
    }


def estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small document rotation angle (-15..+15 deg) using edge lines."""
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180.0,
        threshold=80,
        minLineLength=max(40, gray.shape[1] // 8),
        maxLineGap=15,
    )
    if lines is None or len(lines) < 3:
        return 0.0

    angles: list[float] = []
    for line in lines:
        x1, y1, x2, y2 = line[0]
        dx = x2 - x1
        dy = y2 - y1
        if abs(dx) < 10:
            continue
        angle = float(np.degrees(np.arctan2(dy, dx)))
        if -15.0 <= angle <= 15.0:
            angles.append(angle)
    if len(angles) < 3:
        return 0.0
    return float(np.median(angles))


def _rotate_bound_white(img: np.ndarray, angle: float) -> np.ndarray:
    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    m = cv2.getRotationMatrix2D(center, angle, 1.0)
    cos = abs(m[0, 0])
    sin = abs(m[0, 1])
    new_w = int((h * sin) + (w * cos))
    new_h = int((h * cos) + (w * sin))
    m[0, 2] += (new_w / 2.0) - center[0]
    m[1, 2] += (new_h / 2.0) - center[1]
    return cv2.warpAffine(
        img,
        m,
        (new_w, new_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def _try_perspective_rectify(img: np.ndarray) -> tuple[np.ndarray, bool]:
    """Detect strong outer paper contour on photographed documents and flatten perspective."""
    h, w = img.shape[:2]
    scale = min(1.0, 900.0 / max(h, w))
    small = cv2.resize(img, (int(w * scale), int(h * scale)))
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(blurred, 50, 150)
    edged = cv2.dilate(edged, np.ones((3, 3), np.uint8), iterations=1)

    contours, _ = cv2.findContours(edged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img, False

    img_area = small.shape[0] * small.shape[1]
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < img_area * 0.35 or area > img_area * 0.96:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            pts = approx.reshape(4, 2).astype("float32") / scale
            rect = _order_quad_points(pts)
            (tl, tr, br, bl) = rect
            width_a = np.linalg.norm(br - bl)
            width_b = np.linalg.norm(tr - tl)
            max_w = int(max(width_a, width_b))
            height_a = np.linalg.norm(tr - br)
            height_b = np.linalg.norm(tl - bl)
            max_h = int(max(height_a, height_b))
            if max_w < 300 or max_h < 300:
                continue
            dst = np.array(
                [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
                dtype="float32",
            )
            m = cv2.getPerspectiveTransform(rect, dst)
            warped = cv2.warpPerspective(img, m, (max_w, max_h), flags=cv2.INTER_CUBIC)
            return warped, True

    return img, False


def _remove_illumination_shadow(img: np.ndarray) -> np.ndarray:
    """Normalize uneven camera shadows using morphological background division in LAB space."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))
    bg = cv2.morphologyEx(l_ch, cv2.MORPH_CLOSE, kernel)
    bg = cv2.GaussianBlur(bg, (31, 31), 0)
    norm_l = cv2.divide(l_ch, np.maximum(bg, 1), scale=255)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    enhanced_l = clahe.apply(norm_l)
    merged = cv2.merge((enhanced_l, a_ch, b_ch))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def _enhance_scan(img: np.ndarray) -> np.ndarray:
    """Enhance scanned pages: gentle denoise + LAB CLAHE + mild unsharp mask."""
    denoised = cv2.fastNlMeansDenoisingColored(img, None, 4, 4, 7, 15)
    lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8))
    l_ch = clahe.apply(l_ch)
    out = cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
    blur = cv2.GaussianBlur(out, (0, 0), 1.0)
    return cv2.addWeighted(out, 1.25, blur, -0.25, 0)


def _gentle_sharpen(img: np.ndarray) -> np.ndarray:
    blur = cv2.GaussianBlur(img, (0, 0), 0.8)
    return cv2.addWeighted(img, 1.15, blur, -0.15, 0)


def preprocess_page_worker(task: dict[str, Any]) -> dict[str, Any]:
    """
    Picklable top-level worker for ProcessPoolExecutor.
    Reads original page PNG, classifies quality, runs tailored preprocessing, and writes output PNG.
    """
    orig_path = Path(task["original_image_path"])
    out_path = Path(task["preprocessed_image_path"])
    mode: str = task.get("preprocess_mode", "auto")
    hint_quality: str = task.get("hint_quality", "unknown")

    img = cv2.imread(str(orig_path))
    if img is None:
        raise RuntimeError(f"无法读取页面图像: {orig_path}")

    metrics = assess_page_quality(img, hint_quality=hint_quality)
    effective_mode = metrics["quality"] if mode == "auto" else mode
    ops: list[str] = []

    processed = img.copy()

    if effective_mode == "none":
        ops.append("保留原图")
    elif effective_mode == "electronic":
        ops.append("电子版高保真渲染")
        if metrics["sharpness"] < 120.0:
            processed = _gentle_sharpen(processed)
            ops.append("轻度锐化")
    elif effective_mode == "scan":
        angle = estimate_skew_angle(cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY))
        if abs(angle) >= 0.45:
            processed = _rotate_bound_white(processed, angle)
            ops.append(f"纠偏({angle:+.1f}°)")
        processed = _enhance_scan(processed)
        ops.append("扫描去噪与对比度增强")
    elif effective_mode == "photo":
        rectified, did_rectify = _try_perspective_rectify(processed)
        if did_rectify:
            processed = rectified
            ops.append("透视矫正")
        angle = estimate_skew_angle(cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY))
        if abs(angle) >= 0.5:
            processed = _rotate_bound_white(processed, angle)
            ops.append(f"角度校正({angle:+.1f}°)")
        processed = _remove_illumination_shadow(processed)
        ops.append("光照阴影均衡")
        processed = cv2.fastNlMeansDenoisingColored(processed, None, 5, 5, 7, 15)
        processed = _gentle_sharpen(processed)
        ops.append("拍摄降噪锐化")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), processed)
    h, w = processed.shape[:2]

    return {
        "page_index": task["page_index"],
        "original_image_path": str(orig_path),
        "preprocessed_image_path": str(out_path),
        "width": int(w),
        "height": int(h),
        "detected_quality": metrics["quality"],
        "effective_mode": effective_mode,
        "preprocess_ops": ops,
        "quality_metrics": metrics,
    }
