# How long one case takes

**On Nikhil's laptop, a demo case took between 65 and 100 seconds**, from the first upload until it waits for the officer.

**This was not measured on the demo laptop.** No online model was used. All data is synthetic.

Run on 1 January 2027, 11:21 to 11:35 IST, with `benchmarks/case_timing.py` at `65755f5a24018b640626984188d3532e869a4121`.

| Case | Files | Round 1 | Round 2 | Round 3 | Median | Of that, uploading (median) |
|---|---|---|---|---|---|---|
| Meruva Textiles | 7 | 83.1 s | 100.0 s | 77.3 s | 83.1 s | 38.6 s |
| Talari Traders | 9 | 89.3 s | 98.1 s | 99.4 s | 98.1 s | 45.5 s |
| Palmora Agro | 7 | 64.7 s | 73.3 s | 72.0 s | 72.0 s | 32.6 s |

All nine runs ended in `AWAITING_APPROVAL`.

## How it was measured

- **Computer:** AMD Ryzen 5 3450U, 8 threads, 2.8 GB of memory for Linux, WSL2, Python 3.12.16, plugged in. No other test or container was running. The code editor was open.
- **Model:** none, online or local. The worker passes no model to the agents, and the container had no network (`--network none`).
- **Each round** had a new database and its own real worker process. The three cases went one after the other.
- **In the time:** the real upload service with all its checks, the wait for the worker, reading the papers, and all the agents.
- **Not in the time:** making the PDFs, creating the case, starting the worker, the browser and the HTTP layer, and a person choosing files.
- Palmora Agro has its bank statement here. In the live demo it is left without one.

To run it again, in the development container:

```bash
PYTHONPATH=.:src python -m benchmarks.case_timing 3
```

## What this does not show

- **The time on another computer.** On the demo laptop, the 280 lab cases had a median of 12 s and a longest of 20 s (`final_runs.md`). Those are other cases, measured with another script, so the two pages cannot be compared line by line.
- **The time under load.** On the same laptop, with many tests running at once, one run alone took up to 276 s.
- **More cases at the same time.** There was one worker and one case at a time.
- Nine runs show the range on that morning. They are not a promise.
