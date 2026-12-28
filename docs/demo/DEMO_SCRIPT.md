# Demo script, 8 minutes at most

One person clicks and speaks. Say the words in your own way; they are here so you don't get stuck. Everything on the screen is made up by us, so say that once at the start.

**These times are an estimate. Nobody has timed this script with a real voice yet.** Speaking is counted as 130 words a minute. The waiting time of the app was measured on 25 December 2026 on our laptop, with every click done by a program; for a person, 2 seconds are added for each click and 1 second for every 3 letters typed. The time that is left over is for pauses and for pointing at the screen.

| Part | Plan | Speaking | Clicking and waiting | Estimate |
|---|---|---|---|---|
| The desk | 0:45 | 0:32 | 0:03 | 0:35 |
| A cheat | 1:45 | 0:59 | 0:21 | 1:20 |
| No Sign and approve button | 0:30 | 0:17 | 0:05 | 0:22 |
| Try to fool us | 2:00 | 0:52 | 0:54 | 1:46 |
| An honest business | 1:00 | 0:28 | 0:18 | 0:46 |
| Ask it | 0:45 | 0:09 | 0:34 | 0:43 |
| Nobody can change the past | 0:30 | 0:13 | 0:06 | 0:19 |
| The end | 0:15 | 0:14 | 0:00 | 0:14 |
| **Together** | **7:30** | | | **6:05** |

## Before the demo (15 minutes earlier)

1. Plug in the laptop and close other programs. Docker Desktop must say that it is running.
2. In the Ubuntu terminal, in the repository: `bash spikes/rishith/demo_live.sh start`. Wait for the line `READY=http://127.0.0.1:5173`. This took 6 to 10 minutes on our laptop on 25 and 26 December 2026. The line `FILES=` below it shows the folder with the PDF files.
3. `bash spikes/rishith/demo_live.sh passwords`. Do this before you share your screen.
4. Open http://127.0.0.1:5173 and sign in as `officer1`. Check that **Cases** shows three businesses:

| Business | What it shows |
|---|---|
| Meruva Textiles | an honest business, grade A, nothing to answer |
| Talari Traders | money that goes in a circle, on hold (calculated grade E), blocked |
| Palmora Agro | the bank statement is missing, so the agents stopped |

5. Open Talari Traders, then **6 transactions**, and wait until the page of each step is there. The first drawing can take half a minute on a hot laptop; after that the pictures are kept and come at once.
6. Open **Try to fool us** and send in one trick as a test. Then you know how long it takes on this laptop. This test stays in the list as a fourth case.

## The demo

### 0:00 The desk (45 seconds)

**Click** Desk.

**Say:** "This is the desk of a loan officer. A small business asks for a loan and brings a pile of papers. Checking them by hand takes a long time, and it's easy to miss something. Saakshya reads the papers, and eight agents check them one after the other. But it never gives a loan. A person decides. And all the businesses you see today are made up by us."

### 0:45 A cheat (1 minute 45)

**Click** Cases, then Talari Traders, then **See what each agent did, step by step**.

**Say:** "Talari Traders looks good on paper. A lot of money comes in. Let's see what the agents say."

**Click** the step **Intake**. **Say:** "The first agent opens each file safely and reads it. It keeps the page and the row of every figure, so we can always go back to the paper."

**Click** the step **Fraud**. **Say:** "Here it is. The money leaves Talari, goes to a second company, then to a third, and comes back. It looks like sales, but it's the same money going round. These are the real rows of the bank statements."

**Click** **6 transactions**. The circle opens step by step, with the marked row of each bank statement. **Click** **Step 3** to show how the money comes back. Go back with the button **Talari Traders** at the top left.

**Click** the step **Policy**. **Say:** "The bank's rules are fixed code. A critical fraud flag breaks a hard rule. So nobody can approve this loan."

**Click** the step **Challenger**. **Say:** "This agent has one job: to find reasons to say no. That way we don't fall in love with our own answer."

### 2:30 No Sign and approve button (30 seconds)

**Click** the last step, **The officer**, then **Open the case and decide**. Point at the box **Your decision**.

**Say:** "There is no Sign and approve button here. It's not just hidden: if somebody sends the approval to the server by hand, the server refuses it too. The officer can reject, or send the case back for better papers."

### 3:00 Try to fool us (2 minutes)

**Click** Try to fool us. Choose **Change a number in the bank statement**, type a business name that somebody in the room calls out (letters and spaces only, at least three letters), and **click Send it in**.

**Say while it works:** "Now it's your turn. We make one payment in the bank statement bigger, like somebody would do with a PDF editor. The agents get the files without any hint. They go through the same upload and the same checks as every other case."

It takes about half a minute when the laptop is cool, and a minute or more when it is hot. In the night of 26 December 2026, after hours of tests, it took 4 to 5 minutes. On 28 December 2026 it took 2 minutes 27 seconds. If it takes long, go on with the next part. Don't reload the page. Come back when the case is under **Cases** as **Blocked**; if you come back earlier, the page looks empty.

**When it says "Caught", say:** "Here is what we planted, and here is what the agents wrote. The balance doesn't add up any more."

**Click** **See how it was found**, then the step **Challenger**. **Say:** "Now nobody can approve this loan until a fresh statement comes. We tried each trick many times and wrote down what still gets past us. If somebody corrects every balance too, the paper adds up and we miss it. Only a statement straight from the bank can settle that."

### 5:00 An honest business (1 minute)

**Click** Cases, then Meruva Textiles.

**Say:** "A good system also has to leave honest people alone. Meruva Textiles has grade A, and nothing blocks it. The memo is one page, and each figure has its source."

**Click** the tab **Memo**, then the tab **Tools**. Move the **Amount** slider to about ₹30 lakh, until it says that the cash is not enough.

**Say:** "And if the loan was bigger? You see at once whether the cash still covers it."

**Click** the tab **Summary**. In the decision box **click Sign and approve**, then **Yes, sign and approve**.

**Say:** "I decide, not the computer. It saves a draft sanction record. No money moves."

### 6:00 Ask it (45 seconds)

**Click** the round **?** at the bottom right (it is called Sarathi when you point at it). Type: `Which case is the riskiest?` Then: `What is the minimum credit score?` Then: `approve this loan`.

**Say:** "The officer can ask in everyday words. It answers only from the stored cases and rules. And it never approves."

### 6:45 Nobody can change the past (30 seconds)

**Close** the chat with the **×**; it covers the page. **Click** Audit trail. Under **What if someone tried to cheat?** click **Show me**.

**Say:** "Every decision is written to the audit trail, also the approval I just made. Each line is tied to the one before. If somebody changes an old line, the check finds it."

### 7:15 The end (15 seconds)

**Say:** "So: eight agents do the checking, each figure has a source, and a person decides. What it can't do yet is written down. Thank you. What would you like to try?"

## If something fails

| What you see | What to do | What to say |
|---|---|---|
| The page doesn't open, or it says "The server cannot be reached" | In the terminal: `stop`, then `start` again. It makes three new cases and new passwords | "I'll restart it. In the meantime, let me tell you how the agents work." |
| Too many failed sign-in attempts | Wait 15 minutes, or `stop` and `start` for new passwords | |
| The trick takes too long | Go on with Meruva Textiles and come back. The case is also in the list under **Cases** | "It's reading real PDF files on this laptop. Let's look at another case." |
| The trick isn't caught | Open the case and show what the agents did find | "Good, that's one it misses. We write those down." Don't explain it away |
| The case says that the analysis stopped | Click **Run the analysis again** on the case page | "The computer stopped in the middle. Nothing was approved, and we just start again." |
| The microphone doesn't work | Type the question | |
| The chat gives a wrong answer | Open the case itself | "The chat is only a helper. The case page counts." |
| Nothing works | Open this repository and show `docs/results/known_misses.md` and the pictures in `docs/demo/` | |

## If you have more time

These steps are extra. They are not in the 8 minutes; take one only if somebody asks or a part went faster than planned.

- **What would make this a yes?** Open Talari Traders, tab **Tools**. The first box says what stands in the way and what moved the grade. Say: "Only the person who decides sees this. We never send it to the customer, because it would teach a cheat what to change."
- **How much may sales fall?** Open Meruva Textiles, tab **Tools**, under **What if sales fall?** Say: "If the costs fall with the sales, this loan holds until sales fall by about 13%. If no cost falls at all, only until about 4%. The truth lies between the two. It's a calculation, not a forecast."
- **What changed since run 1.** After the trick: open that case, write a reason, click **Send back**, then **Upload documents**, and **Start analysis** without a new file. The case runs again and you watch the agents work. Then click **Open the case** or **Review and decide**: the Summary says "Still the same problem." Say: "With a fresh statement from the bank, this says that the problem is gone. And if a check could not be made again, it says so. That isn't an improvement."
- **Tell the customer.** After a decision, the tab **Tell customer** on the case page shows a draft. Switch between English, Telugu and Hindi. Say: "It never says why we suspect something, and nothing goes out by itself." Without a mail account the box says that mail is not set up; that is fine for the demo.
- **Sanctions.** After you approved Meruva Textiles, open **Sanctions** and click the name. It says "Checked just now: both still fit." Say: "Each time we open this page, the signed memo is checked again. If somebody changed it, we see it here."
- **Print the memo.** Open Meruva Textiles, tab **Memo**, and print. After you approved it, the paper carries the name you signed in with, the role and the time. Every figure has a numbered source.
- **Ask Hetu.** Open Talari Traders, click **Ask about this case**, ask `Why is it blocked?` Then click one of the next questions.
- **Palmora Agro**: open the case, click **Add the missing document** and add `8-palmora-bank-statement.pdf` from the `FILES=` folder. Account details: Applicant, Current, Palmora Agro, SYNT0000001. Click **Upload** and wait until the bank statement says "Uploaded". Then click **Start analysis**; you see the agents work, and then a replay of the run.
- **Two people for one loan.** The three ready-made cases were opened by the setup program, so `officer1` can approve them. Open a case that you made yourself, for example from **Try to fool us**: **Sign and approve** is off and the page says "You opened this case, so another officer has to approve it." If nothing else blocks the case, `officer2` can approve it from a private (incognito) window. Say: "One person can't open a loan and approve it alone. The server refuses it too."
- **Audit trail as `admin1`**: only an admin has the box **Has anyone changed the diary?** Its button **Check now** checks the real trail. Use a private (incognito) window for this.
- **How it works**: each agent, what it checks and what it does when something is missing.
- **For technical questions, as `admin1`**: the officer's screens show no code. Open a private (incognito) window, sign in as `admin1`, open a case and click **See what each agent did, step by step**. The button **Idea and code** shows the code that runs, and **Behind the screen** shows every message and check in order.

## Questions they may ask

- **Do you use an AI model to decide?** "No. All figures, rules and grades are normal code, so the same papers always give the same result. A local model can help to word an answer in the chat, but it is off unless we switch it on."
- **Does it work with real bank statements?** "We haven't tried one. It reads our own layout and six common column styles that we drew ourselves."
- **How good is it?** "The Desk page shows how often each trick was caught. We made those cases ourselves, so it says nothing about other kinds of fraud."
- **What happens without internet?** "It keeps working. On 25 December we switched the network off, and it still caught the circle trick. All checks run on this laptop, and so does Hetu, who answers questions about a case. Only two extras need internet: sending an e-mail to the customer, and Sarathi's wider answers to general questions. Both are off today." (Say the last sentence only if it is true.)
- **Can someone use one bank statement for two loans?** "The case gets a warning that names the other case; it's in the Tools tab. It compares the other papers, the PAN and the bank account too. It blocks nothing, because an honest customer can send the same statement twice. So the officer asks why. If somebody also changes one of the first or last rows, we miss it."
- **What did you not manage?** "It can't read scans or photos. We haven't tried a real bank's file. And some tricks still get past us, for example a changed number when every later balance is corrected too. We wrote all of them down."

## After the demo

`bash spikes/rishith/demo_live.sh stop`. The database of this demo stays in `data/`, and it is not sent to GitHub.
