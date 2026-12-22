"""엑셀 내려받기 '다운로드할 수 없음 - 파일 없음' 막기 (2026-12-22).

내려받기 버튼을 누르면 서버가 파일을 만들어 잠시 메모리에 두고, 브라우저가 그 주소로 받아 감.
Streamlit 은 누군가의 화면이 다 그려질 때마다 '어느 화면에도 안 걸린 파일'을 치우는데 (두 번째 정리 때 지움),
누를 때 만든 파일은 처음부터 어느 화면에도 안 걸려 있음. 그래서 여러 사람이 동시에 쓰거나 서버가 바쁘면
브라우저가 받으러 오기 전에 지워져 '파일 없음'이 됨 (다시 누르면 보통 됨).
→ 누를 때 만든 파일은 KEEP_SEC 동안 치우지 않음. Streamlit 속이 바뀌어 맞지 않으면 아무것도 안 함 (예전 그대로).
"""
from __future__ import annotations

import threading
import time

KEEP_SEC = 300  # 5분: 느린 연결·바쁜 서버에도 충분. 파일은 몇십~몇백 KB 라 메모리 부담 없음
_born: dict[str, float] = {}
_lock = threading.Lock()


def apply() -> None:
    try:
        from streamlit.runtime import media_file_manager as mfm
        M = mfm.MediaFileManager
        if getattr(M, "_dl_keep_patched", False):
            return
        orig_exec, orig_inactive = M.execute_deferred, M._get_inactive_file_ids
    except Exception:  # noqa: BLE001 - Streamlit 이 바뀌면 기본 동작 그대로
        return

    def execute_deferred(self, file_id: str) -> str:
        url = orig_exec(self, file_id)
        fid = url.rsplit("/", 1)[-1].split(".", 1)[0]  # /media/<id>.xlsx → <id>
        with _lock:
            _born[fid] = time.monotonic()
        return url

    def _get_inactive_file_ids(self) -> set[str]:
        ids = orig_inactive(self)
        now = time.monotonic()
        with _lock:
            for fid, t in list(_born.items()):
                if now - t > KEEP_SEC:
                    del _born[fid]  # 시간이 지나면 예전처럼 치움
            keep = set(_born)
        return ids - keep

    M.execute_deferred = execute_deferred
    M._get_inactive_file_ids = _get_inactive_file_ids
    M._dl_keep_patched = True
