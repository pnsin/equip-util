"""장비 사진을 구글 시트 한 칸(50,000자)에 들어가게 줄입니다.

사진은 JPEG 로 줄여 base64 글자로 저장합니다. 큰 사진(photo)은 40,000자 안,
카드에 쓰는 작은 사진(thumb)은 12,000자 안으로 맞춥니다.
"""
from __future__ import annotations

import base64
import io

PHOTO_MAX = 40000
THUMB_MAX = 12000


def _fit(img, long_side: int, limit: int) -> str:
    from PIL import Image
    side = long_side
    while True:
        im = img.copy()
        im.thumbnail((side, side), Image.LANCZOS)
        for q in (82, 74, 66, 58, 50):
            bio = io.BytesIO()
            im.save(bio, "JPEG", quality=q, optimize=True, progressive=True)
            b = base64.b64encode(bio.getvalue()).decode()
            if len(b) <= limit:
                return b
        side = int(side * 0.8)
        if side < 80:
            return b


def shrink(data: bytes) -> tuple[str, str]:
    """(작은 사진, 큰 사진) base64. 사진이 아니면 ValueError."""
    from PIL import Image, ImageOps
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
    except Exception as e:  # noqa: BLE001
        raise ValueError("사진 파일이 아니에요") from e
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")
    return _fit(img, 360, THUMB_MAX), _fit(img, 1100, PHOTO_MAX)


def data_uri(b64: str) -> str:
    return f"data:image/jpeg;base64,{b64}" if b64 else ""


# ── 2026-12-17 속도: 장비 카드 사진을 파일 주소로 ────────────────────────
# 화면을 다시 그릴 때마다 사진(base64 글자, 카드 목록 약 300KB)을 다시 보내지 않도록,
# 같은 사진을 static/ph/<내용 해시>.jpg 파일로 한 번 만들어 두고 주소(app/static/...)로 보여 줍니다.
# 브라우저는 한 번 받은 파일을 보관해서 다시 받지 않습니다.
# - 원본은 늘 구글 시트(장비사진 탭). 파일은 거기서 다시 만들 수 있는 복사본일 뿐이라,
#   서버가 다시 켜져 폴더가 비어도 다음 화면에서 저절로 다시 만들어집니다.
# - 파일 이름 = 사진 내용의 SHA-256 앞 32자: 사진을 가진 사람만 알 수 있어 짐작할 수 없음.
#   사진을 바꾸면 이름도 바뀌어 예전 사진이 보일 일이 없음.
# - 앱 로그인 없이도 주소만 알면 열리므로 '장비 카드 장비 사진'에만 씁니다 (사용자 OK 2026-12-17:
#   i-Tube 에 이미 공개된 장비 사진). 장비 히스토리 사진 등 다른 사진·자료에는 쓰지 말 것.
# - 파일을 못 만들면(쓰기 금지 등) 예전처럼 base64 로 보여 줍니다.
# - static/ph/ 는 .gitignore: 실제 사진을 git(공개 저장소)에 올리지 않음.

import binascii
import hashlib
import os
import threading

_PH_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "ph")
_url_of: dict[str, str] = {}


def _write_file(b64: str) -> str | None:
    name = hashlib.sha256(b64.encode()).hexdigest()[:32] + ".jpg"
    path = os.path.join(_PH_DIR, name)
    if not os.path.isfile(path):
        raw = base64.b64decode(b64, validate=True)
        os.makedirs(_PH_DIR, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, path)  # 다 쓴 뒤에 이름을 붙여, 반쯤 쓴 파일이 보이지 않게
    return name


def file_url(b64: str) -> str:
    """장비 카드 사진 주소. 파일을 못 만들면 예전 base64 (data_uri) 를 돌려줌."""
    if not b64:
        return ""
    name = _url_of.get(b64)
    if name and os.path.isfile(os.path.join(_PH_DIR, name)):
        return f"app/static/ph/{name}"
    try:
        name = _write_file(b64)
    except (OSError, ValueError, binascii.Error):
        return data_uri(b64)
    _url_of[b64] = name
    return f"app/static/ph/{name}"
