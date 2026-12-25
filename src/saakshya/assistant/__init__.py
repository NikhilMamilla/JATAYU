"""Ask the case: questions an officer types, answered only from what this case already holds.

Four steps, each one checkable:
1. `cards`: the stored results of the run (figures, findings, rules, objections, loan, memo, documents, payments) become
   short facts in plain words. Each fact keeps the evidence ids it came from.
2. `search` and `tools`: the question picks facts (keyword ranking) or a calculation done by code (payments, what-if).
3. A local model MAY word the answer. It sees only the picked facts, numbered.
4. `verify`: a sentence stays only if it names its facts and every number and name in it is in those facts. If nothing is
   left, the facts themselves are the answer, so the assistant works with no model at all.

It has no way to change a case: no write function, no decision, no tool that acts.
"""
