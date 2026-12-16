# CAM rewording: scope note (W3-SK-02)

> **SYNTHETIC.** Every policy number quoted in the CAM is an invented value from `config/policy/lending_policy_v1.yaml`. Nothing here changes a policy limit.

Status: scope note only. No code is written for rewording. The deterministic CAM (`agents/cam_writer/`, template sentences plus the verifier V1 to V8) is WORKING and stays the default. Rewording is PLANNED, off by default, and not wired anywhere.

Owner: Saket. Decisions needed from Nikhil are in section 9.

## 1. What rewording is for

A template sentence reads the same on every case ("The average bank balance is {{ABB}}."). Rewording lets a model vary the plain-English wrapper of a sentence so the memo reads less mechanically. It adds no information. If it is switched off, or the model is down, the memo is the deterministic one, and nothing is lost except style.

## 2. What the model may reword

- The prose of a sentence that already exists as a template: word choice, clause order, joining words, and merging two or more sentences of the same section into one, as long as every claim stays cited.
- One section at a time. Input is that section's claims: claim ids, the template text, the placeholder names and the evidence ids. No placeholder value goes to the model (no amount, ratio, count, date or rule observation), and no document text goes to the model (claims are built from stored facts, never from the page).
- Output is structured only (a JSON object, schema `CamReword`: a list of items, each with `claim_ids`, `ev_ids` and `text_with_placeholders`). The 2026-12-15 live smoke showed that text mode on the small model returns its reasoning and is cut off, so free text is not used.

## 3. What the model may never change

| Thing | Rule |
|---|---|
| Any number | Figures exist only as `{{PLACEHOLDERS}}` filled by code. The model text must contain no digit, number word, currency, percent or date word outside a placeholder (check V5). |
| Evidence ids | Each sentence's `ev_ids` must equal the union of its claims' evidence ids, exactly. The model echoes them back; the code compares them with the claims and uses its own copy, never the model's. |
| The set of claims | A sentence may cite only claims of its own section, given in the input. A new, unknown or cross-section claim id discards the sentence (check V1). |
| Placeholders | Every required placeholder exactly once, no extra one (check V4, V6). |
| Facts and judgements | No new fact, cause, comparison, recommendation, grade or decision. Decision words are allowed only in `CLAIM_PROPOSAL`, and there only with "recommend" (V7). |
| Section order, limitations, objection codes, officer answers | Fixed by the planner. Not sent to the model. |
| A HARD rule or any policy outcome | Never stated differently from the stored result; the model sees only the claim code. |
| Markup | No markup, link or entity (V8). |

## 4. The one rule: verbatim or discarded

Every number and every evidence id must come back verbatim, or the model text is discarded. Concretely, a reworded sentence is accepted only if all of these hold:
1. It passes the existing verifier checks V1 to V8 with origin LLM (the strictest setting).
2. The placeholders it uses are exactly the sentence's required set, once each.
3. The `ev_ids` it returns equal, as a set, the evidence ids of its claims.
4. After the code renders the placeholders, the text outside the placeholder values has no digit (so the only numbers in the sentence are the ones the code supplied).
5. The sentence cites only claims that were in the input for that section.

A sentence that fails any check is discarded and replaced by the template sentence of the same claims (origin TEMPLATE). A malformed or unparseable answer discards the whole section's reworded text. A discarded model sentence is never repaired, trimmed or retried with the model's words.

## 5. Off by default

- Config switch `cam.reword`, default false. Setting a model in `ctx.llm` alone never turns it on (the same rule as Challenger layer 2).
- `ctx.llm` is None or the switch is off: no model call at all, and the memo is byte-identical to today's (a test pins this).
- `graph.py` passes `llm=None` today and stays that way until Nikhil's Structuring work lands and he agrees the wiring. CI and tests use scripted replies and replay only; no test reaches a real model.

## 6. The deterministic CAM stays the fallback

- Model down, failed, falls back, over budget, or answer unusable: that section is the template text, `fallback_used` is set, and the CAM is complete. Rewording can only make a section differ in wording, never in content, and never makes the memo shorter or longer in claims.
- The memo remains reproducible: model answers are cached by the LLM layer (key over prompt, schema, model digest and options), and replay mode returns the same answers, so the same inputs and the same cache give a byte-identical memo and `cam_hash`.
- The `origin` field on each sentence says which sentences are TEMPLATE and which are LLM, so an officer can see exactly where wording came from.

## 7. How it is tested without a model

All tests use the scripted `FakeLLM`; nothing needs Ollama.
- Verbatim return (the model hands the template back with its placeholders and ids) is accepted and gives origin LLM.
- One test per discard reason: missing placeholder, duplicated placeholder, extra placeholder, a numeral, a number word, a currency word, a percent word, a date or month word, a decision word outside `CLAIM_PROPOSAL`, markup, a link, non-ASCII look-alikes, a sentence over the length limit, a missing evidence id, an extra evidence id, an evidence id of another case, an unknown claim id, a claim of another section, and hostile instruction text. Each falls back to the template for that claim and leaves every other sentence untouched.
- Model down, failed, falling back, budget exhausted, malformed JSON, wrong schema: templates for the section, `fallback_used` set, no exception.
- Switch off, or `ctx.llm` None: zero model calls, and the memo equals today's byte for byte for scenarios A, B and C (pins T-CAM-141).
- Replay: two runs with the same cached answers give the same bytes and `cam_hash`.
- Property test: for every accepted sentence, the numbers in the rendered text are exactly the placeholder values the code supplied, and its evidence ids equal its claims'.
- A mutation check for each discard rule (remove the rule, a test fails).
- A real-model run is a separate smoke note, never part of CI, and is described as a smoke test, not a benchmark.

## 8. Sizes [ESTIMATE, hours]

| Piece | Hours |
|---|---|
| `CamReword` schema, prompt file `cam_reword.v1.md`, prompt test | 2 |
| Reword module: call, parse, the five acceptance checks, per-sentence fallback | 5 |
| Planner and writer integration, config switch, `fallback_used` | 2 |
| Tests (section 7) and mutation checks | 4 |
| Docs and PR | 1 |
| **W3-SK-02 total** | **14** |
| Real-model smoke run, if wanted | 2 |

Related sizes: W3-SK-01 (Challenger layer 2) has about 6 hours left (retire earlier-round model objections 3, `ChallengerCritique` schema class and replay test 3) plus a real-model run I cannot size. W3-SK-03 is cut.

## 9. Decisions needed

1. Does a model sentence that is discarded and replaced by its template count toward `deleted_count`? Recommendation: no, because that ratio measures missing evidence, and the template sentence is present.
2. `fallback_used` is one flag per `CamVersion`. Recommendation: set it when any section fell back to templates because the model was unusable, and not when a single sentence was discarded.
3. Model tier for rewording: SMALL (fast, the smoke showed it can hold a schema) or LARGE. Recommendation: SMALL first, since the output is a rewording of fixed text and every output is checked in code.
4. Is a contract change needed? Recommendation: none. `CamSentence.origin` and `CamVersion.fallback_used` already exist.

## 10. Not in this note

No code, no change to `case_facts.py`, the generator or `contracts/`, and no wiring in `graph.py`.
