# Usability test results

Three participants (students, anonymised as P1-P3) did the six tasks of the [test plan](test-plan.md) on the
running system with the synthetic sample documents. Notes and audio recordings were taken during the sessions.

## Participants and SUS scores

| Participant | Background | SUS score |
|---|---|---|
| P1 | business student, not technical | 77.5 |
| P2 | engineering student | 80.0 |
| P3 | IT student | 70.0 |
| **Mean** | | **75.8** |

A SUS score of 68 is about average, so the system was rated above average. The scores were calculated with
the standard SUS formula: (answer - 1) for the odd questions, (5 - answer) for the even questions, sum x 2.5.

| Question | P1 | P2 | P3 |
|---|---|---|---|
| Q1 I would like to use this system frequently | 4 | 5 | 4 |
| Q2 unnecessarily complex | 2 | 1 | 3 |
| Q3 easy to use | 4 | 5 | 4 |
| Q4 need the support of a technical person | 2 | 2 | 2 |
| Q5 functions well integrated | 4 | 4 | 4 |
| Q6 too much inconsistency | 2 | 2 | 3 |
| Q7 most people would learn it quickly | 5 | 4 | 4 |
| Q8 very cumbersome to use | 2 | 4 | 2 |
| Q9 felt very confident | 4 | 5 | 5 |
| Q10 needed to learn a lot first | 2 | 2 | 3 |

## Tasks

| Task | P1 | P2 | P3 |
|---|---|---|---|
| T1 register and start an application | alone (2 min) | alone | alone |
| T2 upload four documents and submit | alone (4 min), checked the document categories | alone | with help |
| T3 find the applications with AI problems | alone (1 min) | alone | with help |
| T4 explain why the AI flagged the application and which rule | **with help (3 min)** | **with help**, then understood the reason and the rule | alone |
| T5 accept although the AI rejected | alone (2 min) | alone | alone |
| T6 find the active prompt version | alone (1 min) | alone, after looking through the admin dashboard | not noted |

Times were only noted for P1.

## Open questions

| | P1 | P2 | P3 |
|---|---|---|---|
| Easiest | creating an account and uploading documents | navigating the reviewer dashboard | reviewing AI-flagged applications |
| Most difficult | understanding why the AI flagged the certificate | understanding the relationship between the AI result and the rules | finding the verification prompt version |
| Trust the AI? | partially; would prefer clearer explanations for flagged documents | yes, if the system gives transparent explanations | yes, if the verification is consistent and auditable |

## Findings and changes

1. **The reason for a flag was not clear enough** (P1 and P2 needed help in T4 and named it the most difficult
   part; all three made their trust depend on clear explanations). The reason was shown in a list together with
   all passed checks, with technical check names ("compliance"), and the rule text was only visible as a
   tooltip.
   **Change:** flagged documents now start with a box "Why this document was flagged" that lists only the
   problems in plain words (for example "Admission rules - problem: IELTS score 6.0 is below the minimum of
   6.5") and quotes the rule from the knowledge base directly below. Passed checks are folded away. Check names
   are shown in plain language everywhere.
2. **Finding the prompt version was hard** for P3 and took P2 some searching. This is an admin task that is
   rarely needed, so it was not changed in this project; a possible improvement is to show the active prompt
   versions on the admin overview.
3. **P3 needed help with uploading (T2) and finding the flagged applications (T3).** The exact problem was not
   noted, so no change was made for this; it should be looked at in a further test.
4. P2 rated the system as rather cumbersome (Q8 = 4) while rating ease of use high. Three participants are too
   few to find out why; a larger test would be needed.
