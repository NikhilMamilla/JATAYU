"""T-AUTH tests: login, lockout, tokens, roles. All on DEV services with throwaway passwords."""

from __future__ import annotations

import base64
import json
from dataclasses import replace
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from tests.api.helpers import TEST_SECRET, Harness
from tests.ingestion.conftest import synthetic_key

from saakshya.api.app import create_app
from saakshya.api.deps import ApiSettings
from saakshya.api.schemas import AuditAction, Role

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"


@pytest.fixture
def h() -> Harness:
    return Harness()


def _login(h: Harness, username: str, password: str) -> object:
    return h.client.post(LOGIN, json={"username": username, "password": password})


def _err(resp: object) -> dict[str, object]:
    body = resp.json()  # type: ignore[attr-defined]
    return dict(body["error"])


def _without_request_id(resp: object) -> dict[str, object]:
    err = _err(resp)
    err.pop("request_id")
    return err


# ---------------------------------------------------------------- login
def test_t_auth_01_login_success_returns_token_and_user(h: Harness) -> None:
    resp = _login(h, "officer1", h.passwords["officer1"])
    assert resp.status_code == 200  # type: ignore[attr-defined]
    body = resp.json()  # type: ignore[attr-defined]
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 3600
    assert body["user"]["username"] == "officer1"
    assert body["user"]["role"] == "officer"
    assert "password" not in json.dumps(body).lower()


def test_t_auth_02_username_is_case_insensitive(h: Harness) -> None:
    assert _login(h, "OFFICER1", h.passwords["officer1"]).status_code == 200  # type: ignore[attr-defined]


def test_t_auth_03_wrong_password_unknown_user_disabled_user_look_identical(h: Harness) -> None:
    analyst = h.services.get_user_by_username("analyst1")
    assert analyst is not None
    h.services.set_user(replace(analyst, disabled=True))
    wrong = _login(h, "officer1", "not-the-password")
    unknown = _login(h, "nobody", "not-the-password")
    disabled = _login(h, "analyst1", h.passwords["analyst1"])
    for resp in (wrong, unknown, disabled):
        assert resp.status_code == 401  # type: ignore[attr-defined]
    assert (
        _without_request_id(wrong) == _without_request_id(unknown) == _without_request_id(disabled)
    )
    assert _err(wrong)["code"] == "E-AUTH-001"


def test_t_auth_04_password_over_72_bytes_is_a_clean_failure_not_a_crash(h: Harness) -> None:
    resp = _login(h, "officer1", "€" * 25)  # 75 UTF-8 bytes, 25 characters
    assert resp.status_code == 401  # type: ignore[attr-defined]
    assert _err(resp)["code"] == "E-AUTH-001"


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "officer1", "password": ""},
        {"username": "", "password": "x"},
        {"username": "bad name!", "password": "x"},
        {"username": "officer1"},
        {"username": "officer1", "password": "x", "role": "admin"},
    ],
)
def test_t_auth_05_malformed_login_body_is_a_validation_error(
    h: Harness, payload: dict[str, str]
) -> None:
    resp = h.client.post(LOGIN, json=payload)
    assert resp.status_code == 422
    assert _err(resp)["code"] == "E-API-002"


def test_t_auth_06_lockout_after_max_failures_even_with_correct_password(h: Harness) -> None:
    for _ in range(h.settings.login_max_failures):
        assert _err(_login(h, "officer1", "wrong-password"))["code"] == "E-AUTH-001"
    locked = _login(h, "officer1", h.passwords["officer1"])
    assert locked.status_code == 429  # type: ignore[attr-defined]
    assert _err(locked)["code"] == "E-AUTH-005"
    assert _err(locked)["retryable"] is True


def test_t_auth_07_lockout_expires(h: Harness) -> None:
    for _ in range(h.settings.login_max_failures):
        _login(h, "officer1", "wrong-password")
    h.clock.advance(timedelta(minutes=h.settings.login_lockout_minutes, seconds=1))
    assert _login(h, "officer1", h.passwords["officer1"]).status_code == 200  # type: ignore[attr-defined]


def test_t_auth_08_success_resets_the_failure_counter(h: Harness) -> None:
    for _ in range(h.settings.login_max_failures - 1):
        _login(h, "officer1", "wrong-password")
    assert _login(h, "officer1", h.passwords["officer1"]).status_code == 200  # type: ignore[attr-defined]
    for _ in range(h.settings.login_max_failures - 1):
        _login(h, "officer1", "wrong-password")
    assert _login(h, "officer1", h.passwords["officer1"]).status_code == 200  # type: ignore[attr-defined]


def test_t_auth_09_lockout_of_one_user_does_not_lock_another(h: Harness) -> None:
    for _ in range(h.settings.login_max_failures):
        _login(h, "officer1", "wrong-password")
    assert _login(h, "admin1", h.passwords["admin1"]).status_code == 200  # type: ignore[attr-defined]


def test_t_auth_10_login_attempts_are_audited_without_raw_username(h: Harness) -> None:
    _login(h, "officer1", "wrong-password")
    _login(h, "someone-typed-a-password-here", "x")
    _login(h, "officer1", h.passwords["officer1"])
    events, _ = h.services.list_audit(None, None, 0, 100)
    actions = [e.action for e in events]
    assert actions.count(AuditAction.AUTH_LOGIN_FAILED) == 2
    assert actions.count(AuditAction.AUTH_LOGIN_SUCCEEDED) == 1
    dumped = json.dumps([e.model_dump(mode="json") for e in events])
    assert "someone-typed-a-password-here" not in dumped
    assert "wrong-password" not in dumped


_WRONG = synthetic_key("auth-per-address-wrong")


def _per_address(h: Harness) -> int:
    return 10 * h.settings.login_max_failures


def test_t_auth_45_many_names_from_one_address_get_locked(h: Harness) -> None:
    named_lock = Harness()
    for _ in range(named_lock.settings.login_max_failures):
        _login(named_lock, "officer1", _WRONG)
    for i in range(_per_address(h)):  # one guess per name: no name reaches its own limit
        assert _err(_login(h, f"guess{i}", _WRONG))["code"] == "E-AUTH-001"
    locked = _login(h, "officer1", h.passwords["officer1"])
    assert locked.status_code == 429  # type: ignore[attr-defined]
    # the same answer as a locked name: it tells nothing about which names exist
    assert _without_request_id(locked) == _without_request_id(
        _login(named_lock, "officer1", named_lock.passwords["officer1"])
    )
    h.clock.advance(timedelta(minutes=h.settings.login_lockout_minutes, seconds=1))
    assert _login(h, "officer1", h.passwords["officer1"]).status_code == 200  # type: ignore[attr-defined]


def test_t_auth_46_a_locked_address_does_not_lock_another_address(h: Harness) -> None:
    for i in range(_per_address(h)):
        _login(h, f"guess{i}", _WRONG)
    assert _login(h, "admin1", h.passwords["admin1"]).status_code == 429  # type: ignore[attr-defined]
    other = TestClient(h.app, raise_server_exceptions=False, client=("203.0.113.7", 50000))
    resp = other.post(LOGIN, json={"username": "admin1", "password": h.passwords["admin1"]})
    assert resp.status_code == 200


def test_t_auth_47_normal_sign_ins_with_typos_never_reach_the_address_limit(h: Harness) -> None:
    users = ["admin1", "officer1", "officer2", "analyst1"]
    for _ in range(2):  # a long demo day on one laptop: every user signs in, after a few typos each
        for name in users:
            for _ in range(h.settings.login_max_failures - 1):
                assert _err(_login(h, name, _WRONG))["code"] == "E-AUTH-001"
            assert _login(h, name, h.passwords[name]).status_code == 200  # type: ignore[attr-defined]


# ---------------------------------------------------------------- tokens
def test_t_auth_11_me_with_valid_token(h: Harness) -> None:
    resp = h.client.get(ME, headers=h.bearer(h.login("analyst1")))
    assert resp.status_code == 200
    assert resp.json()["role"] == "analyst"


@pytest.mark.parametrize(
    "header", [None, "", "Bearer", "Basic abc", "Bearer not-a-jwt", "Token abc"]
)
def test_t_auth_12_missing_or_malformed_authorization(h: Harness, header: str | None) -> None:
    headers = {} if header is None else {"Authorization": header}
    resp = h.client.get(ME, headers=headers)
    assert resp.status_code == 401
    assert _err(resp)["code"] == "E-AUTH-004"


def _claims(h: Harness, username: str) -> dict[str, object]:
    token = h.login(username)
    return dict(jwt.decode(token, options={"verify_signature": False}))


def test_t_auth_13_expired_token(h: Harness) -> None:
    h.clock.advance(timedelta(minutes=-(h.settings.access_token_minutes + 1)))
    token = h.login("officer1")
    resp = h.client.get(ME, headers=h.bearer(token))
    assert resp.status_code == 401
    assert _err(resp)["code"] == "E-AUTH-002"


def test_t_auth_14_alg_none_token_rejected(h: Harness) -> None:
    claims = _claims(h, "officer1")
    token = jwt.encode(claims, None, algorithm="none")
    assert _err(h.client.get(ME, headers=h.bearer(token)))["code"] == "E-AUTH-004"


@pytest.mark.parametrize(
    ("key", "alg"),
    [
        (b"another-secret-of-at-least-thirty-two-bytes!!", "HS256"),
        (TEST_SECRET.get_secret_value().encode(), "HS384"),
    ],
)
def test_t_auth_15_wrong_secret_or_algorithm_rejected(h: Harness, key: bytes, alg: str) -> None:
    token = jwt.encode(_claims(h, "officer1"), key, algorithm=alg)
    assert _err(h.client.get(ME, headers=h.bearer(token)))["code"] == "E-AUTH-004"


def test_t_auth_16_tampered_payload_rejected(h: Harness) -> None:
    head, _payload, sig = h.login("analyst1").split(".")
    claims = _claims(h, "analyst1")
    claims["role"] = "admin"
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    resp = h.client.get(ME, headers=h.bearer(f"{head}.{forged}.{sig}"))
    assert _err(resp)["code"] == "E-AUTH-004"


def test_t_auth_17_logout_revokes_the_token(h: Harness) -> None:
    token = h.login("officer1")
    assert h.client.post("/api/v1/auth/logout", headers=h.bearer(token)).status_code == 204
    assert _err(h.client.get(ME, headers=h.bearer(token)))["code"] == "E-AUTH-004"
    events, _ = h.services.list_audit(None, AuditAction.AUTH_LOGOUT, 0, 10)
    assert len(events) == 1


def test_t_auth_18_role_is_reread_from_store_not_trusted_from_token(h: Harness) -> None:
    token = h.login("officer1")
    officer = h.services.get_user_by_username("officer1")
    assert officer is not None
    h.services.set_user(replace(officer, role=Role.ANALYST))
    resp = h.client.get(ME, headers=h.bearer(token))
    assert resp.json()["role"] == "analyst"


def test_t_auth_19_disabled_user_cannot_use_old_token(h: Harness) -> None:
    token = h.login("officer1")
    officer = h.services.get_user_by_username("officer1")
    assert officer is not None
    h.services.set_user(replace(officer, disabled=True))
    resp = h.client.get(ME, headers=h.bearer(token))
    assert resp.status_code == 403
    assert _err(resp)["code"] == "E-AUTH-006"


def test_t_auth_20_token_never_appears_in_urls_or_logs_paths(h: Harness) -> None:
    resp = h.client.post(LOGIN, json={"username": "officer1", "password": h.passwords["officer1"]})
    token = resp.json()["access_token"]
    assert token not in str(resp.url)
    assert "access_token" not in resp.headers.get("location", "")


# ---------------------------------------------------------------- secrets and startup
def test_t_auth_21_short_secret_refused() -> None:
    with pytest.raises(ValueError, match="at least 32 bytes"):
        ApiSettings.from_env({"SAAKSHYA_ENV": "dev", "SAAKSHYA_AUTH_SECRET": "too-short"})


def test_t_auth_22_missing_secret_outside_dev_refuses_to_start() -> None:
    with pytest.raises(RuntimeError, match="SAAKSHYA_AUTH_SECRET"):
        create_app(settings=ApiSettings(env="production", bcrypt_cost=4))


def test_t_auth_23_dev_without_secret_starts_with_a_random_one() -> None:
    app = create_app(settings=ApiSettings(env="dev", bcrypt_cost=4))
    assert TestClient(app).get("/api/v1/health").status_code == 200


def test_t_auth_24_demo_mode_prints_generated_passwords_once(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = create_app(settings=ApiSettings(env="dev", demo_data=True, bcrypt_cost=4))
    err = capsys.readouterr().err
    assert "DEV ONLY" in err
    assert "officer1" in err and "analyst1" in err and "admin1" in err
    assert TestClient(app).get("/api/v1/ready").status_code == 200
