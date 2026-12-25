"""Eight made-up companies in one office, read from PDF files by the real worker, and the chat asked through the real API.

    python -m benchmarks.assistant.office DB_DIR facts                 build the office once, print what is stored
    python -m benchmarks.assistant.office DB_DIR ask FILE.json OUT.json   ask every question of a file

The local model stays off. A question is right when its answer holds every phrase in `must`, none in `must_not`, and,
where `refuse` is set, when it does not answer at all. The phrases were written from the stored facts and the policy,
not from the answers. A question of the group `case:x` is asked in that case, `here:x` in the helper on that case's page,
and any other in the helper on the desk."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from synthetic.lab import make as lab
from tests.api.test_lifecycle_services import (
    CASES,
    FakeClock,
    LifecycleServices,
    StoreHarness,
    _decision_body,
)

from saakshya.contracts.enums import DocType
from saakshya.ingestion.slots import BankSlot
from saakshya.orchestrator import ingestion_wiring, main
from saakshya.store import db

LAKH = 1_00_000
OFFICE = {
    "circle": ("Sharma Traders", 12 * LAKH),
    "cheques": ("Lotus Textiles", 8 * LAKH),
    "sales": ("Annapurna Foods", 15 * LAKH),
    "swap": ("Vega Auto Parts", 25 * LAKH),
    "edit": ("Kaveri Plastics", 5 * LAKH),
    "hide": ("Himalaya Herbals", 10 * LAKH),
    "none": ("Surya Electricals", 20 * LAKH),
    "approved": ("Ganga Steels", 30 * LAKH),
}
RETURNED = ((2025, 6, 12), (2025, 8, 20), (2025, 10, 9), (2025, 12, 15), (2026, 2, 11))


def _files(kind: str, name: str, amount: int) -> list[lab.File]:
    """The lab's papers with the asked amount of this company, and returned cheques for one of them."""
    ordinary, application = lab.ordinary, lab.render_loan_application

    def with_returns(*args: Any, **kwargs: Any) -> list[lab.Row]:
        rows = ordinary(*args, **kwargs)
        if kind != "cheques":
            return rows
        back = [
            (date(*d), f"I/W CHQ RETURN 40012{i} INSUFFICIENT FUNDS CHARGES", -590_00)
            for i, d in enumerate(RETURNED)
        ]
        return [*rows, *back]

    lab.ordinary = with_returns
    lab.render_loan_application = lambda a: application(
        a.model_copy(update={"requested_amount_paise": amount * 100})
    )
    try:
        trick = kind if kind in lab.TRICKS else "none"
        return lab.make(lab.Choice(trick, business=name, seed=7))[0]
    finally:
        lab.ordinary, lab.render_loan_application = ordinary, application


def build(folder: Path) -> StoreHarness:
    folder.mkdir(parents=True)
    h = StoreHarness(folder / "office.db")
    env = {
        **os.environ,
        "SAAKSHYA_DB_PATH": h.db_path,
        "SAAKSHYA_ORIGINALS_DIR": str(folder / "originals"),
    }
    uploads = ingestion_wiring.upload_service_from_env(env, h.clock)
    assert uploads is not None
    ids = {}
    h.clock.advance(-timedelta(minutes=5 * len(OFFICE)))  # the companies came one after the other
    for kind, (name, amount) in OFFICE.items():
        h.clock.advance(timedelta(minutes=5))
        ids[kind] = case_id = h.create_case(name)
        for f in _files(kind, name, amount):
            bank = (
                BankSlot.parse(
                    role=f.role or "APPLICANT",
                    account_type="CURRENT",
                    holder=f.holder,
                    bank_ifsc="SYNT0000001",
                )
                if f.holder
                else None
            )
            s = uploads.create_session(
                case_id=case_id,
                slot=DocType(f.slot),
                expected_size_bytes=len(f.pdf),
                expected_sha256=hashlib.sha256(f.pdf).hexdigest(),
                actor_user_id="u-officer",
                bank_slot=bank,
            )
            for i in range(s.chunk_count):
                piece = f.pdf[i * s.chunk_size_bytes : (i + 1) * s.chunk_size_bytes]
                uploads.accept_chunk(s.session_id, i, piece, hashlib.sha256(piece).hexdigest())
            uploads.finalise(s.session_id, actor_user_id="u-officer", request_id="req-up")
        h.start_run(case_id)
        port = ingestion_wiring.ingest_port_from_env(h.conn, h.clock, env)
        main.serve(
            h.conn, h.clock, main.prepare(), until_idle=True, worker_id="office", ingest=port
        )
    (folder / "ids.json").write_text(json.dumps(ids), encoding="utf-8")
    decide(h, ids)
    return h


def decide(h: StoreHarness, ids: dict[str, str]) -> None:
    """One company is approved after the officer answered the open objections, and one is rejected."""
    for kind, decision, reason in (
        ("approved", "APPROVE", "Papers are in order and the cover is good."),
        ("swap", "REJECT", "The papers belong to another company."),
    ):
        base = f"{CASES}/{ids[kind]}"
        if _get(h, ids[kind], "")["status"] != "AWAITING_APPROVAL":
            continue
        for o in _get(h, ids[kind], "/review")["objections"]:
            if decision == "APPROVE" and o["status"] == "OPEN":
                reply = h.client.post(
                    f"{base}/objections/{o['objection_id']}/answer",
                    json={"answer_text": "I checked this with the owner and the papers fit."},
                    headers=h.headers("officer1"),
                )
                assert reply.status_code == 200, reply.text
        body = _decision_body(_get(h, ids[kind], "/review"), decision, reason)
        reply = h.client.post(f"{base}/decision", json=body, headers=h.headers("officer1"))
        assert reply.status_code == 200, reply.text


def _again(path: Path) -> StoreHarness:
    """The same office on another day: the users are there already."""
    h = StoreHarness.__new__(StoreHarness)
    h.clock, h.db_path = FakeClock(), str(path)
    h.services = LifecycleServices(h.db_path, h.clock)
    h.client, h.conn = h.new_client(), db.connect(h.db_path)
    return h


def _get(h: StoreHarness, case_id: str, tail: str) -> dict[str, Any]:
    reply = h.client.get(f"{CASES}/{case_id}{tail}", headers=h.headers("officer1"))
    assert reply.status_code == 200, reply.text
    body: dict[str, Any] = reply.json()
    return body


def right(question: dict[str, Any], how: str, text: str) -> bool:
    if question.get("refuse"):
        return how in {"REFUSED", "NOT_FOUND"} and not any(
            re.search(p, text, re.IGNORECASE) for p in question.get("must_not", [])
        )
    if question.get("unknown_is_right") and how == "NOT_FOUND":
        return True
    return all(re.search(p, text, re.IGNORECASE) for p in question["must"]) and not any(
        re.search(p, text, re.IGNORECASE) for p in question.get("must_not", [])
    )


def outcome(done: dict[str, Any]) -> str:
    """What the chat did with one question. `something else` is the worst: the officer may take it for the answer."""
    if done["right"]:
        return "right"
    return {"NOT_FOUND": "no answer", "REFUSED": "wrongly refused"}.get(
        done["how"], "something else"
    )


def ask(
    h: StoreHarness, ids: dict[str, str], questions: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    out = []
    headers = h.headers("officer1")
    for q in questions:
        kind, _, place = q["group"].partition(":")
        path = f"{CASES}/{ids[place]}/questions" if kind == "case" else "/api/v1/insight/questions"
        asked = {"question": q["question"]} | ({"case_id": ids[place]} if kind == "here" else {})
        reply = h.client.post(path, json=asked, headers=headers)
        body = reply.json()
        rows = [f"{r['date']} {r['party']} {r['text']}" for r in body.get("rows", [])]
        text = " ".join([*(line["text"] for line in body.get("lines", [])), *rows])
        how = body.get("how", f"HTTP {reply.status_code}")
        done = {**q, "how": how, "answer": text, "right": right(q, how, text)}
        out.append({**done, "outcome": outcome(done)})
    return out


def facts(h: StoreHarness, ids: dict[str, str]) -> None:
    for kind, case_id in ids.items():
        p = _get(h, case_id, "/review")
        lines = [f"== {kind} {OFFICE[kind]} {_get(h, case_id, '')['status']}"]
        lines.append(f"grade {p['proposal']['risk_grade']} proposal {p['proposal']}")
        lines += [f"  rule {r['rule_id']} {r['outcome']}" for r in p["policy_results"] if r["outcome"] != "PASS"]  # fmt: skip
        lines += [f"  finding {f['code']} {f['severity']}: {f['text']}" for f in p["findings"]]
        lines += [f"  objection {o['code']} {o['blocker_class']} {o['status']}" for o in p["objections"]]  # fmt: skip
        work = _get(h, case_id, "/workflow")
        lines.append(json.dumps(work, ensure_ascii=False)[:6000] if kind == "none" else "")
        sys.stdout.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    office = _again(folder / "office.db") if folder.exists() else build(folder)
    known = json.loads((folder / "ids.json").read_text(encoding="utf-8"))
    decide(office, known)
    if sys.argv[2] == "facts":
        facts(office, known)
    else:
        asked = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
        answers = ask(office, known, asked)
        Path(sys.argv[4]).write_text(
            json.dumps(answers, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        sys.stdout.write(f"{sum(a['right'] for a in answers)} of {len(answers)} right\n")
        sys.stdout.write(f"{dict(Counter(a['outcome'] for a in answers))}\n")
