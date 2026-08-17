from auth import Session, get_user_id


def test_get_user_id_with_valid_token():
    s = Session(token="user123:abc")
    assert get_user_id(s) == "user123"


def test_get_user_id_with_none_token_returns_none():
    s = Session(token=None)
    assert get_user_id(s) is None
