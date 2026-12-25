-- 0008_removed_cases.sql: an officer may take a case off the list while nothing has been decided on it.
--
-- Purely additive: two nullable columns. Nothing is deleted: the rows of a removed case, its files and its audit
-- events all stay. The reads of `store.repos.cases` leave a removed case out, so it can not be opened, run or decided.
-- `store.lifecycle.remove_case` is the only writer and refuses a case that has a decision or is being analysed.
ALTER TABLE cases ADD COLUMN removed_at TEXT;
ALTER TABLE cases ADD COLUMN removed_by TEXT;
