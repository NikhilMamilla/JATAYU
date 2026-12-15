# Layering: who may import whom

Owner of this page: Rishith (R-NK-02 / W2-RS-07, Tue 15 Dec 2026). The rules themselves live in `.importlinter`
and are checked by `lint-imports` inside `make check` ("Contracts: 5 kept, 0 broken."). If this page and
`.importlinter` disagree, `.importlinter` wins and this page is wrong.

## The layers

Higher layers may import lower ones, never the reverse:

| Layer | Package | What lives there |
|---|---|---|
| 6 | `saakshya.api` | FastAPI routers, auth, request and response models |
| 5 | `saakshya.orchestrator` | the graph, the worker, jobs and the sweeper |
| 4 | `saakshya.agents` | the eight agents |
| 3 | `saakshya.ingestion` | upload, file checks, the child parser process, parsers, evidence building |
| 2 | `saakshya.store`, `saakshya.kernel`, `saakshya.llm` | SQLite store; pure finance, policy and scoring; the LLM client. Peers: none imports another |
| 1 | `saakshya.contracts` | pydantic models, ids, enums, error catalogue, ports (protocols) |

## The five contracts

1. **Layers** (above). Example: `store` may not import `agents`; `contracts` imports nothing of ours.
2. **Agents are independent.** No agent imports another (`intake`, `cash_flow`, `fraud`, `credit_risk`,
   `policy`, `structuring`, `challenger`, `cam_writer`). They talk through the store, by way of ports.
3. **Agents use ports only.** An agent may not import `store`, `llm`, `ingestion`, `orchestrator` or `api`.
   It receives a `CaseReader`, an `AgentWriter` and an LLM port through its context. The orchestrator wires the
   concrete classes.
4. **Ingestion uses contracts and ports only.** No `store`, `llm`, `kernel`, `agents`, `orchestrator` or `api`.
   The parsers therefore carry their own structure checks (for example PAN and GSTIN patterns) instead of
   importing the Credit-Risk identity module.
5. **Kernel and contracts stay pure.** They may not import `httpx`, `requests`, `fastapi`, `uvicorn`,
   `langgraph`, `ollama` or any PDF or image library.

## Rules that are tested but are not import-linter contracts

- **The parent process never imports a PDF library.** Only the child (`python -m saakshya.ingestion.child.worker`)
  does. Fresh-interpreter tests check it: T-RUN-20..24 for the bank path; each W3-RS-07 parser PR adds one for
  its `report` and conversion modules (T-UDY-15, T-BUR-13, T-KYC-11, T-APP-12, once merged).
- **The child imports a task only from `saakshya.ingestion.child.tasks`** (an exact-name allow-list).
- **No `float`** in `src/saakshya/ingestion/` or `synthetic/`; money is integer paise (two guard tests).
- **`synthetic/` is never imported by `src/`.** It is a test tool.

## Where new code goes

| You are adding | Put it in | May import |
|---|---|---|
| a model, id rule, error code or port | `contracts/` (needs a CCR) | standard library, pydantic |
| a pure calculation (ratio, rule, score) | `kernel/` | `contracts` |
| a parser, renderer-facing report or evidence conversion | `ingestion/` | `contracts` |
| an agent | `agents/<name>/` | `contracts`, `kernel` |
| a database read or write | `store/` | `contracts` |
| an endpoint | `api/` | everything below it |

When `lint-imports` reports a broken contract, move the code or add a port in `contracts/`. Do not widen
`.importlinter`: that is a Tier 1 change for Nikhil.
