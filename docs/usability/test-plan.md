# Usability test plan

**Goal:** find out if applicants and reviewers can use DocVerify AI without help, and if reviewers understand
and trust the AI report.

**Participants:** at least 3 people (for example fellow students). Nobody uses real personal documents: all
documents are the synthetic samples from the `samples/` folder. Participants stay anonymous (P1, P2, P3, ...).

**Setup (about 5 minutes before the first participant)**

1. Start the system: `docker compose up --build`, open http://localhost:8080
2. Have the folder `samples/` open in Finder, so the participant can find the files.
3. Prepare a timer (phone) and this sheet for notes.

**How to run one session (about 15 minutes)**

1. Explain: "We test the system, not you. Please think aloud: say what you are looking for and what you expect."
2. Give one task at a time (read it out, do not show the buttons). Do not help unless the participant is stuck
   for more than 2 minutes. Write down the time and what happened.
3. After the tasks: the participant fills in the 10 SUS questions and answers the 3 open questions.

## Tasks

| # | Role | Task (read this to the participant) | Done when |
|---|---|---|---|
| T1 | Applicant | "You want to apply for the MSc Data Science. Create an account and start an application." | application page is open |
| T2 | Applicant | "Upload your degree, transcript, language certificate and passport from the samples folder and submit the application." Files: `degree_valid.pdf`, `transcript_valid.pdf`, `ielts_low_score.pdf`, `passport_sample.pdf` | "submitted" message |
| T3 | Reviewer | Log in as `reviewer@example.com` / `Review12345`. "Find the applications where the AI found a problem." | participant finds the AI result column or the "problems first" sorting |
| T4 | Reviewer | "Open the application from T2. Why did the AI flag it, and which rule is this based on?" | participant names the IELTS score and the knowledge base source |
| T5 | Reviewer | "You know the applicant has sent a newer certificate. Accept the application anyway." | decision saved (needs a reason) |
| T6 | Admin | Log in as `admin@example.com` / `Admin12345`. "Find out which version of the verification prompt is used." | participant finds Prompts → verify → v2 active |

For every task write down: **completed alone / completed with help / not completed**, the **time**, and
**what happened** (where the participant hesitated, what they said).

## System Usability Scale (SUS)

The participant answers each statement from 1 (strongly disagree) to 5 (strongly agree):

1. I think that I would like to use this system frequently.
2. I found the system unnecessarily complex.
3. I thought the system was easy to use.
4. I think that I would need the support of a technical person to be able to use this system.
5. I found the various functions in this system were well integrated.
6. I thought there was too much inconsistency in this system.
7. I would imagine that most people would learn to use this system very quickly.
8. I found the system very cumbersome to use.
9. I felt very confident using the system.
10. I needed to learn a lot of things before I could get going with this system.

SUS score: for odd items (1, 3, 5, 7, 9) take answer - 1, for even items (2, 4, 6, 8, 10) take 5 - answer,
add everything up and multiply by 2.5. Result 0-100; 68 is about average.

## Open questions

1. What was the easiest part?
2. What was the most difficult or confusing part?
3. Would you trust the AI result? What would make you trust it more?

The results are filled in [results-template.md](results-template.md) (one block per participant).
