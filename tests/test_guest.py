"""외부(위탁) 로그인: 문백 장비만, 팀 실적은 '사용 중'으로 가림 (core/guest.py)."""
import pandas as pd

from core import db, guest


def _eq():
    return pd.DataFrame({"id": [1, 2, 3], "name": ["문백 라인", "믹서", "오창 장비"],
                         "location": ["배터리연구지원센터(문백)", "", "배터리제조검증지원센터"],
                         "parent_id": [None, 1, None]})


def _logs():
    return pd.DataFrame({"id": [10, 11, 12], "equip_id": [2, 2, 3], "company": ["한국배터리", "주식회사 앤비티에스", "에코프로"],
                         "fee": [100, 0, 50], "brn": ["123", "", "456"], "detail": ["비밀", "", ""],
                         "entered_by": ["", "외부(NBTS)", ""], "hours": [8, 2, 8]})


def test_scope_is_munbaek_only():
    assert guest.scope_ids(_eq()) == {1, 2}


def test_limit_hides_team_rows():
    eq, logs = guest.limit(_eq(), _logs())
    assert set(eq["id"]) == {1, 2}
    assert list(logs["id"]) == [10, 11]  # 오창 실적은 아예 없음
    team = logs[logs["id"] == 10].iloc[0]
    assert team["company"] == guest.BUSY and team["fee"] == 0 and team["brn"] == "" and team["detail"] == ""
    assert team["hours"] == 8  # 겹침 확인용 시간은 남김
    own = logs[logs["id"] == 11].iloc[0]
    assert own["company"] == "주식회사 앤비티에스"


def test_hash_check(monkeypatch):
    monkeypatch.setattr(db, "get_settings", lambda: {"guest_pw_hash": guest.hash_pw("abcd")})
    assert guest.check("abcd") and not guest.check("abce") and not guest.check("")
    monkeypatch.setattr(db, "get_settings", lambda: {})
    assert not guest.check("abcd")  # 외부 비밀번호를 비우면 외부 로그인 꺼짐
