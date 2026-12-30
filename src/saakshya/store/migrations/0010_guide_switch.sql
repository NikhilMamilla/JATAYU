-- 0010_guide_switch.sql: may the guide ask an online model? One row, written by the admin; no row means yes.
--
-- Purely additive: one new table. It holds no question, no answer and no key.
CREATE TABLE guide_switch (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    is_on       INTEGER NOT NULL CHECK (is_on IN (0, 1)),
    changed_by  TEXT NOT NULL,
    changed_at  TEXT NOT NULL
);
