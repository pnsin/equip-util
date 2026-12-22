"""누를 때 만든 내려받기 파일이 다른 사람 화면 정리 두 번에 지워지지 않는지 (2026-12-22 '파일 없음')."""
import pytest
from streamlit.runtime.media_file_manager import MediaFileManager
from streamlit.runtime.media_file_storage import MediaFileStorageError
from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage


def _click(mgr):
    mgr._deferred_callables["ph"] = {"callable": lambda: b"xlsx-bytes", "mimetype": "application/octet-stream",
                                     "filename": "a.xlsx", "coordinates": "c", "session_id": "s", "element_id": ""}
    url = mgr.execute_deferred("ph")
    return url.rsplit("/", 1)[-1]


def _two_cleanups_then_fetch(mgr):
    name = _click(mgr)
    mgr.remove_orphaned_files()  # 다른 화면 다 그림 (표시)
    mgr.remove_orphaned_files()  # 또 다른 화면 다 그림 (지움)
    return mgr._storage.get_file(name)


def test_unpatched_streamlit_loses_file():
    from streamlit.runtime import media_file_manager as mfm
    if getattr(mfm.MediaFileManager, "_dl_keep_patched", False):
        pytest.skip("already patched in this process")
    with pytest.raises(MediaFileStorageError):
        _two_cleanups_then_fetch(MediaFileManager(MemoryMediaFileStorage("/media")))


def test_patched_keeps_file(monkeypatch):
    from core import download_patch
    download_patch.apply()
    mgr = MediaFileManager(MemoryMediaFileStorage("/media"))
    assert _two_cleanups_then_fetch(mgr).content == b"xlsx-bytes"
    # 시간이 지나면 예전처럼 치움
    monkeypatch.setattr(download_patch, "KEEP_SEC", -1)
    mgr.remove_orphaned_files(); mgr.remove_orphaned_files()
    assert not mgr._storage._files_by_id
