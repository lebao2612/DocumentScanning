"""
Production guards for Render Free Tier (512 MB RAM) & Gemini Free Tier Quota:
1. Per-IP sliding-window rate limiter (per-minute + per-day) reading real client IP behind Render proxy.
2. Upload size & count validator (per-file and total payload) rejecting oversized files cleanly with HTTP 413.
3. Concurrency semaphore bounding simultaneous AI/PDF jobs so 512 MB RAM never OOMs.
"""

import asyncio
from collections import deque
import logging
from pathlib import Path
import threading
import time
from typing import Deque, Dict, List, Tuple

from fastapi import HTTPException, Request, UploadFile

from core.config import settings
from services.input_extractor import ALL_SUPPORTED_EXTS, IMAGE_EXTS

logger = logging.getLogger("lesson_plan_digitizer.guards")

_ONE_MINUTE = 60.0
_ONE_DAY = 86400.0
_MB = 1024 * 1024


def get_client_ip(request: Request) -> str:
    """Extracts the real client IP behind reverse proxies such as Render, Cloudflare, or Vercel."""
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        first_ip = xff.split(",")[0].strip()
        if first_ip:
            return first_ip
    x_real = request.headers.get("x-real-ip", "").strip()
    if x_real:
        return x_real
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class InMemoryIPRateLimiter:
    """
    Lightweight thread-safe sliding-window rate limiter (minute + day) per client IP.
    Automatically prunes expired timestamps so memory stays tiny.
    """

    def __init__(self, per_minute: int, per_day: int):
        self.per_minute = max(1, per_minute)
        self.per_day = max(1, per_day)
        self._lock = threading.Lock()
        self._history: Dict[str, Deque[float]] = {}
        self._last_gc = time.monotonic()

    def _prune_old(self, now: float) -> None:
        if now - self._last_gc < 300.0:
            return
        self._last_gc = now
        cutoff = now - _ONE_DAY
        stale_ips = []
        for ip, dq in self._history.items():
            while dq and dq[0] < cutoff:
                dq.popleft()
            if not dq:
                stale_ips.append(ip)
        for ip in stale_ips:
            self._history.pop(ip, None)

    def check(self, request: Request) -> str:
        ip = get_client_ip(request)
        now = time.monotonic()

        with self._lock:
            self._prune_old(now)
            dq = self._history.setdefault(ip, deque())
            day_cutoff = now - _ONE_DAY
            while dq and dq[0] < day_cutoff:
                dq.popleft()

            # Check per-day quota
            if len(dq) >= self.per_day:
                retry_sec = max(60, int(dq[0] + _ONE_DAY - now))
                retry_hrs = max(1, round(retry_sec / 3600))
                logger.warning(f"Daily rate limit exceeded for IP={ip} ({len(dq)}/{self.per_day})")
                raise HTTPException(
                    status_code=429,
                    detail=(
                        f"Bạn đã dùng hết giới hạn {self.per_day} lượt AI hôm nay cho địa chỉ mạng này. "
                        f"Vui lòng quay lại sau khoảng {retry_hrs} giờ (tính năng chỉnh sửa & tải PPTX/Word vẫn dùng bình thường)."
                    ),
                    headers={"Retry-After": str(retry_sec)},
                )

            # Check per-minute burst quota
            min_cutoff = now - _ONE_MINUTE
            recent_in_min = [ts for ts in dq if ts >= min_cutoff]
            if len(recent_in_min) >= self.per_minute:
                retry_sec = max(1, int(recent_in_min[0] + _ONE_MINUTE - now) + 1)
                logger.warning(f"Minute rate limit exceeded for IP={ip} ({len(recent_in_min)}/{self.per_minute})")
                raise HTTPException(
                    status_code=429,
                    detail=(
                        f"Bạn thao tác quá nhanh (tối đa {self.per_minute} lượt AI/phút). "
                        f"Vui lòng đợi {retry_sec} giây rồi thử lại."
                    ),
                    headers={"Retry-After": str(retry_sec)},
                )

            dq.append(now)
        return ip


ai_rate_limiter = InMemoryIPRateLimiter(
    per_minute=settings.RATE_LIMIT_PER_MINUTE,
    per_day=settings.RATE_LIMIT_PER_DAY,
)

ai_concurrency_semaphore = asyncio.Semaphore(max(1, settings.MAX_CONCURRENT_AI_JOBS))


async def read_and_validate_uploads(files: List[UploadFile]) -> List[Tuple[str, bytes]]:
    """
    Validates file extensions, counts, per-file size limits, and total upload budget
    calibrated for Render Free Tier (512 MB RAM).
    """
    if not files:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng tải lên ít nhất 1 file (Ảnh, PDF hoặc Word .docx).",
        )

    max_total_bytes = settings.MAX_TOTAL_UPLOAD_MB * _MB
    max_doc_bytes = settings.MAX_DOC_FILE_MB * _MB
    max_img_bytes = settings.MAX_IMAGE_FILE_MB * _MB
    max_images = settings.MAX_IMAGE_FILES

    raw_items: List[Tuple[str, bytes]] = []
    total_bytes = 0
    image_count = 0

    for uf in files:
        fname = uf.filename or "upload.png"
        ext = Path(fname).suffix.lower()
        if ext and ext not in ALL_SUPPORTED_EXTS:
            raise HTTPException(
                status_code=400,
                detail=f"Định dạng file '{fname}' chưa được hỗ trợ. Vui lòng chọn Ảnh (JPG/PNG/WEBP), PDF hoặc Word (.docx).",
            )

        is_image = (ext in IMAGE_EXTS) or ((uf.content_type or "").startswith("image/"))
        if is_image:
            image_count += 1
            if image_count > max_images:
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"Tối đa {max_images} ảnh mỗi lần quét để đảm bảo tốc độ và ổn định máy chủ. "
                        "Nếu tài liệu dài hơn, hãy ghép thành file PDF hoặc chia làm 2 đợt quét."
                    ),
                )

        per_file_limit = max_img_bytes if is_image else max_doc_bytes
        per_file_limit_mb = settings.MAX_IMAGE_FILE_MB if is_image else settings.MAX_DOC_FILE_MB

        # Read with +1 byte cap so an enormous file never gets fully buffered in RAM
        chunk = await uf.read(per_file_limit + 1)
        if len(chunk) > per_file_limit:
            kind_lbl = "Ảnh" if is_image else "File tài liệu"
            raise HTTPException(
                status_code=413,
                detail=(
                    f"{kind_lbl} '{fname}' vượt quá dung lượng tối đa {per_file_limit_mb} MB. "
                    "Vui lòng nén nhẹ file hoặc chọn khoảng trang nhỏ hơn."
                ),
            )

        total_bytes += len(chunk)
        if total_bytes > max_total_bytes:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Tổng dung lượng các file tải lên vượt quá {settings.MAX_TOTAL_UPLOAD_MB} MB. "
                    "Vui lòng chia nhỏ file hoặc giảm số lượng ảnh mỗi lần quét."
                ),
            )

        raw_items.append((fname, chunk))

    return raw_items
