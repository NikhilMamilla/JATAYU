-- 0012_auth_state.sql: sign-in locks and signed-out tokens are kept in the database, so a restart keeps them.
--
-- Before this, both lived in the API's memory: a restart unlocked a locked account and made a signed-out token work
-- again. Purely additive: two new tables. Neither holds a user name, a password or a token. `jti` is the random id
-- inside a token (not the token), and `key_hash` is a SHA-256 of the user name and the client address.
BEGIN IMMEDIATE;
CREATE TABLE revoked_tokens (
    jti         TEXT NOT NULL PRIMARY KEY,
    expires_at  TEXT NOT NULL
);
CREATE TABLE login_failures (
    key_hash      TEXT NOT NULL PRIMARY KEY,
    failures      INTEGER NOT NULL CHECK (failures >= 0),
    locked_until  TEXT,
    updated_at    TEXT NOT NULL
);
COMMIT;
