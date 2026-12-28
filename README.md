# Saakshya

Saakshya helps a credit officer check a loan application from a small business (MSME). It reads the papers, works out the figures, looks for fraud, applies the bank's rules, argues against the loan, and writes a memo. Then it stops. **A person decides every case, and the app never moves money.**

Virtusa Jatayu Season 6, Use Case 1. Team Abhyudaya, BVRIT Narsapur.

**Made-up data only.** Every business, name, number and PDF in this repository was made by us. Don't put real customer papers into it.

## The eight agents

They work in this order. All of them are plain code with fixed rules; none of them uses a language model, and none of them needs internet.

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

- An officer or an admin approves, rejects or sends back each case, on the case page. The person who opened a case cannot approve it: another officer must. An analyst can only look, and reads PAN and account numbers masked, without the pictures of the pages.
- If a hard rule fails, nobody can approve. The server refuses it too, also when the request is sent by hand.
- If a row of the applicant's bank statement does not add up, nobody can approve either, until a fresh statement comes in.
- The officer has to answer the other objections in writing before approving.
- If the same paper, the same PAN or the same bank account was already used in another case, the Tools tab of the case shows it. It blocks nothing: the officer asks why.
- An approval saves a draft sanction record. No money moves.
- Every decision is written to the audit trail. Each line is tied to the one before it, so a changed line is found.

## What helps the officer

- **The first page** lists the cases that need a person: stuck, ready, needs answers, blocked. The one that waits longest is first.
- **"What would make this a yes?"** (Tools tab) says what stands in the way, what would settle it and who has to act. It is only for the person who decides, never for the customer.
- **"What if sales fall?"** (Tools tab) says from which drop in sales the loan no longer holds: once if the costs fall with the sales, once if no cost falls. The truth lies between the two. It is a calculation, not a forecast.
- **"What changed since run 1"** comes first when a case ran again: is the problem gone, still there, or could it not be checked?
- **"What if the rate or the costs go up?"** (Tools tab) shows the cover with a higher rate and higher costs. It changes nothing in the case.
- **Red flags, document checks and the source counts** say on the case what to look at first, how much of the memo points to a source, and how many rules could be checked.
- **Consent** of the applicant can be recorded on the case. It is a record only: it blocks nothing, and it is not by itself compliance with the data protection law.
- **Sanctions** lists the approved loans and checks each memo against its fingerprint. The memo can be printed.
- **Tell the customer** drafts an e-mail in English, Telugu or Hindi. The officer reads it, may change it, and sends it. It says nothing about fraud, grades or rules. A native speaker has not read the Telugu and the Hindi yet.
- **Hetu** answers questions about one case, with the rows behind the answer. **Sarathi** is the guide on every page: what a button does, what a word means. Neither of them can approve or change anything.

## With and without internet

All eight agents, all checks, the rules, Hetu and the pages work without internet. Two things need it, and both are off until somebody sets them up ([docs/setup/SETUP.md](docs/setup/SETUP.md), sections 7c and 7d):

- **sending an e-mail** to the customer, only to addresses on a list, or to any address when the list holds a `*`;
- **Sarathi's wider answers**, when a general question has no answer in the app. A question in which the server recognises a customer is not sent. A rare name can still be missed. The admin can switch this off for everybody.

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
- Measured on our own made-up cases, not on real ones: 240 of 240 tricks caught and 40 of 40 honest businesses left alone on 280 cases from our own generator, and 12 of 14 right on cases drawn by separate code ([docs/results/final_runs.md](docs/results/final_runs.md)).
- The points, limits and interest rates are our own choices. A real lender has to set them.
- The income tax return and GSTR-1 can be stored, but they are not read yet.
- The e-mail and the online model were only tried with stand-ins on our own computer, never with a real mail account or a real key.
- Sarathi keeps a question on this computer when it holds a common Indian name, or an unknown word after "my customer". A rare name that stands alone, or an unusual spelling, can still be missed. Such a question can then go to the online model.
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
