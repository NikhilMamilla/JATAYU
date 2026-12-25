# Saakshya

Saakshya helps a credit officer check a loan application from a small business (MSME). It reads the papers, works out the figures, looks for fraud, applies the bank's rules, argues against the loan, and writes a memo. Then it stops. **A person decides every case, and the app never moves money.**

Virtusa Jatayu Season 6, Use Case 1. Team Abhyudaya, BVRIT Narsapur.

**Made-up data only.** Every business, name, number and PDF in this repository was made by us. Don't put real customer papers into it.

## The eight agents

They work in this order. All of them are plain code with fixed rules; none of them uses a language model.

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

The agents also ask each other. Fraud can ask Cash flow to count again without suspicious money, and Cash flow answers. Intake tells Cash flow which bank row does not add up; Cash flow counts with and without it and tells the Challenger. When the cover is close to its limit, the Challenger asks Structuring if the loan still holds with 10% less free cash. The last two talks are only for the officer to read: they change no grade and no rule. Policy works twice: before the loan is sized, and on the loan itself.

## Where a person decides

- An officer or an admin approves, rejects or sends back each case, on the case page. An analyst can only look.
- If a hard rule fails, nobody can approve. The server refuses it too, also when the request is sent by hand.
- If a row of the applicant's bank statement does not add up, nobody can approve either, until a fresh statement comes in.
- The officer has to answer the other objections in writing before approving.
- If the same bank statement was already used in another case, the Tools tab of the case shows a warning. It blocks nothing: the officer asks why.
- An approval saves a draft sanction record. No money moves.
- Every action goes into an audit trail. Each line is tied to the one before it, so a changed line is found.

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

Always in the container, never with the Python of your own computer.

| Command | What it does |
|---|---|
| `make doctor` | shows the versions and checks them |
| `make check` | style, types, import rules and unit tests; must pass before every commit |
| `make web-check` | types and tests of the web pages |
| `make test-contract-snapshot` | the shared data shapes and the API did not change by accident |
| `make chaos` | stops the worker in the middle of a case and checks that nothing is lost or doubled |
| `make test-module M=fraud` | the tests of one folder |

## Known limits

- No real bank's file has been tried. Bank statements are read in our own layout and in six common column styles that we drew ourselves. The GST return is read in two layouts, ours and one drawn after the public form. The other papers are read in our own layout only.
- Scans and photos are not read. A file it can't read is named, and nothing is guessed from it.
- Some tricks get past it: a circle where a company keeps more than 20%, one where we only have the applicant's statement, and a changed number when every later balance was corrected too. Honest firms that trade in a triangle all year can look guilty. All measured gaps: [docs/results/known_misses.md](docs/results/known_misses.md).
- The points, limits and interest rates are our own choices. A real lender has to set them.
- The income tax return and GSTR-1 can be stored, but they are not read yet.
- It runs on one computer with one database file.

## Where things are

| Folder | What is in it |
|---|---|
| `src/saakshya/` | the code, in layers: contracts, then store, kernel and llm, ingestion, agents, orchestrator, api |
| `web/` | the pages (React) |
| `config/` | the lending rules and the scorecard |
| `synthetic/` | the generator of made-up cases and PDFs |
| `docs/architecture/saakshya_architecture.md` | how it is built, and why |

Working on the code: [CONTRIBUTING.md](CONTRIBUTING.md) for branches and commits, `.github/CODEOWNERS` for who owns which folder.
