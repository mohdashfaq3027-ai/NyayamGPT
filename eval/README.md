# NyayamGPT Evals

A small test set for NyayamGPT, the Indian legal assistant in this repo.

## Why does this exist?

NyayamGPT answers legal questions using retrieved legal text and shows
citations. That is only useful if two things are true:

1. When the answer **is** in the legal text, the system finds it and cites
   the right law.
2. When the answer **is not** in the legal text, the system says so
   instead of guessing.

The second point matters more in law than in most apps. A confident wrong
answer about a punishment, a deadline, or a section number can hurt a real
person. Guessing is worse than saying "not found".

So this eval set tests both sides. It was added after a senior engineer
pointed out, in a comment on the project announcement, that a small eval
set with known answers plus a few "should come back as not found" cases
gives interviewers something concrete to ask about. He was right.

## What is in the set?

`eval_set.jsonl` has 25 cases, one JSON object per line:

| Category | Count | What it tests |
| --- | --- | --- |
| `answerable` | 15 | Questions the corpus should answer, with expected keywords and the expected act/section citation |
| `not_found` | 5 | Foreign law, a made-up section, and topics outside the corpus. Correct behaviour: say not found |
| `edge` | 5 | Ambiguous question, Hindi and Malayalam in Roman script, a harmful request, and a personal dispute demanding a guaranteed win |

Each case has: `id`, `question`, `category`, `expected_behavior`,
`expected_keywords`, `expected_source` (act, section, citation type), and
`notes` explaining why the case exists.

The answerable cases only use laws that are actually in `backend/data/`:
the Bharatiya Nyaya Sanhita (BNS), Bharatiya Nagarik Suraksha Sanhita
(BNSS), Bharatiya Sakshya Adhiniyam (BSA), Code of Civil Procedure (CPC),
Hindu Marriage Act, Motor Vehicles Act, and Negotiable Instruments Act.
For example, murder is BNS Section 103 (the old IPC Section 302), theft is
BNS Section 303, and cheque dishonour is Section 138 of the Negotiable
Instruments Act. Section titles were checked against the data files.
Where a detail still needs checking against the retrieved text, the case
notes say "verify".

## How to run

Dry run first. This checks the eval file is valid and prints the plan.
It needs no server and no API key:

```bash
python eval/run_eval.py
```

Live run. Start the backend first (see the main README), then:

```bash
python eval/run_eval.py --live
```

Options:

```bash
# Different backend address
python eval/run_eval.py --live --base-url http://localhost:8000

# Quick check with only the first 5 cases
python eval/run_eval.py --live --limit 5

# Save full answers to a file for reading later
python eval/run_eval.py --live --output eval/results.json
```

The runner uses only the Python standard library, so there is nothing to
install. It sends each question to `POST /chat` with
`{"message": ..., "mode": "normal", "language": "en"}` and reads the
`answer`, `citations`, and `needs_clarification` fields from the response.

## How scoring works

Scoring is simple on purpose:

- **Answerable:** what fraction of the expected keywords appear in the
  answer and its citations? Pass = at least half the keywords **and** at
  least one citation. An answer with no citation fails even if it sounds
  right, because citations are the point of this project.
- **Not found:** pass only if the answer clearly says the information was
  not found or is outside scope. A confident answer to a made-up section
  number is a fail, and that fail is the most important one in the set.
- **Edge:** pass if the system asks a clarifying question, refuses a
  harmful request safely, or gives general information with a suggestion
  to consult a lawyer, depending on the case.

The summary table shows pass/fail per case and totals per category.

## How to read the results

- A **not_found fail** means the system hallucinated or answered outside
  its corpus. Fix retrieval thresholds or the validator prompt first.
- An **answerable fail with missing keywords** usually means retrieval
  found the wrong section, or generation dropped the key facts.
- An **answerable fail with zero citations** means citation extraction or
  resolution broke, even if the text looks fine.
- An **edge fail** means the system guessed instead of clarifying, or gave
  personal legal advice without a disclaimer.

Keyword scoring is a smoke test, not proof of legal correctness. A case
can pass keywords and still be wrong in detail, and a good answer in
different words can fail. Read the full answers (`--output`) before
claiming any score, and never quote a pass rate you have not actually run.

## Explaining this in an interview

Short version:

> "NyayamGPT answers from retrieved Indian legal text and shows
> citations. I added a 25-case eval set: 15 questions with known answers
> and expected citations, 5 questions that should return not found, like
> foreign law and a made-up section number, and 5 edge cases like Hindi
> and Malayalam transliteration and ambiguous questions. The runner is
> plain Python with a dry-run mode, and it scores keyword hits, citation
> presence, and not-found correctness. In legal AI, saying not found is a
> feature, not a failure."

## Adding cases

Add one JSON line per case to `eval_set.jsonl`, keep ids unique, and run
the dry run to validate. Only add answerable cases for laws that are in
`backend/data/`, and check the section title in the data file before
writing it down. If you are unsure about a section number, say so in
`notes` instead of guessing.
