"""Kill the running demo app on purpose and see what is left. Synthetic data only.

    bash spikes/rishith/demo_live.sh start
    python3 benchmarks/load/restart_check.py          (on the host, in the repository; needs Docker)

1. A new case is running when the API and the worker get SIGKILL. Docker must start both again. Until the agents have
   finished for real, the case must never look finished.
2. An officer approves the case and the API gets SIGKILL at that moment. The same request is sent again after the
   restart. There must be exactly one approval and one ledger line, and the audit trail must be unbroken.

Exit code 0 only if everything holds. No password is printed. Standard library only.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

BASE = "http://127.0.0.1:8000/api/v1"
SLOTS = (  # the files that `demo_live.sh start` writes, in its order
    "BANK_STATEMENT",
    "FINANCIAL_STATEMENTS",
    "KYC",
    "UDYAM",
    "LOAN_APPLICATION",
    "GST_RETURN_3B",
    "BUREAU_REPORT",
)
FINISHED = {"AWAITING_APPROVAL", "APPROVED", "REJECTED", "SENT_BACK"}
state = dict(
    line.split("=", 1)
    for line in Path("data/demo-live.state").read_text(encoding="utf-8").splitlines()
)
KILL_AFTER = 0.03  # seconds after the approval is sent
problems: list[str] = []


def say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def check(ok: bool, what: str) -> None:
    say(("ok      " if ok else "PROBLEM ") + what)
    if not ok:
        problems.append(what)


def call(
    method: str, path: str, token: str = "", body: Any = None, **headers: str
) -> tuple[int, Any]:
    """(HTTP status, answer). Status 0: no answer."""
    raw = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
    kind = "application/octet-stream" if isinstance(body, bytes) else "application/json"
    head = {"Authorization": f"Bearer {token}", "Content-Type": kind} | {
        name.replace("_", "-"): value for name, value in headers.items()
    }
    request = urllib.request.Request(BASE + path, data=raw, method=method, headers=head)  # noqa: S310  (always http://127.0.0.1)
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310  (always http://127.0.0.1)
            text = answer.read()
            return answer.status, json.loads(text) if text else None
    except urllib.error.HTTPError as refused:
        return refused.code, json.loads(refused.read() or b"null")
    except OSError:
        return 0, None


def docker(*words: str) -> str:
    return subprocess.run(  # noqa: S603  (our own words, no shell)
        ["docker", *words],  # noqa: S607  (docker of this computer)
        check=True,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    ).stdout.strip()


def ready_to_kill(*containers: str) -> subprocess.Popen[bytes]:
    """A helper that waits for one line, then sends SIGKILL to the main process of each container.
    `docker kill` would not do: Docker takes that for a wish to stop and does not start the container again."""
    pids = [docker("inspect", "-f", "{{.State.Pid}}", c) for c in containers]
    code = (
        "import os, sys; print(1, flush=True); input(); [os.kill(int(p), 9) for p in sys.argv[1:]]"
    )
    words = ["docker", "run", "--rm", "-i", "--pid=host", "--privileged", "-u", "0"]
    helper = subprocess.Popen(  # noqa: S603  (our own words, no shell)
        [*words, "saakshya-dev:local", "python", "-c", code, *pids],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    assert helper.stdout is not None
    helper.stdout.readline()
    return helper


def kill(*containers: str) -> None:
    ready_to_kill(*containers).communicate(b"\n")


def restarts(container: str) -> int:
    return int(docker("inspect", "-f", "{{.RestartCount}}", container))


def sign_in(name: str) -> str:
    lines = subprocess.run(
        ["bash", "spikes/rishith/demo_live.sh", "passwords"],  # noqa: S607  (bash of this computer)
        check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL,
    ).stdout.splitlines()  # fmt: skip
    password = next(w[1] for line in lines if len(w := line.split()) == 2 and w[0] == name)
    status, answer = call("POST", "/auth/login", body={"username": name, "password": password})
    if status != 200:
        raise SystemExit(f"STOP: {name} could not sign in ({status})")
    return str(answer["access_token"])


def wait_for_api() -> float:
    start = time.monotonic()
    while call("GET", "/ready")[0] != 200:
        if time.monotonic() - start > 120:
            raise SystemExit("STOP: the API did not come back in 120 s")
        time.sleep(0.5)
    return time.monotonic() - start


def rows(sql: str, *values: str) -> list[tuple[Any, ...]]:
    with contextlib.closing(sqlite3.connect(f"file:{state['db']}?mode=ro", uri=True)) as conn:
        return conn.execute(sql, values).fetchall()


def new_case(token: str) -> str:
    _, case = call(
        "POST",
        "/cases",
        token,
        {"applicant_label": "Vemora Prints"},
        Idempotency_Key=uuid.uuid4().hex,
    )
    case_id = str(case["case_id"])
    for path, slot in zip(sorted(Path(state["files"]).glob("[1-7]-*.pdf")), SLOTS, strict=True):
        pdf = path.read_bytes()
        body = {
            "case_id": case_id,
            "slot": slot,
            "expected_size_bytes": len(pdf),
            "expected_sha256": hashlib.sha256(pdf).hexdigest(),
        }
        if slot == "BANK_STATEMENT":
            body["bank_slot"] = {
                "role": "APPLICANT",
                "account_type": "CURRENT",
                "holder": "Vemora Prints",
                "bank_ifsc": "SYNT0000001",
            }
        _, session = call("POST", "/uploads", token, body)
        size = session["chunk_size_bytes"]
        for n in range(0, len(pdf), size):
            part = pdf[n : n + size]
            call(
                "PUT",
                f"/uploads/{session['session_id']}/chunks/{n // size}",
                token,
                part,
                X_Chunk_SHA256=hashlib.sha256(part).hexdigest(),
            )
        status, _ = call("POST", f"/uploads/{session['session_id']}/finalise", token, b"")
        if status != 200:
            raise SystemExit(f"STOP: {path.name} was not taken ({status})")
    return case_id


def job(case_id: str) -> tuple[Any, ...]:
    return rows("SELECT status, attempt FROM jobs WHERE case_id = ?", case_id)[0]


def killed_in_a_run(token: str) -> str:
    case_id = new_case(token)
    call("POST", f"/cases/{case_id}/runs", token, b"", Idempotency_Key=uuid.uuid4().hex)
    while job(case_id)[0] != "RUNNING":
        time.sleep(0.2)
    time.sleep(4)
    before = job(case_id)
    kill(state["api"], state["worker"])
    status = rows("SELECT status FROM cases WHERE case_id = ?", case_id)[0][0]
    check(
        before[0] == "RUNNING" and status not in FINISHED,
        f"killed in the run: the case says {status}, the job {job(case_id)[0]}",
    )
    check(True, f"the API answers again after {wait_for_api():.0f} s")
    start, early = time.monotonic(), 0
    while (now := job(case_id))[0] != "SUCCEEDED" and time.monotonic() - start < 400:
        case_now = rows("SELECT status FROM cases WHERE case_id = ?", case_id)[0][0]
        early += (
            case_now in FINISHED
            and job(case_id)[0] != "SUCCEEDED"
            and case_now != "AWAITING_APPROVAL"
        )
        time.sleep(0.5)
    check(
        now[0] == "SUCCEEDED" and now[1] == 2,
        f"the job finished on attempt {now[1]} after {time.monotonic() - start:.0f} s",
    )
    check(early == 0, "the case never looked decided before that")
    check(
        restarts(state["api"]) == 1 and restarts(state["worker"]) == 1,
        "Docker started the API and the worker again, once each",
    )
    runs = rows("SELECT run_no, status FROM runs WHERE case_id = ?", case_id)
    check(len(runs) == 1, f"there is one run: {runs}")
    decisions = rows("SELECT COUNT(*) FROM decisions WHERE case_id = ?", case_id)[0][0]
    check(decisions == 0, "nobody decided anything")
    return case_id


def killed_in_a_decision(case_id: str) -> None:
    token = sign_in("officer2")
    _, review = call("GET", f"/cases/{case_id}/review", token)
    body = {k: review[k] for k in ("case_version", "run_no", "cam_hash", "proposal_hash")} | {
        "kind": "APPROVE"
    }
    key, first = uuid.uuid4().hex, []
    path = f"/cases/{case_id}/decision"
    sender = threading.Thread(
        target=lambda: first.append(call("POST", path, token, body, Idempotency_Key=key)[0])
    )
    helper = ready_to_kill(state["api"])
    sender.start()
    time.sleep(KILL_AFTER)
    helper.communicate(b"\n")
    sender.join()
    wait_for_api()
    stored = rows("SELECT COUNT(*) FROM decisions WHERE case_id = ?", case_id)[0][0]
    say(f"        right after the kill the store holds {stored} decision(s)")
    check(True, f"the first approval got the answer {first[0] or 'none (the API was dead)'}")
    token = sign_in("officer2")
    again = [call("POST", path, token, body, Idempotency_Key=key)[0] for _ in range(2)]
    other = call("POST", path, token, body, Idempotency_Key=uuid.uuid4().hex)[0]
    check(again == [200, 200], f"the same request again, twice: {again}")
    check(other == 409, f"a new request for the decided case: {other}")
    made = rows("SELECT COUNT(*) FROM decisions WHERE case_id = ?", case_id)[0][0]
    check(made == 1, f"decisions stored: {made}")
    ledger = rows("SELECT status FROM ledger_drafts WHERE case_id = ?", case_id)
    check(ledger == [("SANCTIONED",)], f"ledger lines: {[r[0] for r in ledger]}")


def main() -> int:
    case_id = killed_in_a_run(sign_in("officer1"))
    killed_in_a_decision(case_id)
    _, chain = call("GET", "/audit/verify", sign_in("admin1"))
    check(bool(chain["ok"]), f"the audit trail is unbroken ({chain['events_checked']} lines)")
    say("STOP: something is wrong" if problems else "Everything holds.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
