# Spike verdicts (Rishith: API, web, scoring)

## R1: auth behaviours (bcrypt 5.0.0, PyJWT 2.15.1). Run Tue 1 Dec 2026. VERDICT: DONE
Script: `spikes/rishith/r1_auth_spike.py` (run: `docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/r1_auth_spike.py`).
Machine: see `spikes/rishith/ENV.md` (Windows 11 + WSL2, 16 GB, inside the dev container). All results below are observed output, not recalled.

### Observed: bcrypt 5.0.0
| Input | Result |
|---|---|
| 72 ASCII bytes / 24 x "€" (72 UTF-8 bytes) | hashes OK |
| 73 ASCII bytes / 25 x "€" (75 UTF-8 bytes) | `ValueError: password cannot be longer than 72 bytes` (from `hashpw` AND `checkpw`) |
| empty password | hashes OK (bcrypt does not refuse it) |
| NUL byte inside | hashes OK; **no truncation at NUL** (`abc\0def` does not verify `abc` or `abc\0xyz`) |
| `str` instead of `bytes` | `TypeError` |
| malformed stored hash | `ValueError: Invalid salt` |

Cost timing (median of 5 `checkpw`, inside Docker on this laptop): rounds 10 = 46 ms, 11 = 94 ms, 12 = 187 ms, **13 = 374 ms**, 14 = 742 ms.
Login timing at rounds 12, median of 9: wrong password 184 ms; unknown user **with** dummy check 184 ms; unknown user **without** dummy check 0 ms.

### Observed: PyJWT 2.15.1 with `jwt.decode(token, key, algorithms=["HS256"], options={"require": ["exp","iat","sub","jti"]}, leeway=0)`
| Token | Result |
|---|---|
| valid HS256 | accepted |
| `alg: none` (hand-made, and built by PyJWT) | `InvalidAlgorithmError` |
| signed with another secret | `InvalidSignatureError` |
| HS384 with the same secret | `InvalidAlgorithmError` |
| header `alg: RS256`, HMAC-signed (algorithm confusion) | `InvalidAlgorithmError` |
| HS256 keyed with a PEM public key | `InvalidKeyError` (PyJWT refuses asymmetric keys as HMAC secrets) |
| expired 1 s ago, leeway 0 | `ExpiredSignatureError` |
| missing `exp` / missing `jti` | `MissingRequiredClaimError` |
| `iat` 5 min in the future | `ImmatureSignatureError` |
| tampered signature; payload role changed to admin | `InvalidSignatureError` |
| garbage / empty string | `DecodeError` |
| 12-byte secret | works but emits `InsecureKeyLengthWarning` (< 32 bytes) |
| `decode` without `algorithms` | `DecodeError` (PyJWT forces the argument) |

Exception hierarchy: all of the above derive from `InvalidTokenError` **except `InvalidKeyError`, which derives only from `PyJWTError`**.

### Decisions (auth parameters for the API skeleton)
1. **Password input rule**: request model accepts a `str` of 1 to 128 characters; the route encodes UTF-8 and rejects anything over **72 bytes** with the normal `E-AUTH-001` bad-credentials response at login (no hint about length, no 500), and with a validation error (`E-API-002`) when a password is *set* (dev user creation, later user admin). Empty passwords are rejected by the model (bcrypt would accept them). NUL bytes need no special rule (no truncation observed).
2. **bcrypt cost: 13** for dev and demo (374 ms, inside the 250-400 ms target). Tests use **rounds 4** through a setting, never the default. Proposed config key `api.bcrypt_cost: 13` (CCR-004 item 7 listed 12 as a placeholder; update the request to 13).
3. **Dummy check is mandatory**: for an unknown or disabled user, run `checkpw` against a module-level dummy hash created at startup with the same cost. Observed: it removes the 0 ms vs ~184 ms difference.
4. **Malformed stored hash** (`ValueError: Invalid salt`) is caught and treated as a failed login (`E-AUTH-001`) plus an error log with the user id only; never a 500.
5. **Token decode**: exactly the call above (`algorithms=["HS256"]`, required `exp`,`iat`,`sub`,`jti`, `leeway=0`). Map `ExpiredSignatureError` -> `E-AUTH-002`; **every other `jwt.PyJWTError`** (not just `InvalidTokenError`, because `InvalidKeyError` sits outside it) -> `E-AUTH-004`. A test covers each row of the table above.
6. **Secret**: `SAAKSHYA_AUTH_SECRET` must decode to **at least 32 bytes**; startup refuses a shorter one (PyJWT only warns). Dev fallback: random 48 bytes at process start + one warning without the secret.
7. **Clock skew**: leeway 0 is fine because the API both issues and checks tokens in one process/host. `iat` in the future is rejected by PyJWT already.

### Still open (do not block the skeleton)
- Lockout counter behaviour is designed (in-memory, per username+IP) but only testable once the route exists: T-AUTH tests.
- Timing equality is measured at the bcrypt level only; an end-to-end timing check through the HTTP route is a test to add with the login route.
