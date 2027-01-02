<p align="center"><img src="docs/assets/readme/hero.svg" alt="Saakshya, the MSME loan underwriting desk" width="100%"></p>

<p align="center">
<img src="docs/assets/readme/stack.svg" alt="Python 3.12, FastAPI, LangGraph, React 19, TypeScript, SQLite, Docker; made-up data only" width="86%">
</p>

<p align="center">
<a href="#the-problem">Problem</a> ·
<a href="#the-eight-agents">Agents</a> ·
<a href="#a-cheat-caught">A cheat, caught</a> ·
<a href="#screens">Screens</a> ·
<a href="#architecture">Architecture</a> ·
<a href="#measured">Results</a> ·
<a href="#start-the-demo">Run it</a> ·
<a href="#known-limits">Limits</a>
</p>

---

We built **Saakshya** (from the Sanskrit for *testimony*) to help a credit officer check a loan application from a small business. Our app reads the papers, works out the figures, looks for fraud, applies the lender's rules, argues against the loan and writes a memo.

> [!IMPORTANT]
> **Then it stops. A person decides every case, and the app never moves money.**
> We made up every business, name, number and PDF in this repository. Don't put real customer papers into it.

## The problem

A small business asks for a loan and brings a pile of papers: bank statements, GST returns, financial statements, identity papers. An officer has to read all of it, add it up, and notice when something is wrong. Money sent round in a circle can look exactly like healthy sales.

We don't think a chatbot that summarises the papers solves this. In our view an officer needs to know **where each figure came from**, **which rule it breaks**, and **what argues against the loan**.

| What a lender needs | What we do about it |
|---|---|
| Figures that can be checked | Every figure keeps its document, page and row |
| Limits that can't be talked around | 15 policy rules in code, 10 of them hard. The server refuses an approval that breaks one |
| Fraud that can be proved | Each finding lists the bank transactions behind it |
| A second opinion | We added a Challenger agent whose only job is to say why not |
| A named person responsible | Maker and checker: whoever opens a case cannot approve it |

## The eight agents

<p align="center"><img src="docs/assets/readme/pipeline.svg" alt="Animated flow of the eight agents and the person who decides" width="100%"></p>

We wrote all eight as plain code with fixed rules. In the running app, none of these eight agents uses a language model or needs internet, so the same papers give the same answer. This is about the eight agents only: Sarathi, the guide, can use an online model when somebody sets it up ([With and without internet](#with-and-without-internet)).

| Agent | The question it answers | What it hands on |
|---|---|---|
| Intake | Can we trust this file, and what does it say? | Every figure with its document, page and row, and warnings about the file |
| Cash flow | How much money does this business really make? | Sales, free cash, bounces, and how well the cash covers the debt |
| Fraud | Is this money what it seems to be? | Findings with the bank rows behind them, such as money going in a circle |
| Credit risk | How risky is this business? | A grade from A to E, with the points behind it |
| Policy | Do the bank's rules allow this loan? | Passed, failed or not checked for 15 rules, 10 of them hard |
| Structuring | Which loan can this business repay? | One proposal: amount, time, rate and EMI |
| Challenger | Why should we say no? | Objections. Some block the loan, the others need an answer from the officer |
| Memo | Can the officer read it all on one page? | The credit appraisal memo, with a source for every figure |

<details>
<summary><b>How the agents talk to each other</b></summary>

<br>

We also let the agents ask each other. Fraud can ask Cash flow to count again without suspicious money, and Cash flow answers. Intake tells Cash flow which bank row does not add up; Cash flow counts with and without it and tells the Challenger. When the cover is close to its limit, the Challenger asks Structuring if the loan still holds with 10% less free cash. The last two talks are only for the officer to read: they change no grade and no rule. Policy works twice: before the loan is sized, and on the loan itself.

```mermaid
sequenceDiagram
    autonumber
    participant I as Intake
    participant C as Cash flow
    participant F as Fraud
    participant S as Structuring
    participant X as Challenger
    participant O as Officer
    I->>C: this bank row does not add up
    C->>X: the figures with and without it
    F->>C: count again without this money
    C-->>F: new total
    X->>S: does the loan hold with 10% less free cash?
    S-->>X: cover, limit, holds or not
    X->>O: objections, blocking or to be answered
```

</details>

## A cheat, caught

Our demo business *Talari Traders* looks fine on paper: plenty of money comes in.

<p align="center"><img src="docs/assets/readme/money-circle.svg" alt="The money circle, animated" width="100%"></p>

We block the case. It has no approve button, and our server also refuses an approval sent by hand.

<p align="center"><img src="docs/assets/readme/evidence-trail.svg" alt="From a memo sentence to the original page" width="100%"></p>

## Screens

### A blocked case

We show the result, the grade and the reason before any scrolling.

<p align="center"><img src="docs/assets/readme/blocked-case.jpg" alt="A blocked case" width="100%"></p>

### The proof

We walk through the circle step by step, with the bank rows marked.

<p align="center"><img src="docs/assets/readme/money-circle-screen.jpg" alt="The proof" width="100%"></p>

### The credit appraisal memo

The small numbers lead to our sources.

<p align="center"><img src="docs/assets/readme/memo.jpg" alt="The credit appraisal memo" width="100%"></p>

## Where a person decides

- An officer or an admin approves, rejects or sends back each case, on the case page. The person who opened a case cannot approve it: another officer must. An analyst can only look, and reads PAN and account numbers masked, without the pictures of the pages.
- If a hard rule fails, nobody can approve. The server refuses it too, also when the request is sent by hand.
- If a row of the applicant's bank statement does not add up, nobody can approve either, until a fresh statement comes in.
- The officer has to answer the other objections in writing before approving.
- If the same paper, the same PAN or the same bank account was already used in another case, the Tools tab of the case shows it. It blocks nothing: the officer asks why.
- An approval saves a draft sanction record. No money moves.
- Every decision is written to the audit trail. Each line is tied to the one before it, so a changed line is found.

<p align="center"><img src="docs/assets/readme/case-life.svg" alt="The life of a case" width="100%"></p>

## What helps the officer

- **Our first page** lists the cases that need a person: stuck, ready, needs answers, blocked. The one that waits longest is first.
- **"What would make this a yes?"** (Tools tab) says what stands in the way, what would settle it and who has to act. It is only for the person who decides, never for the customer.
- **"What if sales fall?"** (Tools tab) says from which drop in sales the loan no longer holds: once if the costs fall with the sales, once if no cost falls. The truth lies between the two. It is a calculation, not a forecast.
- **"What changed since run 1"** comes first when a case ran again: is the problem gone, still there, or could it not be checked?
- **"What if the rate or the costs go up?"** (Tools tab) shows the cover with a higher rate and higher costs. It changes nothing in the case.
- **Red flags, document checks and the source counts** say on the case what to look at first, how much of the memo points to a source, and how many rules could be checked.
- **Consent** of the applicant can be recorded on the case. It is a record only: it blocks nothing, and it is not by itself compliance with the data protection law.
- **Sanctions** lists the approved loans and checks each memo against its fingerprint. The memo can be printed.
- **Tell the customer** drafts an e-mail in English, Telugu or Hindi. The officer reads it, may change it, and sends it. It says nothing about fraud, grades or rules. A native speaker has not read the Telugu and the Hindi yet.
- **Hetu** answers questions about one case, with the rows behind the answer. **Sarathi** is the guide on every page: what a button does, what a word means. Neither of them can approve or change anything.

## Architecture

<p align="center"><img src="docs/assets/readme/architecture.svg" alt="Architecture of Saakshya" width="100%"></p>

**Layers.** We let a higher layer import a lower one, never the reverse, and our build checks it:
`api → orchestrator → agents → ingestion → store · kernel · llm → contracts`

<details>
<summary><b>Safety and reliability</b></summary>

<br>

| Risk | What stands in the way |
|---|---|
| A hostile PDF | Read in a separate child process with limits on time and memory |
| Text hidden in a document | Scanned for and reported; agents follow fixed code, not text in a file |
| An invented sentence in the memo | Each claim must cite a source that exists in this case, or it is deleted |
| Approval by the wrong person | Seven checks and the write happen in one database transaction |
| The worker dies half way | The job is picked up again, and nothing is stored twice |
| A quietly edited history | The audit lines are chained by hashes |

Ours is a proof of concept. We have not had an outside security test.

</details>

## With and without internet

Our eight agents, all checks, the rules, Hetu and the pages work without internet. We keep two things that need it switched off until somebody sets them up ([docs/setup/SETUP.md](docs/setup/SETUP.md), sections 7c and 7d):

- **sending an e-mail** to the customer, only to addresses on a list, or to any address when the list holds a `*`;
- **Sarathi's wider answers**, when a general question has no answer in the app. A question in which the server recognises a customer is not sent. A rare name can still be missed. The admin can switch this off for everybody.

## Measured

| What we ran | Result |
|---|---|
| 280 cases from our own generator, 28 December 2026 | **240 of 240** tricks caught, **40 of 40** honest businesses left alone |
| 14 cases drawn by separate code that we also wrote | **12 of 14** right |
| Automated tests, GitHub check of `main` on 1 January 2027 | **9,311** passed: 8,445 Python and 866 web |
| [33 made-up files, good and bad](docs/results/reading_table.md) | which ones the app reads, which it refuses, and what it says |
| [Time for one demo case](docs/results/case_timing.md), 1 January 2027 | 65 to 100 seconds in nine runs, on one laptop. It is not the demo laptop |
| [Approval safety script](spikes/nikhil/approval_safety.py) | **8 of 8** as expected: one clean approval goes through, six bad ones are refused, a double click counts once |

> [!NOTE]
> We measured these on made-up cases, not on real ones. They are not real-world accuracy. See [final runs](docs/results/final_runs.md) and [every miss we measured](docs/results/known_misses.md).

## Start the demo

You need Docker and an Ubuntu terminal (on Windows: WSL2, with the repository inside Ubuntu and not under `/mnt/c`).

```bash
make build                                      # once, several minutes
make web-check                                  # once: installs the web packages and tests the pages; 4 minutes
bash spikes/rishith/demo_live.sh start          # three made-up cases; 6 to 10 minutes on our laptop
bash spikes/rishith/demo_live.sh passwords      # the sign-in passwords of this demo
```

On a slow laptop `make web-check` can end with an error because some page tests need more than their 5 seconds ("Test timed out in 5000ms"). The packages are installed by then, so go on with the next line. The start is quiet for several minutes after the line `seeding the three cases`; it is ready when it prints `READY=`.

Open http://127.0.0.1:5173 and sign in as `officer1`. To stop: `bash spikes/rishith/demo_live.sh stop`. What to click and say: [docs/demo/DEMO_SCRIPT.md](docs/demo/DEMO_SCRIPT.md). When something doesn't start: [docs/setup/SETUP.md](docs/setup/SETUP.md), section 11.

## Run the tests

We always run them in the container, never with the Python of our own computer. Please do the same.

| Command | What it does |
|---|---|
| `make doctor` | shows the versions and checks them |
| `make check` | style, types, import rules and unit tests; must pass before every commit |
| `make web-check` | types and tests of the web pages |
| `make test-contract-snapshot` | the shared data shapes and the API did not change by accident |
| `make chaos` | stops the worker in the middle of a case and checks that nothing is lost or doubled |
| `make test-module M=fraud` | the tests of one folder |

## Known limits

- We have not tried a real bank's file. We read bank statements in our own layout and in six common column styles that we drew ourselves, and the GST return in two layouts, ours and one we drew after the public form. We read the other papers in our own layout only.
- We don't read scans or photos. Our app names a file it can't read and guesses nothing from it.
- Some tricks get past us: a circle where a company keeps more than 20%, one where we only have the applicant's statement, and a changed number when every later balance was corrected too. Honest firms that trade in a triangle all year can look guilty. All measured gaps: [docs/results/known_misses.md](docs/results/known_misses.md).
- Measured on our own made-up cases, not on real ones: 240 of 240 tricks caught and 40 of 40 honest businesses left alone on 280 cases from our own generator, and 12 of 14 right on cases drawn by separate code ([docs/results/final_runs.md](docs/results/final_runs.md)).
- The points, limits and interest rates are our own choices. A real lender has to set them.
- We can store the income tax return and GSTR-1, but we don't read them yet.
- We have only tried the e-mail and the online model with stand-ins on our own computer, never with a real mail account or a real key.
- Sarathi keeps a question on this computer when it holds a common Indian name, or an unknown word after "my customer". A rare name that stands alone, or an unusual spelling, can still be missed. Such a question can then go to the online model.
- If somebody edits the stored loan or memo together with its fingerprint, our app does not notice.
- The chat and the case list can say that all papers are here when the applicant's bank statement could not be read.
- We run it on one computer with one database file.

## Where things are

```text
src/saakshya/
├── contracts/      shared data shapes
├── store/          cases, evidence, jobs, audit chain
├── kernel/         pure maths: finance, fraud searches, policy, scorecard
├── ingestion/      reads and checks the PDFs
├── agents/         the eight agents
├── orchestrator/   the graph and the worker
└── api/            sign-in, roles, routes
web/                the pages (React)
config/             the lending rules and the scorecard
synthetic/          the generator of made-up cases and PDFs
docs/               design, results, setup, demo script
```

[How we built it, and why](docs/architecture/saakshya_architecture.md) · [Setup](docs/setup/SETUP.md) · [Demo script](docs/demo/DEMO_SCRIPT.md) · [Contributing](CONTRIBUTING.md)

## Team Abhyudaya

We are five students from B V Raju Institute of Technology, Narsapur.

| Member | What we built |
|---|---|
| **Nikhil Mamilla** (captain) | Architecture, contracts, store, orchestrator, Structuring agent, integration |
| **Kasani Hansika Goud** | Document reading, file safety, Intake agent |
| **Poduri Sesha Sai Sathwik** | Finance and fraud maths, Cash flow agent, Fraud agent, loan planner |
| **Dosapati Venkata Saket** | Rules engine, Policy agent, Challenger, Memo agent, model layer |
| **Rishith Reddy Bolledla** | API, web pages, scorecard, Credit risk agent, demo |

<p align="center"><sub>Virtusa Jatayu Season 6 · Use Case 1 · Made-up data only</sub></p>
