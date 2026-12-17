"""장비 카드 사진 파일 주소 (core.photos.file_url) — 2026-12-17."""
import base64
import io
import os

from PIL import Image

from core import photos


def _b64(color=(200, 100, 50)) -> str:
    bio = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(bio, "JPEG")
    return base64.b64encode(bio.getvalue()).decode()


def test_file_url_writes_same_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(photos, "_PH_DIR", str(tmp_path))
    monkeypatch.setattr(photos, "_url_of", {})
    b = _b64()
    url = photos.file_url(b)
    assert url.startswith("app/static/ph/") and url.endswith(".jpg")
    name = url.rsplit("/", 1)[1]
    assert len(name) == 32 + 4
    assert (tmp_path / name).read_bytes() == base64.b64decode(b)
    assert photos.file_url(b) == url  # 같은 사진 = 같은 주소
    assert photos.file_url(_b64((0, 0, 255))) != url  # 다른 사진 = 다른 주소
    assert not [p for p in os.listdir(tmp_path) if p.endswith(".tmp")]


def test_missing_file_is_recreated(tmp_path, monkeypatch):
    monkeypatch.setattr(photos, "_PH_DIR", str(tmp_path))
    monkeypatch.setattr(photos, "_url_of", {})
    b = _b64()
    name = photos.file_url(b).rsplit("/", 1)[1]
    os.remove(tmp_path / name)  # 서버가 다시 켜져 폴더가 빈 경우
    assert photos.file_url(b).endswith(name)
    assert (tmp_path / name).is_file()


def test_fallback_to_base64(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x")  # 폴더를 만들 수 없는 경우
    monkeypatch.setattr(photos, "_PH_DIR", str(blocker / "ph"))
    monkeypatch.setattr(photos, "_url_of", {})
    b = _b64()
    assert photos.file_url(b) == photos.data_uri(b)
    assert photos.file_url("이건 사진 아님!!") == photos.data_uri("이건 사진 아님!!")
    assert photos.file_url("") == ""
