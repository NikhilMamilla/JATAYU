"""How well does a local model answer the officer's questions? Same questions with and without it.

    python -m benchmarks.assistant.run                                   # our own search only
    python -m benchmarks.assistant.run --model qwen3.5:2b                # with a model in Ollama on this computer

It prints how many answers were right, how many were WRONG (worse than "I don't know"), how many sentences the check
threw away, and the seconds per answer. The case facts are synthetic and stored beside this file, so nothing else has to
run. An answer counts as right when it holds one of the expected phrases; read the list of misses before you trust it.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from saakshya.assistant.answer import Writer, ask
from saakshya.assistant.cards import Card
from saakshya.assistant.model import writer

HERE = Path(__file__).parent


def measure(use: Writer | None, *, show: bool) -> dict[str, object]:
    data = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    cases = {
        k: tuple(Card(**{**c, "ev_ids": tuple(c["ev_ids"])}) for c in v)
        for k, v in data["cases"].items()
    }
    right = wrong = silent = dropped = worded = 0
    seconds: list[float] = []
    for q in data["questions"]:
        began = time.perf_counter()
        got = ask(q["question"], cases[q["case"]], writer=use)
        seconds.append(time.perf_counter() - began)
        text = " ".join(x.text for x in got.lines).casefold()
        dropped += got.dropped
        worded += got.how == "MODEL"
        good = any(m.casefold() in text for m in q["must"]) and (q["how"] in (None, got.how))
        if good:
            right += 1
        elif got.how in ("NOT_FOUND", "REFUSED"):
            silent += 1
        else:
            wrong += 1
        if show and not good:
            print(f"  {q['case']} {q['question']!r} -> {got.how}: {text[:150]}")
    return {"questions": len(seconds), "right": right, "said it does not know": silent, "other answer": wrong,
            "worded by the model": worded, "sentences thrown away": dropped,
            "seconds, typical": round(statistics.median(seconds), 2), "seconds, slowest": round(max(seconds), 2)}  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--model")
    parser.add_argument("--url", default="http://localhost:11434")
    parser.add_argument("--show", action="store_true", help="print every miss")
    args = parser.parse_args()
    for name, use in (
        ("our own search", None),
        (args.model, writer(args.url, args.model) if args.model else None),
    ):
        if name:
            print(name)
            for key, value in measure(use, show=args.show).items():
                print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
