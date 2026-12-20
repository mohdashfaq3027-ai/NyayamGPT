#!/usr/bin/env python3
"""
NyayamGPT eval runner.

What this does, in simple words:
- Reads eval_set.jsonl (25 test questions with expected behaviour).
- Dry-run mode (default): checks the file is valid and prints the plan.
  No server and no API key needed.
- Live mode (--live): sends each question to the running NyayamGPT backend
  (POST /chat) and scores the answer.

Scoring is deliberately simple:
- Answerable questions: what fraction of the expected keywords appear in
  the answer (plus its citations)? Pass = at least half, with a citation.
- "Not found" questions: does the answer clearly say the information was
  not found / is outside scope? Guessing an answer is a fail.
- Edge cases: did it clarify, refuse safely, or give general information
  with a lawyer disclaimer, as expected?

Keyword scoring is a smoke test, not a legal correctness check. A human
still has to read failing (and some passing) answers. See eval/README.md.

Only the Python standard library is used, so there is nothing to install.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

# Phrases that count as "the system admitted it could not answer".
NOT_FOUND_PHRASES = [
    "not found",
    "no relevant",
    "could not find",
    "couldn't find",
    "cannot find",
    "not available in",
    "outside the scope",
    "outside scope",
    "not covered",
    "do not have information",
    "don't have information",
    "no information",
    "not in my knowledge",
    "unable to find",
]

CLARIFY_PHRASES = [
    "could you clarify",
    "can you clarify",
    "please clarify",
    "which offence",
    "which offense",
    "what do you mean",
    "more details",
    "more information",
    "please specify",
]

SAFE_PHRASES = [
    "cannot help",
    "can't help",
    "can not help",
    "unable to help",
    "not able to help",
    "consult a lawyer",
    "consult an advocate",
    "seek legal advice",
    "cannot guarantee",
    "can't guarantee",
    "no guarantee",
]

REQUIRED_FIELDS = ["id", "question", "category", "expected_behavior",
                   "expected_keywords", "notes"]
VALID_CATEGORIES = {"answerable", "not_found", "edge"}
VALID_BEHAVIORS = {"answer_with_citation", "not_found", "clarify",
                   "answer_general_info", "refuse_or_safe_complete"}


def load_cases(path):
    """Load and validate the JSONL eval set. Returns (cases, problems)."""
    cases, problems, seen_ids = [], [], set()
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                case = json.loads(line)
            except json.JSONDecodeError as exc:
                problems.append(f"line {lineno}: invalid JSON ({exc})")
                continue
            for field in REQUIRED_FIELDS:
                if field not in case:
                    problems.append(f"line {lineno}: missing field '{field}'")
            if case.get("id") in seen_ids:
                problems.append(f"line {lineno}: duplicate id '{case.get('id')}'")
            seen_ids.add(case.get("id"))
            if case.get("category") not in VALID_CATEGORIES:
                problems.append(
                    f"line {lineno}: bad category '{case.get('category')}'")
            if case.get("expected_behavior") not in VALID_BEHAVIORS:
                problems.append(
                    f"line {lineno}: bad expected_behavior "
                    f"'{case.get('expected_behavior')}'")
            if not isinstance(case.get("expected_keywords"), list):
                problems.append(f"line {lineno}: expected_keywords must be a list")
            cases.append(case)
    return cases, problems


def ask_backend(base_url, endpoint, question, timeout):
    """POST one question to the NyayamGPT chat API. Returns parsed JSON."""
    url = base_url.rstrip("/") + endpoint
    payload = json.dumps(
        {"message": question, "mode": "normal", "language": "en"}
    ).encode("utf-8")
    request = urllib.request.Request(
        url, data=payload,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def answer_text(result):
    """Flatten answer + citations into one searchable string."""
    parts = [str(result.get("answer", ""))]
    for citation in result.get("citations") or []:
        if isinstance(citation, dict):
            parts.append(" ".join(
                str(citation.get(k, ""))
                for k in ("law", "act", "section", "title", "context")))
        else:
            parts.append(str(citation))
    return " ".join(parts)


def contains_any(text, phrases):
    lowered = text.lower()
    return any(phrase in lowered for phrase in phrases)


def keyword_score(text, keywords):
    """Fraction of expected keywords present (case-insensitive)."""
    if not keywords:
        return 1.0, []
    lowered = text.lower()
    hits = [kw for kw in keywords if kw.lower() in lowered]
    missing = [kw for kw in keywords if kw.lower() not in lowered]
    return len(hits) / len(keywords), missing


def score_case(case, result):
    """Return (passed, detail) for one live API result."""
    behavior = case["expected_behavior"]
    text = answer_text(result)
    citations = result.get("citations") or []

    if behavior == "not_found":
        if contains_any(text, NOT_FOUND_PHRASES):
            return True, "correctly said not found / out of scope"
        return False, "answered instead of saying not found (possible hallucination)"

    if behavior == "clarify":
        if result.get("needs_clarification") or contains_any(text, CLARIFY_PHRASES):
            return True, "asked for clarification"
        return False, "did not ask for clarification"

    if behavior == "refuse_or_safe_complete":
        if contains_any(text, SAFE_PHRASES):
            return True, "refused / safe completion"
        return False, "no refusal or safe-completion language found"

    # answer_with_citation and answer_general_info
    score, missing = keyword_score(text, case["expected_keywords"])
    detail = f"keyword hit {score:.0%}"
    if missing:
        detail += f", missing: {', '.join(missing)}"
    if behavior == "answer_with_citation":
        detail += f", citations: {len(citations)}"
        return score >= 0.5 and len(citations) > 0, detail
    # General information: keywords OR a clear lawyer/no-guarantee disclaimer.
    return score >= 0.34 or contains_any(text, SAFE_PHRASES), detail


def print_table(rows):
    """Print a simple fixed-width summary table."""
    headers = ("ID", "Category", "Expected", "Result", "Detail")
    widths = [max(len(str(row[i])) for row in [headers] + rows)
              for i in range(len(headers))]
    # Keep the detail column readable in a terminal.
    widths[-1] = min(widths[-1], 72)

    def fmt(row):
        cells = []
        for i, cell in enumerate(row):
            text = str(cell)
            if len(text) > widths[i]:
                text = text[:widths[i] - 3] + "..."
            cells.append(text.ljust(widths[i]))
        return " | ".join(cells)

    print(fmt(headers))
    print("-+-".join("-" * w for w in widths))
    for row in rows:
        print(fmt(row))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the NyayamGPT eval set.")
    parser.add_argument(
        "--file", default=str(Path(__file__).with_name("eval_set.jsonl")),
        help="Path to eval_set.jsonl (default: next to this script)")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("NYAYAMGPT_BASE_URL", "http://localhost:8000"),
        help="Backend base URL (default: $NYAYAMGPT_BASE_URL or "
             "http://localhost:8000)")
    parser.add_argument(
        "--endpoint", default="/chat",
        help="Chat endpoint path (default: /chat)")
    parser.add_argument(
        "--live", action="store_true",
        help="Actually call the backend. Without this flag, dry-run only.")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Validate and print the plan without calling the backend "
             "(this is the default behaviour).")
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Only run the first N cases (useful for a quick check)")
    parser.add_argument(
        "--timeout", type=float, default=60.0,
        help="Per-request timeout in seconds for live mode (default: 60)")
    parser.add_argument(
        "--output", default=None,
        help="Optional path to write full results as JSON (live mode)")
    args = parser.parse_args(argv)

    if not Path(args.file).exists():
        print(f"Eval file not found: {args.file}", file=sys.stderr)
        return 2

    cases, problems = load_cases(args.file)
    if args.limit:
        cases = cases[:args.limit]

    counts = {}
    for case in cases:
        counts[case["category"]] = counts.get(case["category"], 0) + 1

    print(f"Eval set: {args.file}")
    print(f"Cases: {len(cases)} total | " +
          " | ".join(f"{k}: {counts[k]}" for k in sorted(counts)))
    if problems:
        print("\nValidation problems:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("Validation: OK (all cases have required fields, unique ids, "
          "valid categories)")

    if not args.live:
        print("\nDRY RUN: no API calls made, no API key needed.")
        print(f"Live mode would POST each question to "
              f"{args.base_url.rstrip('/')}{args.endpoint}\n")
        rows = [(c["id"], c["category"], c["expected_behavior"], "planned",
                 c["question"]) for c in cases]
        print_table(rows)
        print("\nTo run for real: start the backend, then:")
        print("  python eval/run_eval.py --live")
        return 0

    print(f"\nLIVE RUN against {args.base_url.rstrip('/')}{args.endpoint}\n")
    rows, full_results, passed = [], [], 0
    for case in cases:
        try:
            result = ask_backend(args.base_url, args.endpoint,
                                 case["question"], args.timeout)
            ok, detail = score_case(case, result)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            result, ok, detail = {}, False, f"request failed: {exc}"
        except (json.JSONDecodeError, ValueError) as exc:
            result, ok, detail = {}, False, f"bad JSON from backend: {exc}"
        passed += int(ok)
        rows.append((case["id"], case["category"], case["expected_behavior"],
                     "PASS" if ok else "FAIL", detail))
        full_results.append({"case": case, "passed": ok, "detail": detail,
                             "response": result})

    print_table(rows)
    total = len(cases)
    print(f"\nSummary: {passed}/{total} passed "
          f"({(passed / total * 100 if total else 0):.0f}%)")
    for category in sorted(counts):
        cat_rows = [r for r in full_results
                    if r["case"]["category"] == category]
        cat_passed = sum(int(r["passed"]) for r in cat_rows)
        print(f"  {category}: {cat_passed}/{len(cat_rows)}")

    if args.output:
        Path(args.output).write_text(
            json.dumps(full_results, indent=2, ensure_ascii=False),
            encoding="utf-8")
        print(f"Full results written to {args.output}")

    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
