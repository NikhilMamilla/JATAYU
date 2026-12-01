# WEEK01_ORCHESTRATION.md — Week-01 Team Coordination

**Scope:** Week 1 (1–7 Dec 2026). Coordination only: team duties, review duties, checkpoints, integration discipline, escalation, and open questions.
**Not here:** the schedule and milestones (`WEEK01_PLAN.md`), the engineering specification (`NIKHIL_WEEK01_MASTER.md`), execution process (`EXECUTION_RULES.md`), and ownership (`NIKHIL_ROLE.md` + architecture section 11).
**Authority:** L5 of the hierarchy in `CLAUDE.md`.

---

## 1. Team duties this week

1. **Review member prompts.** Hansika's Week-1 prompt is already issued. Sathwik's, Saket's and Rishith's are produced in the claude.ai Project chat, not by Claude. When Nikhil pastes one for review, check that it does not contradict the approved architecture and does not ask the member to edit Nikhil-owned files. Report problems; do not rewrite their prompts.
2. **Review dependency requests daily.** Review `docs/dependency-requests.md` rows every day. Approve only when all four hold: the licence is acceptable (no GPL/AGPL), the package is maintained, it is pure Python or ships wheels for Linux x86_64 **and** arm64, and the need cannot be met by the standard library or an existing pin. Rishith will need the Node image and `package-lock.json` pinning (`web/` is his): prepare `docker/Dockerfile.web` (pinned Node LTS image by digest) when he requests it, committed by Fri 4 Dec.
3. **Run the checkpoints** (section 2).
4. **Run the weekly integration** (section 3).
5. **Collect and compare the toolchain fingerprints** (section 4).
6. **Supply presentation content** (section 5).
7. **Protect Nikhil's own scope** against Week-2 work (see `NIKHIL_ROLE.md` section 10).

---

## 2. Checkpoint procedure

Dates and the required-evidence lists are in `WEEK01_PLAN.md` section 5. This section defines **how** a checkpoint is run.

- **Record format.** For every member, record exactly one of `PASS` / `MISSED` / `LATE` against the checkpoint table in the approved architecture (section 11), with the evidence inspected. Never record a status without evidence; planned work is not a pass.
- **Same rule for everyone.** Apply the identical standard to all five members, including Nikhil himself. No exceptions for the architecture lead.
- **Recording location.** `docs/weekly/week1/checkpoint1.md` (Thu 3 Dec) and `docs/weekly/week1/checkpoint2.md` (Sat 5 Dec).
- **Missed checkpoints.** A missed checkpoint is reported by the owner the next morning. Nikhil may then reassign that item to its fallback owner from the architecture's fallback table. The reassignment is a decision, recorded in `docs/architecture/DECISIONS_LOG.md`; it is never done silently.
- **Escalation at a checkpoint.** If a checkpoint requires an architecture or contract change, stop: checkpoints report status, they do not authorize scope changes.

---

## 3. Integration and merge discipline

- Member branches reach `integration` **only through a PR, and only after `make check` passes on the PR**. Members open the PRs; Nikhil merges. Nobody merges into `integration` or `main` directly.
- **Daily merge window (Fri–Sun): 21:00 IST.** This is the agreed time for integration merges, so that a red integration is caught the same evening rather than at the Sunday skeleton deadline.
- After each merge, run `make check` **and** `make test` on `integration`. If either is red, identify the cause from the output and notify the owning member. **Never fix another owner's code**; that is a boundary violation regardless of urgency.
- Reviewing a member's branch is read-only: ask Nikhil (or use `git diff integration..origin/<branch> -- <path>`). Never check out and edit another member's branch.
- Contracts v0.1 distribution is the one exception to the "never merge" rule given to members: each member brings `origin/integration` into their **own** feature branch with `git fetch origin && git merge origin/integration`. State this explicitly in the team message, with the exact commands, because their own prompts say "never merge".

---

## 4. Toolchain fingerprint (doctor matrix)

- Collect every member's `make doctor` output once, on Thu 3 Dec.
- Compare the reported `uv.lock sha256` across all five machines. Record the matrix in `docs/weekly/week1/doctor_matrix.md`.
- **Any mismatch is a blocker until fixed** — it invalidates cross-machine test results. Report it; do not work around it.

---

## 5. Week-1 presentation content

Format is still to be confirmed with the mentor; the default assumption is a 10-slide outline (see section 6). Nikhil supplies the content; Rishith builds the slides. Save as `docs/weekly/week1/presentation_outline.md`.

Required slides:
1. Problem and architecture on one page.
2. The layering, and why it is enforced.
3. Contracts and the snapshot freeze.
4. The spike verdict.
5. The store safety core: audit chain and approval invariant.
6. Synthetic ground truth and the hold-out rule.
7. Walking skeleton demo, as a live command.
8. Each member's contribution, one line each.
9. Risks.
10. Week-2 plan.

---

## 6. Open questions and standing defaults

Ask these **once, in a single message**, on the first morning; do not drip them out.

1. GitHub handles of the four members (for `CODEOWNERS`) if not already done.
2. Did the initial scaffold commit finish with CI green on the first push? If not, what failed?
3. Machine specifications (RAM, CPU, free disk, OS) for Nikhil, Hansika and Rishith — this informs test timeouts and Docker memory limits.
4. What exactly will be judged on 31 Dec, and the format and time of the weekly presentation (needed for section 5).
5. Does the mentor expect a deployed demo or a laptop demo on 31 Dec?

**Standing defaults if unanswered when a decision is needed:** laptop demo on 31 Dec; Week-1 presentation is 10 slides per section 5; `CODEOWNERS` placeholders stay as they are. Record each assumption in `docs/architecture/DECISIONS_LOG.md` when it is first relied on.

---

## 7. Documentation deliverables to track

These are Week-1 outputs to track and report on. Their content is specified in `NIKHIL_WEEK01_MASTER.md` section 14; this is only the tracking list.

- [ ] `docs/architecture/STATUS.md`
- [ ] `docs/architecture/DECISIONS_LOG.md`
- [ ] `docs/architecture/spike_langgraph_verdict.md`
- [ ] `docs/adr/0003-orchestration-engine.md`, `0004` (SQLite/WAL, no ORM), `0005` (evidence IDs and hashing)
- [ ] `docs/contracts/CHANGELOG.md`
- [ ] `docs/architecture/layering.md`
- [ ] `docs/architecture/agent_harness.md`
- [ ] `docs/architecture/failure_modes.md` (expanded to 40+ entries)
- [ ] `docs/architecture/store.md`
- [ ] `synthetic/README.md`
- [ ] `docs/weekly/week1/` — `checkpoint1.md`, `checkpoint2.md`, `doctor_matrix.md`, `presentation_outline.md`, `WEEK1_REPORT_NIKHIL.md`

---

## 8. Escalation

- Surface blockers early: one grouped message, not one message per problem.
- Each blocker carries: what is blocked, which member or dependency causes it, the deadline it threatens, and the smallest unblocking action.
- Only Nikhil decides reassignment of work, scope changes, or cuts. Claude recommends and records; it does not reassign or cut on its own.
- Anything that changes an approved decision D1–D17, a shared contract, a safety control, or an ownership boundary is a stop-and-ask, not an escalation to be resolved inside a checkpoint.
