"""Spike R1: auth behaviours of the pinned bcrypt and PyJWT versions.

Throwaway experiment (never imported by src). Run inside the dev container:
    docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/r1_auth_spike.py
It prints OBSERVED behaviour; the verdict is written in docs/architecture/api/spike_verdicts.md.
No real passwords or secrets are used: everything is generated here and discarded.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import statistics
import time
import warnings
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

SECRET = secrets.token_bytes(48)
OTHER_SECRET = secrets.token_bytes(48)


def outcome(fn: Callable[[], object]) -> str:
    """Run fn and describe the result or the exception type + message."""
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = fn()
        warn = f" (warnings: {[w.category.__name__ for w in caught]})" if caught else ""
        return f"OK -> {result!r}{warn}"
    except Exception as exc:
        return f"RAISES {type(exc).__name__}: {exc}"


def section(title: str) -> None:
    print(f"\n=== {title} ===")


# ---------------------------------------------------------------- bcrypt
def bcrypt_behaviour() -> None:
    section(f"bcrypt {bcrypt.__version__}: input limits")
    salt = bcrypt.gensalt(rounds=4)  # low cost: these checks are about behaviour, not timing
    cases = {
        "72 ASCII bytes": b"a" * 72,
        "73 ASCII bytes": b"a" * 73,
        "24 x euro sign (72 UTF-8 bytes)": ("€" * 24).encode(),
        "25 x euro sign (75 UTF-8 bytes)": ("€" * 25).encode(),
        "empty password": b"",
        "contains NUL byte": b"abc\x00def",
    }
    for name, pw in cases.items():
        print(f"hashpw  {name:34s}: {outcome(lambda pw=pw: len(bcrypt.hashpw(pw, salt)))}")
    good = bcrypt.hashpw(b"a" * 72, salt)
    print(
        f"checkpw 73 bytes vs 72-byte hash   : {outcome(lambda: bcrypt.checkpw(b'a' * 73, good))}"
    )
    print(f"checkpw empty vs 72-byte hash      : {outcome(lambda: bcrypt.checkpw(b'', good))}")
    print(f"checkpw str instead of bytes       : {outcome(lambda: bcrypt.checkpw('a', good))}")  # type: ignore[arg-type]
    print(
        f"checkpw malformed hash             : {outcome(lambda: bcrypt.checkpw(b'a', b'not-a-hash'))}"
    )
    nul_hash = bcrypt.hashpw(b"abc\x00def", salt)
    print(
        f"NUL truncation? hash('abc\\0def') verifies 'abc'      : {bcrypt.checkpw(b'abc', nul_hash)}"
    )
    print(
        f"NUL truncation? hash('abc\\0def') verifies 'abc\\0xyz' : {bcrypt.checkpw(b'abc' + b'\x00xyz', nul_hash)}"
    )


def median_ms(fn: Callable[[], object], runs: int) -> int:
    samples = []
    for _ in range(runs):
        start = time.perf_counter_ns()
        fn()
        samples.append(time.perf_counter_ns() - start)
    return int(statistics.median(samples) // 1_000_000)


def bcrypt_cost_timing() -> None:
    section("bcrypt cost factor timing (median of 5 checkpw calls, this machine, inside Docker)")
    pw = secrets.token_bytes(16).hex().encode()
    for rounds in (10, 11, 12, 13, 14):
        hashed = bcrypt.hashpw(pw, bcrypt.gensalt(rounds=rounds))
        print(f"rounds={rounds}: {median_ms(lambda h=hashed: bcrypt.checkpw(pw, h), 5)} ms")


def unknown_vs_wrong_timing(rounds: int) -> None:
    section(
        f"login timing: unknown user (dummy check) vs wrong password, rounds={rounds}, median of 9"
    )
    real_hash = bcrypt.hashpw(b"correct-horse-battery", bcrypt.gensalt(rounds=rounds))
    dummy_hash = bcrypt.hashpw(
        secrets.token_bytes(16).hex().encode(), bcrypt.gensalt(rounds=rounds)
    )

    def wrong_password() -> bool:
        return bcrypt.checkpw(b"wrong-password-1", real_hash)

    def unknown_user_with_dummy() -> bool:
        bcrypt.checkpw(b"wrong-password-1", dummy_hash)
        return False

    def unknown_user_without_dummy() -> bool:
        return False

    print(f"wrong password           : {median_ms(wrong_password, 9)} ms")
    print(f"unknown user + dummy     : {median_ms(unknown_user_with_dummy, 9)} ms")
    print(
        f"unknown user, NO dummy   : {median_ms(unknown_user_without_dummy, 9)} ms  (the leak the dummy check removes)"
    )


# ---------------------------------------------------------------- PyJWT
def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def handmade_token(header: dict[str, str], payload: dict[str, object], key: bytes | None) -> str:
    """Build a token by hand so we can forge headers PyJWT itself would refuse to produce."""
    signing_input = f"{b64url(json.dumps(header).encode())}.{b64url(json.dumps(payload).encode())}"
    sig = b"" if key is None else hmac.new(key, signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{b64url(sig)}"


def decode_strict(token: str, key: bytes | str = SECRET) -> object:
    return jwt.decode(
        token,
        key,
        algorithms=["HS256"],
        options={"require": ["exp", "iat", "sub", "jti"]},
        leeway=0,
    )


def jwt_behaviour() -> None:
    section(
        f"PyJWT {jwt.__version__}: decode with algorithms=['HS256'], require exp/iat/sub/jti, leeway=0"
    )
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "sub": "u-1",
        "role": "officer",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=60)).timestamp()),
        "jti": secrets.token_hex(8),
    }
    good = jwt.encode(claims, SECRET, algorithm="HS256")
    print(
        f"valid HS256 token              : {outcome(lambda: sorted(dict(decode_strict(good)).keys()))}"
    )  # type: ignore[call-overload]

    none_tok = handmade_token({"alg": "none", "typ": "JWT"}, claims, key=None)
    print(f"alg=none, empty signature      : {outcome(lambda: decode_strict(none_tok))}")
    none_tok_lib = jwt.encode(claims, None, algorithm="none")
    print(f"alg=none built by PyJWT        : {outcome(lambda: decode_strict(none_tok_lib))}")

    wrong_secret = jwt.encode(claims, OTHER_SECRET, algorithm="HS256")
    print(f"signed with another secret     : {outcome(lambda: decode_strict(wrong_secret))}")

    hs384 = jwt.encode(claims, SECRET, algorithm="HS384")
    print(f"HS384 with the same secret     : {outcome(lambda: decode_strict(hs384))}")

    rs_header = handmade_token({"alg": "RS256", "typ": "JWT"}, claims, key=SECRET)
    print(f"header alg=RS256, HMAC-signed  : {outcome(lambda: decode_strict(rs_header))}")

    fake_pem = "-----BEGIN PUBLIC KEY-----\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE\n-----END PUBLIC KEY-----\n"
    pem_tok = handmade_token({"alg": "HS256", "typ": "JWT"}, claims, key=fake_pem.encode())
    print(
        f"HS256 keyed with a PEM pubkey  : {outcome(lambda: decode_strict(pem_tok, key=fake_pem))}"
    )

    expired = jwt.encode(
        {**claims, "exp": int((now - timedelta(seconds=1)).timestamp())}, SECRET, algorithm="HS256"
    )
    print(f"expired 1 s ago, leeway 0      : {outcome(lambda: decode_strict(expired))}")

    no_exp = jwt.encode({k: v for k, v in claims.items() if k != "exp"}, SECRET, algorithm="HS256")
    print(f"missing exp                    : {outcome(lambda: decode_strict(no_exp))}")

    no_jti = jwt.encode({k: v for k, v in claims.items() if k != "jti"}, SECRET, algorithm="HS256")
    print(f"missing jti                    : {outcome(lambda: decode_strict(no_jti))}")

    future_iat = jwt.encode(
        {**claims, "iat": int((now + timedelta(minutes=5)).timestamp())}, SECRET, algorithm="HS256"
    )
    print(f"iat 5 min in the future        : {outcome(lambda: decode_strict(future_iat))}")

    tampered = good[:-2] + ("A" if good[-2] != "A" else "B") + good[-1]
    print(f"signature tampered             : {outcome(lambda: decode_strict(tampered))}")

    payload_swap = good.split(".")
    payload_swap[1] = b64url(json.dumps({**claims, "role": "admin"}).encode())
    print(
        f"payload role changed to admin  : {outcome(lambda: decode_strict('.'.join(payload_swap)))}"
    )

    print(f"garbage string                 : {outcome(lambda: decode_strict('not.a.jwt'))}")
    print(f"empty string                   : {outcome(lambda: decode_strict(''))}")

    short = jwt.encode(claims, b"short-secret", algorithm="HS256")
    print(
        f"encode/decode with 12-byte key : {outcome(lambda: decode_strict(short, key=b'short-secret'))}"
    )

    print(f"no algorithms argument         : {outcome(lambda: jwt.decode(good, SECRET))}")

    section("PyJWT exception hierarchy (what the API must catch)")
    for cls in (
        jwt.ExpiredSignatureError,
        jwt.InvalidAlgorithmError,
        jwt.InvalidSignatureError,
        jwt.InvalidKeyError,
        jwt.MissingRequiredClaimError,
        jwt.ImmatureSignatureError,
        jwt.DecodeError,
    ):
        print(f"{cls.__name__:28s}: " + " > ".join(c.__name__ for c in cls.__mro__[1:-2]))


if __name__ == "__main__":
    bcrypt_behaviour()
    jwt_behaviour()
    bcrypt_cost_timing()
    unknown_vs_wrong_timing(rounds=12)
