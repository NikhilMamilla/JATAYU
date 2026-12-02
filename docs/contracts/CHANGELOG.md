# Contracts changelog

## v0.1 (Wed 2 Dec 2026)

Initial contracts release: all 22 files in `src/saakshya/contracts/` built from
`NIKHIL_WEEK01_MASTER.md` 7.2 — `ids`, `money`, `enums`, `codes`, `errors`, `evidence`,
`documents`, `parsed`, `transactions`, `metrics`, `findings`, `objections`, `messages`,
`policy`, `agent_io`, `ports`, `proposal`, `cam`, `decision`, `audit`, `state`, `__init__`.
`CaseId`/`DocId`/`RunId`/`JobId` and the other entity ids use a shared readable, path-safe
pattern (`^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$`); `EvidenceId` is architecture-mandated and
exact. `CONTRACT_VERSION = "0.1.0"`. No freeze performed. See `DECISIONS_LOG.md` for every
v0.1 design choice made where the master prompt and architecture doc left a gap.

## v0.2 (planned Fri 4 Dec 18:00)

Tracks the decisions in `docs/contracts/decisions/CCR-003-004-decisions.md`.
