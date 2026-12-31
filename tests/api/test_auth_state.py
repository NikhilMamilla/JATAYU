"""T-AUTH-30..39: sign-in locks and signed-out tokens are kept in the store, so a restart keeps them. Rishith.

A "restart" is a second app built on the same database file: it shares nothing with the first but the file and the
signing secret, exactly like a new API process. The dev services (no database) keep the old in-memory state; the
old tests in test_auth.py cover that path unchanged.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
from datetime import timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from tests.api.helpers import TEST_SECRET, FakeClock, Harness
from tests.ingestion.conftest import synthetic_key

from saakshya.api.app import create_app
from saakshya.api.auth import LoginLimiter, PasswordHasher
from saakshya.api.deps import ApiSettings
from saakshya.api.lifecycle_services import LifecycleServices
from saakshya.api.schemas import Role
from saakshya.store import db
from saakshya.store.repos import auth_state

pytestmark = pytest.mark.unit

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
LOGOUT = "/api/v1/auth/logout"


def _password(username: str) -> str:
    return synthetic_key(f"auth-state-{username}")


def _err(resp: Response) -> str:
    return str(resp.json()["error"]["code"])


class Restarts:
    """One database file with two users; `start()` builds a fresh app (a new process) over it."""

    def __init__(self, tmp_path: Path) -> None:
        self.path = str(tmp_path / "auth.db")
        self.clock = FakeClock()
        seed = LifecycleServices(self.path, self.clock)
        hasher = PasswordHasher(4)
        admin = seed.create_user(
            username="admin1",
            role=Role.ADMIN,
            password_hash=hasher.hash(_password("admin1")),
            created_by=None,
            request_id="req-seed-admin1",
        )
        seed.create_user(
            username="officer1",
            role=Role.OFFICER,
            password_hash=hasher.hash(_password("officer1")),
            created_by=admin,
            request_id="req-seed-officer1",
        )
        self.settings = ApiSettings(
            env="staging",
            auth_secret=TEST_SECRET,
            bcrypt_cost=4,
            services_backend="store",
            database_path=self.path,
        )

    def start(self) -> TestClient:
        return TestClient(
            create_app(settings=self.settings, clock=self.clock), raise_server_exceptions=False
        )

    @staticmethod
    def login(client: TestClient, username: str, password: str | None = None) -> Response:
        return client.post(
            LOGIN, json={"username": username, "password": password or _password(username)}
        )

    def token(self, client: TestClient, username: str) -> str:
        resp = self.login(client, username)
        assert resp.status_code == 200, resp.text
        return str(resp.json()["access_token"])

    def rows(self, table: str) -> list[dict[str, object]]:
        conn = db.connect(self.path)
        try:
            return [dict(r) for r in conn.execute(f"SELECT * FROM {table}")]
        finally:
            conn.close()

    def drop(self, table: str) -> None:
        conn = db.connect(self.path)
        try:
            conn.execute(f"DROP TABLE {table}")
        finally:
            conn.close()


@pytest.fixture
def r(tmp_path: Path) -> Restarts:
    return Restarts(tmp_path)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _wrong() -> str:
    return synthetic_key("auth-state-wrong")


# ---------------------------------------------------------------- the two promises
def test_t_auth_30_a_signed_out_token_stays_refused_after_a_restart(r: Restarts) -> None:
    first, second = r.start(), r.start()
    token = r.token(first, "officer1")
    assert second.get(ME, headers=_bearer(token)).status_code == 200  # same secret: valid on both
    assert first.post(LOGOUT, headers=_bearer(token)).status_code == 204
    refused = second.get(ME, headers=_bearer(token))
    assert refused.status_code == 401
    assert _err(refused) == "E-AUTH-004"
    assert (
        _err(r.start().get(ME, headers=_bearer(token))) == "E-AUTH-004"
    )  # and after one more restart
    other = r.token(second, "officer1")  # signing in again still works
    assert second.get(ME, headers=_bearer(other)).status_code == 200


def test_t_auth_31_a_locked_sign_in_stays_locked_after_a_restart(r: Restarts) -> None:
    first = r.start()
    for _ in range(r.settings.login_max_failures):
        assert _err(r.login(first, "officer1", _wrong())) == "E-AUTH-001"
    second = r.start()
    locked = r.login(second, "officer1")  # the right password, on a new process
    assert locked.status_code == 429
    assert _err(locked) == "E-AUTH-005"
    assert r.login(second, "admin1").status_code == 200  # another user is not locked


def test_t_auth_48_a_locked_address_stays_locked_after_a_restart(r: Restarts) -> None:
    first = r.start()
    for i in range(10 * r.settings.login_max_failures):
        assert _err(r.login(first, f"guess{i}", _wrong())) == "E-AUTH-001"
    second = r.start()
    assert _err(r.login(second, "admin1")) == "E-AUTH-005"  # the right password, a new process
    dumped = json.dumps(r.rows("login_failures"))
    assert "guess" not in dumped and "testclient" not in dumped  # only hashes are kept


def test_t_auth_32_the_lock_ends_at_the_right_time(r: Restarts) -> None:
    first = r.start()
    for _ in range(r.settings.login_max_failures):
        r.login(first, "officer1", _wrong())
    second = r.start()
    r.clock.advance(timedelta(minutes=r.settings.login_lockout_minutes, seconds=-1))
    assert r.login(second, "officer1").status_code == 429  # one second before the end
    r.clock.advance(timedelta(seconds=1))
    assert r.login(second, "officer1").status_code == 200  # at the end: open again (as in memory)
    assert r.rows("login_failures") == []  # and a success clears the counter


def test_t_auth_33_failures_below_the_limit_carry_over_and_a_success_resets_them(
    r: Restarts,
) -> None:
    first = r.start()
    for _ in range(r.settings.login_max_failures - 1):
        r.login(first, "officer1", _wrong())
    second = r.start()
    assert _err(r.login(second, "officer1", _wrong())) == "E-AUTH-001"  # this one is the limit
    assert r.login(second, "officer1").status_code == 429
    r.clock.advance(timedelta(minutes=r.settings.login_lockout_minutes))
    assert r.login(second, "officer1").status_code == 200
    for _ in range(r.settings.login_max_failures - 1):
        r.login(second, "officer1", _wrong())
    assert r.login(r.start(), "officer1").status_code == 200  # counted again from zero


# ---------------------------------------------------------------- what is stored
def test_t_auth_34_no_user_name_password_or_token_is_stored(r: Restarts) -> None:
    client = r.start()
    r.login(client, "officer1", _wrong())
    r.login(client, "someone-typed-a-password-here", _wrong())
    token = r.token(client, "admin1")
    client.post(LOGOUT, headers=_bearer(token))
    stored = json.dumps(r.rows("login_failures") + r.rows("revoked_tokens"))
    for secret_text in (
        "officer1",
        "someone-typed-a-password-here",
        _wrong(),
        _password("admin1"),
        token,
    ):
        assert secret_text not in stored
    for row in r.rows("login_failures"):
        assert re.fullmatch(r"[0-9a-f]{64}", str(row["key_hash"]))
    jti = jwt.decode(token, options={"verify_signature": False})["jti"]
    assert [row["jti"] for row in r.rows("revoked_tokens")] == [jti]


def test_t_auth_35_the_key_is_a_sha256_of_the_name_and_the_address() -> None:
    key = LoginLimiter.key("Officer1", "10.0.0.1")
    assert key == LoginLimiter.key("OFFICER1", "10.0.0.1")  # names are case-insensitive
    assert key != LoginLimiter.key("officer1", "10.0.0.2")
    assert key != LoginLimiter.key("officer", "110.0.0.1")  # no gluing ambiguity
    assert re.fullmatch(r"[0-9a-f]{64}", key)
    assert key == hashlib.sha256(b"officer1\x0010.0.0.1").hexdigest()


def test_t_auth_36_expired_rows_are_removed_when_writing(r: Restarts) -> None:
    services = LifecycleServices(r.path, r.clock)
    state = services.auth_state()
    now = r.clock.now()
    state.revoke("jti-old", now + timedelta(minutes=5), now)
    state.revoke("jti-keep", now + timedelta(hours=2), now)
    lockout = timedelta(minutes=15)
    for _ in range(5):
        state.record_failure("a" * 64, now, 5, lockout)  # locked until now + 15 min
    state.record_failure("b" * 64, now, 5, lockout)  # one failure, not locked
    later = now + timedelta(hours=1)
    state.revoke("jti-new", later + timedelta(hours=1), later)
    assert sorted(str(row["jti"]) for row in r.rows("revoked_tokens")) == ["jti-keep", "jti-new"]
    state.record_failure("c" * 64, later, 5, lockout)
    keys = sorted(str(row["key_hash"]) for row in r.rows("login_failures"))
    assert keys == ["c" * 64]  # the ended lock and the stale counter are gone


def test_t_auth_37_concurrent_failures_are_all_counted(r: Restarts) -> None:
    services = LifecycleServices(r.path, r.clock)
    state = services.auth_state()
    now = r.clock.now()
    key = "d" * 64
    threads, per_thread, limit = 8, 6, 10
    started: list[bool] = []
    guard = threading.Lock()
    barrier = threading.Barrier(threads)

    def worker() -> None:
        barrier.wait()
        for _ in range(per_thread):
            result = state.record_failure(key, now, limit, timedelta(minutes=15))
            with guard:
                started.append(result)

    pool = [threading.Thread(target=worker) for _ in range(threads)]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    total = threads * per_thread
    (row,) = r.rows("login_failures")
    assert row["failures"] == total  # no lost update
    assert started.count(True) == total - (
        limit - 1
    )  # every failure from the limit on reports a lock
    assert state.is_locked(key, now)


# ---------------------------------------------------------------- fail closed
def test_t_auth_38_an_unreadable_token_list_refuses_the_request(r: Restarts) -> None:
    client = r.start()
    token = r.token(client, "officer1")
    r.drop("revoked_tokens")
    resp = client.get(ME, headers=_bearer(token))
    assert resp.status_code == 503
    assert _err(resp) == "E-SYS-002"


def test_t_auth_39_an_unreadable_lock_list_refuses_the_sign_in(r: Restarts) -> None:
    client = r.start()
    r.drop("login_failures")
    resp = r.login(client, "officer1")  # even the right password
    assert resp.status_code == 503
    assert _err(resp) == "E-SYS-002"
    assert "access_token" not in resp.text


# ---------------------------------------------------------------- which backend keeps what
def test_t_auth_40_the_store_keeps_the_state_and_dev_mode_keeps_memory(r: Restarts) -> None:
    store_app = create_app(settings=r.settings, clock=r.clock)
    assert store_app.state.auth.tokens.persistent is True
    assert store_app.state.auth.limiter.persistent is True
    dev = Harness()
    assert dev.app.state.auth.tokens.persistent is False
    assert dev.app.state.auth.limiter.persistent is False


def test_t_auth_41_the_migration_adds_both_tables() -> None:
    conn = db.connect(":memory:")
    db.migrate(conn)
    revoked = {row["name"] for row in conn.execute("PRAGMA table_info(revoked_tokens)")}
    failures = {row["name"] for row in conn.execute("PRAGMA table_info(login_failures)")}
    assert revoked == {"jti", "expires_at"}
    assert failures == {"key_hash", "failures", "locked_until", "updated_at"}


def test_t_auth_42_a_new_database_is_at_version_13_with_both_tables_empty(tmp_path: Path) -> None:
    conn = db.connect_and_migrate(str(tmp_path / "new.db"))
    assert db._schema_version(conn) == 13
    for table in ("revoked_tokens", "login_failures"):
        assert conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"] == 0


def test_t_auth_43_a_database_at_0011_is_upgraded_and_keeps_its_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, steps = str(tmp_path / "old.db"), db._available_migrations()
    with monkeypatch.context() as patch:
        patch.setattr(db, "_available_migrations", lambda: steps[:11])
        old = db.connect_and_migrate(path)
    assert db._schema_version(old) == 11
    assert (
        old.execute("SELECT name FROM sqlite_master WHERE name = 'revoked_tokens'").fetchone()
        is None
    )
    with db.transaction(old):
        old.execute(
            "INSERT INTO users (user_id, username, password_hash, role, created_at) "
            "VALUES ('u-1', 'u-1', 'x', 'OFFICER', '2026-12-28T00:00:00+00:00')"
        )
    old.close()

    conn = db.connect_and_migrate(path)
    assert db._schema_version(conn) == 13
    assert conn.execute("SELECT username FROM users").fetchone()["username"] == "u-1"
    with db.transaction(conn):
        auth_state.revoke(
            conn,
            "jti-1",
            expires_at="2026-12-28T01:00:00.000000+00:00",
            now="2026-12-28T00:00:00.000000+00:00",
        )
        assert auth_state.add_failure(conn, "k" * 64, now="2026-12-28T00:00:00.000000+00:00") == 1
    assert auth_state.is_revoked(conn, "jti-1")


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO revoked_tokens (jti, expires_at) VALUES (NULL, '2026-12-28T01:00:00.000000+00:00')",
        "INSERT INTO revoked_tokens (jti, expires_at) VALUES ('jti-1', NULL)",
        "INSERT INTO login_failures (key_hash, failures, updated_at) VALUES (NULL, 1, '2026-12-28T00:00:00.000000+00:00')",
        "INSERT INTO login_failures (key_hash, failures, updated_at) VALUES ('k', -1, '2026-12-28T00:00:00.000000+00:00')",
        "INSERT INTO login_failures (key_hash, failures, updated_at) VALUES ('k', NULL, '2026-12-28T00:00:00.000000+00:00')",
        "INSERT INTO login_failures (key_hash, failures, updated_at) VALUES ('k', 1, NULL)",
    ],
)
def test_t_auth_44_the_tables_refuse_a_row_without_a_key_time_or_count(sql: str) -> None:
    conn = db.connect(":memory:")
    db.migrate(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql)
