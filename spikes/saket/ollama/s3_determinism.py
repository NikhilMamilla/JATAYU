"""S3: same prompt x10 at temperature 0, seed 42; count identical outputs. Run again after unload."""

import collections

from common import LARGE, SMALL, chat, client

PROMPT = "List three reasons a lender checks bank statement bounces. Answer in 60 words."

for model in (SMALL, LARGE):
    if not model:
        continue
    c = client()
    outs = collections.Counter(chat(c, model, PROMPT)[0].message.content for _ in range(10))
    print(
        f"{model}: distinct outputs={len(outs)} (1 means fully deterministic) counts={sorted(outs.values())}"
    )
