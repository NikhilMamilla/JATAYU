"""Sarathi's own help: words, pages, buttons, polite texts and a friendly hello. Fixed sentences in simple English.

A limit of the lender is never written here: it is added from the loaded policy (`Word.rule`). A question is matched
only when nothing else is asked in it, so "what is cash credit" is a word and "why is their EMI so high" is not."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Word:
    name: str
    text: str
    also: str = ""
    """Other ways to say it, as a regular expression."""
    rule: str = ""
    """The rule of the policy that uses it: its card is shown below the explanation."""


@dataclass(frozen=True, slots=True)
class Page:
    name: str
    text: str
    link: str = ""
    also: str = ""


@dataclass(frozen=True, slots=True)
class Button:
    name: str
    text: str
    link: str = ""
    also: str = ""


WORDS: Final[tuple[Word, ...]] = (
    Word("EMI", "The EMI is the same payment every month until the loan is paid back. A part is interest, the rest pays back the loan. Example: ₹1,00,000 at 12% a year for 12 months is about ₹8,885 a month.", r"equated monthly instal+ments?|monthly instal+ments?"),
    Word("DSCR", "DSCR, here called cover, says how many times the free cash of a year can pay the loan instalments of a year. Example: ₹15 lakh of free cash and ₹10 lakh of instalments give a cover of 1.5.", r"debt service coverage ratio|cover(?:age)?(?: ratio)?|cover after the loan", "POL-DSCR-001"),
    Word("GSTIN", "The GSTIN is the GST number of a business. It has 15 characters: first the code of the state, then the PAN of the business. Made-up example: 29ABCDE1234F1Z5.", r"gst (?:number|no|in)"),
    Word("GST return", "A GST return tells the government how much a business sold and how much tax it owes. We compare these sales with the money in the bank account.", r"gst filing|gst"),
    Word("GSTR-3B", "GSTR-3B is the short GST return: the total sales and the tax of a month or a quarter.", r"gstr ?3b|3b"),
    Word("GSTR-1", "GSTR-1 is the GST return that lists the sales bills one by one.", r"gstr ?1"),
    Word("PAN", "The PAN is the tax number of a person or a business. It has 10 characters. Made-up example: ABCDE1234F.", r"pan (?:number|no|card)|permanent account number"),
    Word("KYC", "KYC means Know Your Customer: papers that show who the customer is. Here the name and the PAN must be the same in all papers.", r"know your customer|kyc record"),
    Word("Udyam", "Udyam is the government's registration for small businesses. The certificate shows the name, the kind of business and a number such as UDYAM-KA-00-0000000.", r"udyam (?:number|registration|certificate)|udhyam"),
    Word("MSME", "MSME means micro, small and medium enterprises. The government sorts them by what they invested and what they sell in a year.", r"msmes|small businesses|sme"),
    Word("CGTMSE", "CGTMSE is the Credit Guarantee Fund Trust for Micro and Small Enterprises. It promises the lender a part of the loss on a small business loan, so the business may not need to give property. The business still has to pay back the whole loan.", r"credit guarantee"),
    Word("Mudra loan", "A Mudra loan is a small business loan under a government scheme, given by banks and other lenders, mostly without property as security.", r"mudra|pmmy"),
    Word("cash credit", "Cash credit is a limit that a business can use when it needs money, often against its stock. It pays interest only on what it uses. Example: with a limit of ₹10 lakh and ₹4 lakh used, the interest is on ₹4 lakh.", r"cc limit|cc account|cc"),
    Word("overdraft", "An overdraft lets a business take out more than it has in its account, up to a limit. It pays interest only on what it uses.", r"od|od limit"),
    Word("term loan", "A term loan is one amount that is paid out once and paid back in instalments over a fixed time. Example: a loan for a machine over 36 months.", r"term loans"),
    Word("working capital", "Working capital is the money that a business needs for its daily work: stock, wages and bills, until its customers pay.", ""),
    Word("collateral", "Collateral is security: something of value, such as a house or a machine, that the lender may sell if the loan is not paid back.", r"security|securities"),
    Word("guarantor", "A guarantor is a person who promises to pay if the borrower does not.", r"guarantee|surety|personal guarantee"),
    Word("mortgage", "A mortgage gives the lender a right on land or a building until the loan is paid back. The owner keeps using it.", ""),
    Word("hypothecation", "Hypothecation gives the lender a right on goods or a machine, while the business keeps and uses them. Example: a delivery van that is bought with a loan.", ""),
    Word("moratorium", "A moratorium is a time at the start of a loan in which the EMI is not yet paid. The interest usually still runs, so the loan costs more in the end.", r"emi holiday|repayment holiday"),
    Word("tenure", "The tenure is the time in which a loan is paid back. A longer time makes the EMI smaller, but more interest is paid in all.", r"loan period|loan term"),
    Word("principal", "The principal is the loan itself, without the interest.", r"principal amount"),
    Word("reducing balance", "With a reducing balance, interest is paid only on the part of the loan that is still open. With a flat rate it is paid on the full loan until the end, so the same number costs more.", r"flat rate|flat interest|reducing rate"),
    Word("processing fee", "A processing fee is paid once for the work on a loan request. It is not a part of the EMI.", r"processing charges?"),
    Word("prepayment", "Prepayment means paying back a loan, or a part of it, before its time. Some lenders ask a fee for it.", r"foreclosure|pre ?closure"),
    Word("NPA", "NPA means non-performing asset. A loan becomes an NPA when interest or an instalment is unpaid for more than 90 days.", r"non performing assets?|npas"),
    Word("DPD", "DPD means days past due: how many days a payment is late. 30 DPD is one month late.", r"days past due|overdue"),
    Word("default", "A default means that a loan was not paid back as it was promised.", r"loan default"),
    Word("credit score", "A credit score tells how well loans were paid back before. The CIBIL score goes from 300 to 900, and higher is better.", r"cibil(?: score)?|bureau score", "POL-BUR-001"),
    Word("credit bureau report", "A credit bureau report lists the loans of a person or a business and shows if they were paid on time.", r"bureau report|credit report|credit bureau|cibil report"),
    Word("ITR", "The ITR is the income tax return: what a person or a business told the tax office about its income of a year.", r"income tax returns?"),
    Word("balance sheet", "A balance sheet shows on one day what a business owns and what it owes.", ""),
    Word("profit and loss", "A profit and loss statement shows the sales and the costs of a year, and what is left.", r"p and l|p&l|profit and loss (?:statement|account)"),
    Word("financial statements", "The financial statements are the balance sheet and the profit and loss of a year. We read the profit, the interest and the present loans from them.", r"financials"),
    Word("turnover", "Turnover is all the sales of a time, before any cost is taken off.", r"annual turnover|yearly sales"),
    Word("depreciation", "Depreciation is the value that a machine or a building loses in a year. It is a cost on paper: no money leaves the bank for it.", ""),
    Word("free cash", "Free cash is the money that is left in a year for paying loans: the profit, with depreciation and interest added back.", r"free cash flow|cash flow|cfads"),
    Word("bounced cheque", "A bounced cheque came back unpaid, mostly because there was not enough money in the account. Many of them are a warning.", r"cheque bounces?|bounced cheques|cheque return", "POL-BNC-001"),
    Word("NACH mandate", "A NACH mandate lets the lender take the EMI from the bank account by itself on a fixed day.", r"nach|mandate|ecs|e ?mandate"),
    Word("IFSC", "The IFSC is the code of one bank branch. It has 11 characters.", r"ifsc code"),
    Word("sanction letter", "A sanction letter tells the customer that the loan is approved, with the amount, the interest, the time and the conditions.", r"sanction|sanction letters"),
    Word("stock statement", "A stock statement lists the goods of a business and what its customers still owe. A lender often asks for it every month for a cash credit.", ""),
    Word("window dressing", "Window dressing means making the books look better on one day. Example: money comes in on the last day of a month and leaves again on the next.", ""),
    Word("related party", "A related party is a company or a person that belongs to the owner or the family. Trade with them says less about real sales.", r"related parties|sister concern"),
    Word("circular trading", "Circular trading means that money goes from one company through others and comes back to the first. The sales look bigger than they are.", r"money circle|round tripping"),
    Word("audit trail", "The audit trail is a list of what was done and by whom. Every decision is written to it. Every line is locked to the line before it, so a changed line is found.", r"hash chain|audit log"),
    Word("proprietorship", "A proprietorship is a business that belongs to one person. The person and the business are the same before the law, so the owner has to pay its debts.", r"proprietor|sole proprietorship"),
    Word("partnership", "A partnership is a business of two or more people who share the profit and the debts.", r"partnership firm"),
    Word("LLP", "An LLP is a limited liability partnership: the partners can usually lose only what they put in.", r"limited liability partnership"),
    Word("grade", "The grade says how risky a loan looks, from A (low risk) to E (high risk). It comes from the points of the score card. Example: more unpaid cheques mean fewer points and a worse grade.", r"risk grade|grades|credit grade"),
    Word("points", "The points come from the score card: each figure of the case, such as cover or credit score, earns some. All points together give the grade.", r"score ?card|risk points"),
    Word("blocked", "Blocked means that nobody can approve this loan now, not even an admin: a hard rule failed or a serious objection is open. The case page says which one, and what can be done.", r"blocked case|a blocked case"),
    Word("hard rule", "If a hard rule fails, nobody can approve the loan. Example: the loan is bigger than the rules allow.", r"hard rules"),
    Word("soft rule", "If a soft rule fails, the officer gets a warning and decides, with a reason.", r"soft rules"),
    Word("objection", "An objection is a reason against the loan that an agent found. A person has to answer it, or a new paper has to solve it, before the loan can be approved. Example: money that went in a circle.", r"objections|red flag"),
    Word("finding", "A finding is something unusual that the agents saw in the papers, with the rows that show it.", r"findings"),
    Word("evidence", "Evidence is the place a figure comes from: the paper, the page and the row. Press a figure to see it.", r"proof"),
    Word("agent", "An agent is a part of this app that does one job. Intake reads the papers, cash flow works out the money, fraud looks for tricks, and five more follow. No agent decides about a loan.", r"agents|an agent|the eight agents|eight agents"),
    Word("sent back", "Sent back means that an officer returned the case, mostly because a paper is missing or has to be replaced. With the new paper it is analysed again.", r"send back"),
    Word("practice ledger", "The practice ledger holds a draft entry for each approved loan. No money moves: a person in the bank has to do that somewhere else.", r"ledger|draft entry|draft sanction"),
    Word("lakh", "One lakh is 1,00,000. Ten lakh are 10,00,000, and a hundred lakh are one crore.", r"lakhs|lac"),
    Word("crore", "One crore is 1,00,00,000, a hundred lakh.", r"crores"),
)  # fmt: skip

PAGES: Final[Mapping[str, Page]] = {
    "desk": Page("Desk", "The Desk is your first page. On the left are the cases that wait for a decision, on the right what the agents found so far and how well they catch tricks.", "/desk", r"home|first page|my desk"),
    "cases": Page("Cases", "This is the list of all cases, with the amount, the grade and the state. Open one to read it, or press New case to start one.", "/cases", r"case list|all cases"),
    "new": Page("New case", "Here you start a case. Only the name of the business is needed; an e-mail address can be added. Next you upload the papers.", "/cases/new", r"create case"),
    "case": Page("case", "This is one case: at the top the state, the grade, the loan and the EMI. The tabs below hold the summary, the rules, the memo, the objections, the papers, the tools and the history. The box on the right is where a person decides.", "/cases", r"case page|one case"),
    "steps": Page("step by step", "This page shows what each of the eight agents did with this case: what it got, what it found and what it gave to the next one.", "/cases", r"steps"),
    "upload": Page("Upload documents", "Here you add the papers of a case, one PDF for each kind. Six are needed. When all are in, press Start analysis.", "/cases", r"upload"),
    "sanctions": Page("Sanctions", "This is the list of all approved loans, with who approved them and when. It is a practice ledger: each entry is a draft and no money moves.", "/sanctions", r"sanctions? (?:list|register)|register|ledger"),
    "audit": Page("Audit trail", "The audit trail shows who did what, and when. Every decision is written to it. Officers and admins can read it. Every line is locked to the line before it, and the admin can check the whole chain.", "/audit", r"audit|audit log"),
    "try": Page("Try to fool us", "Here you make papers with a trick in them, or bring your own PDF, and see if the agents catch it. Nothing here touches a real case.", "/try", r"fool us|try"),
    "engine": Page("How it works", "This page shows the eight agents, every lending rule with its reason, and the full score card.", "/engine", r"engine"),
    "compare": Page("Side by side", "This page puts two cases next to each other and marks the rows that differ. It does not say which one is better.", "/cases", r"compare"),
    "log": Page("Behind the screen", "This page shows the admin the real log lines of the last analysis: which agent wrote what, and when.", "/cases", r"log"),
}  # fmt: skip

BUTTONS: Final[tuple[Button, ...]] = (
    Button("Start analysis", "Start analysis lets the eight agents read the papers of the case. It works when the six needed papers are in, and usually takes about a minute.", "/cases", r"run analysis|start the analysis"),
    Button("Upload documents", "Upload documents opens the page where you add the papers of a case as PDF files.", "/cases", r"upload"),
    Button("Sign and approve", "Sign and approve stores your yes with your name, the time and your reason, puts your name on the memo, and writes a draft sanction record. It is off while a hard rule fails or an objection is open. It can't be undone.", "/desk", r"approve|approve loan"),
    Button("Reject", "Reject stores your no with your name, the time and your reason. It is final. After it you can tell the customer.", "/desk"),
    Button("Send back", "Send back returns the case, because a paper is missing or has to be replaced. After a new paper and a new analysis it comes back for a decision.", "/desk", r"sent back"),
    Button("Tell the customer", "The box Tell the customer holds a ready text in English, Telugu and Hindi. You can change every word. Nothing is sent before you say yes.", "/cases", r"send|send message"),
    Button("Copy the text", "Copy the text puts the message into the memory of your computer, so that you can paste it somewhere else.", ""),
    Button("Read aloud", "Read aloud speaks the main points of the case with the voice of this computer.", "/cases"),
    Button("See what each agent did", "It opens the step by step page: what each agent got, what it found, and its idea and real code.", "/cases", r"see what each agent did,? step by step|idea and code"),
    Button("Delete case", "Delete case removes a case that has no decision yet. The audit trail keeps a line about it.", "/cases", r"delete"),
    Button("Ask about this case", "Ask about this case opens Hetu, who explains this one case: why it is blocked, why the grade is what it is, and where each answer comes from.", "/cases", r"hetu"),
    Button("Compare with", "Compare with puts this case next to another one and marks what differs.", "/cases", r"compare|put another case beside it"),
    Button("Check now", "Check now reads every line of the audit trail and compares it with the line before it. If somebody changed one, it says which. Only the admin can press it.", "/audit", r"verify(?: the hash chain)?|chain check"),
    Button("Show me", "On the audit trail, Show me changes one line in a copy and shows that the check finds it. The real one is not touched.", "/audit", r"change it in a copy"),
    Button("Speak", "Speak lets you say your question instead of typing it. Before the microphone opens you read where the sound goes.", "", r"microphone|mic|voice"),
    Button("Dark", "Light and Dark at the top right change the colours of the screen.", "", r"light|theme"),
    Button("Sign out", "Sign out ends your work here. The next person has to sign in with their own name.", "", r"logout|log out"),
    Button("Summary", "The Summary tab shows the main points of the case: the proposed loan, the most important rules and what is worth a look.", "/cases"),
    Button("Rules", "The Rules tab lists every lending rule with the figure of this case, the limit, and passed or failed.", "/cases"),
    Button("Memo", "The Memo tab holds the written report about the case. Every sentence names its source.", "/cases"),
    Button("Objections", "The Objections tab lists the reasons against the loan. You answer the open ones here before you can approve.", "/cases"),
    Button("Tools", "The Tools tab holds the sliders for another amount, time or fall of sales, what would make this a yes, and what to ask the owner.", "/cases", r"sliders|slider"),
    Button("History", "The History tab shows how the state of the case changed, when, and by whom.", "/cases"),
)  # fmt: skip

# The first one is about papers: on the page of a case Hetu knows better which are missing.
_OFTEN: Final[tuple[tuple[str, str, str], ...]] = (
    (r"\b(?:which|what) (?:papers?|documents?|files?)\b.*\b(?:need\w*|required?|bring|upload)\b", "Six papers are needed: bank statement, GST return, financial statements, KYC record, Udyam certificate and loan application. A credit report can be added too. One PDF for each.", "/cases"),
    (r"\bwhat happens (?:next )?(?:after|when) (?:i|we)? ?(?:have )?(?:upload\w*|add\w*)\b", "After the upload each paper is read and shown as accepted or refused. When the six needed papers are in, press Start analysis. The eight agents work for about a minute, and then the case waits for a person to decide.", "/cases"),
    (r"\bwho can (?:read|see|open) (?:the )?audit\b", "Officers and admins can read the audit trail. Analysts can't. Only the admin can check the whole chain.", "/audit"),
    (r"\bwh(?:ich|at) tricks\b", "The page offers six tricks: money that goes in a circle, a friend who is paid and pays back, a smaller number for GST, another company's paper, a changed number in the bank statement, and a hidden sentence. You can also stay honest, or bring your own PDF.", "/try"),
)  # fmt: skip

# The app itself. Where the data goes must stay true: change it together with what the app sends.
_PERSON = r"(?:customers?|clients?|borrowers?|applicants?|owners?)"
_NET = r"(?:internet|wi-?fi|network|connection)"
_OWN_APP: Final[tuple[tuple[str, str, str], ...]] = (
    (rf"\b(?:how|where|can i)\b.*\b(?:send|write|e-?mail|mail|post)\b.*\b{_PERSON}\b(?!.*\b(?:missing|papers?|documents?|polite\w*|why)\b)", 'Open the case. After a decision, or when papers are missing, the box "Tell the customer" is on its page. Choose English, Telugu or Hindi, read the text and change what you like. Then press Send and "Yes, send it". Only an officer or an admin can send.', "/cases"),
    (r"^(?!.*\bwhat (?:is|does)\b).*\b(?:print\w*|pdf|paper copy|hard ?copy|on paper|download|save)\b.*\b(?:memo|report)\b|^(?!.*\bwhat (?:is|does)\b).*\b(?:memo|report)\b.*\b(?:print\w*|pdf|paper copy|hard ?copy|on paper|download|save)\b", 'Open the case, choose the Memo tab and press "Print or save as PDF". In the print window you choose your printer, or a PDF file.', "/cases"),
    (rf"^(?!.*\b{_PERSON}\b)(?=.*\b(?:polite\w*|nice\w*|kind|kindly|friendly|gentl\w+|respectful\w*)\b).*\b(?:reject\w*|refus\w*|declin\w*|turn\w* down|say(?:ing)? no)\b", 'Press Reject on the page of the case and write your reason: only your bank reads it. Then the box "Tell the customer" shows a ready and polite letter in English, Telugu and Hindi, with one honest reason. You can change every word, and nothing is sent before you say yes.', "/cases"),
    (rf"\b(?:data|information|details|papers|documents|files|anything|everything|cases?|questions?)\b.*\b(?:sen[dt]|go(?:es|ing)?|leav\w+|shar\w+|upload\w*|stor\w+|kept|stay\w*)\b.*\b(?:servers?|{_NET}|cloud|outside|online|(?:this|the|my|our) (?:computer|laptop|machine|bank|building)|third part\w+|another company)\b"
     rf"|\b(?:send|share|upload|store)\b.*\b(?:data|information|details|papers|documents|files|anything|cases?)\b.*\b(?:servers?|{_NET}|cloud|outside|online)\b"
     r"|\bwhere\b.*\b(?:data|information)\b.*\b(?:go(?:es)?|stored|kept|saved|sent)\b|\b(?:is|are|how)\b.*\b(?:data|information)\b.*\b(?:safe|private|secure|protected|secret)\b",
     "Your data stays on this computer: all checks and Hetu work here. An e-mail goes out only when an officer sends it. Only a general question to Sarathi can go to an online model, never one in which we recognise a customer, and the admin can switch it off. When you press Speak, the screen tells you first where the sound goes.", ""),
    (rf"\b(?:no|without|if|when|lose|lost)\b.*\b{_NET}\b|\b{_NET}\b.*\b(?:stops?|down|off|gone|goes|fails?|breaks?|slow|needed|necessary)\b|\b(?:works?|run|runs|use|need)\b.*\b(?:offline|{_NET})\b", "Your work goes on. The eight agents, all checks, Hetu and my own answers work without the internet. Only an e-mail to a customer and a wider answer from the online model need it. In some browsers Speak needs it too. If an e-mail did not go out, the screen says so.", ""),
    (r"^\W*who(?:'s| is| are| has| have)? ?(?:the )?(?:made|built|created|developed|designed|programmed|makers?|developers?|creators?|behind)(?: (?:of|by))?(?: (?:this|the|it|you|sarathi|hetu|saakshya))?(?: (?:app|website|site|software|system|program|tool|project))?\W*$|\bwh(?:ich|at) team\b.*\b(?:made|built|created|developed)\b", "Team Abhyudaya from B V Raju Institute of Technology made this app.", ""),
)  # fmt: skip

_STORE: Final = 'On the page of a case the box "Tell the customer" writes such a text for you, also in Telugu and Hindi.'  # fmt: skip
_POLITE: Final[tuple[tuple[str, str], ...]] = (
    (r"\b(?:missing|papers?|documents?|statement|certificate|upload|files?)\b", f'You can say: "Thank you for your papers. One of them is still missing. Could you please bring it or upload it this week? If you don\'t have it, please tell us why." {_STORE}'),
    (r"\b(?:can'?t|cannot|not|no|reject\w*|declin\w*|refus\w*|unable)\b.*\b(?:give|gave|get|loan|approv\w*|sanction\w*)\b|\b(?:reject\w*|declin\w*|refus\w*|say no|saying no)\b", f'You can say: "Thank you for your application. We can\'t give this loan now. The main reason is this: … You may apply again when it has changed." Give one honest reason, and don\'t explain how the checks work. {_STORE}'),
    (r"\b(?:wait\w*|delay\w*|more time|late|longer|patien\w*)\b", 'You can say: "Thank you for waiting. We are still reading your papers. You will hear from us by … . If something is missing, we will call you."'),
    (r"\b(?:meet\w*|visit\w*|call|come (?:to|in))\b", 'You can say: "We would like to talk with you about your application. Could you please come to the branch on … at … ? Please bring your papers with you."'),
)  # fmt: skip
_WORDING = re.compile(r"\b(?:polite\w*|kindly|nicely|friendly|word|wording|phrase|draft|message|letter|text|what (?:do|should|can) (?:i|we) say|how (?:do|can|should|to) (?:i |we )?(?:tell|say|ask|inform|write|explain)|help me (?:write|say|word))\b", re.I)  # fmt: skip
_TO_THEM = re.compile(r"\b(?:customers?|clients?|borrowers?|applicants?|owners?|him|her|them)\b", re.I)  # fmt: skip
_ONE_CASE = re.compile(r"\b(?:this|the) (?:customer|client|owner|applicant) now\b", re.I)

SARATHI: Final = "Sarathi means charioteer. In the Mahabharata, Krishna guides the chariot and Arjuna decides. Here I guide, and you decide."  # fmt: skip
HELLO: Final = "Hello. Ask me anything about your work: how this app works, what a word means, or how to say something to a customer. For example: which case is the riskiest?"  # fmt: skip
_FRIENDLY: Final[tuple[tuple[re.Pattern[str], str], ...]] = tuple(
    (re.compile(rf"^\W*(?:ok|okay|great|very good|good|nice|oh|well)?\W*(?:{p})(?:\W+(?:so much|very much|a lot|sarathi|sir|madam|all|there|everyone|again|for (?:the|your) help))*\W*$", re.I), text)
    for p, text in (
        (r"thank you|thanks|thankyou|thx|dhanyavaad|dhanyavad|dhanyavadalu|shukriya", "You are welcome. Ask me again whenever you like."),
        (r"hi|hello|hey|namaste|namaskaram|good (?:morning|afternoon|evening|day)|help|what can you do", HELLO),
        (r"bye|good ?bye|good night|see you", "Good bye. Your cases stay as they are until you come back."),
        (r"how are you", "I am fine, thank you. What can I help you with?"),
        (r"(?:who|what) (?:are you|is sarathi)|what does sarathi mean|(?:meaning of |why )?(?:the name )?sarathi(?: meaning)?|your name", f"I am Sarathi, your guide. {SARATHI}"),
        (r"(?:who|what) is hetu|what does hetu mean|hetu(?: meaning)?", 'Hetu means "the reason". Hetu explains one case: open the case and press "Ask about this case".'),
    )
)  # fmt: skip

_FRAME = (
    r"what (?:is|are|does|do|was)|whats|what's|explain|define|definition of|meaning of|the meaning of|full form of|tell me about"
    r"|tell me|describe|please|kindly|to me|exactly|in (?:easy|simple|plain|short|few|a few)(?: (?:words|terms|language|english))?"
    r"|with (?:an )?example|means?|meaning|full form|stands? for|stand for|called|the|a|an|ante|enti|anti|kya|hai|hota|matlab|ka|ki|in (?:lending|banking|a loan)|word"
)
_FRAMED = re.compile(rf"^\W*(?:(?:{_FRAME})\b\W*)+|\W*\b(?:{_FRAME})\W*$", re.I)
_DEFINES = re.compile(r"\b(?:means?|meaning|full form|explain|define|definition|stands? for|stand for|matlab|ante|difference|what (?:is|are) (?:a|an) )\b", re.I)  # fmt: skip
_ASKED = re.compile(rf"\b(?:{_FRAME})\b", re.I)
_BETWEEN = re.compile(r"\bdifference\b.*?\bbetween\b(.+?)\b(?:and|or|vs|versus)\b(.+)|^(.+?)\b(?:vs|versus)\b(.+)$", re.I)  # fmt: skip
_THIS_PAGE = re.compile(r"\b(?:this|the current|on the) (?:page|list|screen|tab)\b|\bwhat (?:am i seeing|do i see|can i do) (?:here|on)\b|\bwhat (?:is|can i do) (?:here|this)\W*$|\bwhat (?:am i seeing|do i see)\b", re.I)  # fmt: skip
_A_PAGE = re.compile(r"\b(?:page|screen|list|menu|section)\b", re.I)
_A_BUTTON = re.compile(r"\b(?:button|press\w*|click\w*|tab|box|what does .* do)\b", re.I)


def _is(name: str, also: str, text: str) -> bool:
    return bool(text) and re.fullmatch(rf"(?:{re.escape(name)}s?{'|' + also if also else ''})", text, re.I) is not None  # fmt: skip


def _bare(text: str) -> str:
    """The question without its frame: "what is the meaning of NPA?" is "NPA"."""
    before = None
    text = re.sub(r"\s+", " ", text.strip(" \t?!.,:;\"'"))
    while text != before:
        before = text
        text = _FRAMED.sub("", text).strip(" ?!.,:;\"'")
    return text


def _word(text: str) -> Word | None:
    return next((w for w in WORDS if _is(w.name, w.also, text)), None)


def friendly(question: str) -> str | None:
    return next((text for p, text in _FRIENDLY if p.match(question)), None)


def words_meant(question: str, *, in_a_case: bool) -> tuple[Word, ...]:
    """The words whose meaning is asked, and nothing else is. In a case "the EMI" is a figure of that case."""
    if (two := _BETWEEN.search(question)) is not None:
        a, b = (_word(_bare(x)) for x in two.groups() if x is not None)
        return (a, b) if a and b else ()
    if not _ASKED.search(question) or (in_a_case and not _DEFINES.search(question)):
        return ()
    found = _word(_bare(question))
    return (found,) if found else ()


def page_meant(question: str, page: str) -> Page | None:
    named = next((p for p in PAGES.values() if _A_PAGE.search(question) and re.search(rf"\b(?:{re.escape(p.name)}{'|' + p.also if p.also else ''}) (?:page|screen|list|menu|section)\b", question, re.I)), None)  # fmt: skip
    if named:
        return named
    return PAGES.get(page) if _THIS_PAGE.search(question) else None


def button_meant(question: str) -> Button | None:
    if not _A_BUTTON.search(question):
        return None
    hits = [(b, m) for b in BUTTONS if (m := re.search(rf"\b(?:{re.escape(b.name)}{'|' + b.also if b.also else ''})\b", question, re.I))]  # fmt: skip
    return max(
        hits, key=lambda h: (len(h[1][0]), h[0].name.lower() == h[1][0].lower()), default=(None,)
    )[0]


def asked_often(question: str, *, in_a_case: bool) -> tuple[str, str] | None:
    return next(
        ((text, link) for p, text, link in _OFTEN[in_a_case:] if re.search(p, question, re.I)), None
    )


def about_this_app(question: str) -> tuple[str, str] | None:
    """Letters, printing, a polite no, where the data goes, no internet, who made it."""
    return next(((text, link) for p, text, link in _OWN_APP if re.search(p, question, re.I)), None)


def polite_text(question: str) -> str | None:
    if not _WORDING.search(question) or not _TO_THEM.search(question) or _ONE_CASE.search(question):
        return None
    return next((text for p, text in _POLITE if re.search(p, question, re.I)), None)


__all__ = ["BUTTONS", "HELLO", "PAGES", "SARATHI", "WORDS", "Word", "about_this_app", "asked_often", "button_meant", "friendly", "page_meant", "polite_text", "words_meant"]  # fmt: skip
