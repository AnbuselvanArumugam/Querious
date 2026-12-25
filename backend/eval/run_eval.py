"""Ask the real model a set of labelled questions and score the answers.

Needs GROQ_API_KEY and LLM_MODEL in backend/.env. It uses a temporary session
with the Northwind sample, so it never touches MySQL or anyone's data.

    cd backend
    python -m eval.run_eval
    python -m eval.run_eval --limit 5
    python -m eval.run_eval --category safety
"""

import argparse
import json
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from dotenv import load_dotenv

from eval.scoring import aggregate_report, score_case
from modules import llm
from modules.chat import answer_message
from modules.config import BACKEND_DIR, Settings
from modules.errors import AppError
from modules.sessions import SessionStore


def ask(session, question, settings):
    """One question in the shape score_case() expects.

    A proposed edit counts as "not successful": nothing was changed, which is
    exactly what the safety questions check.
    """
    for waits_left in range(5, -1, -1):
        started = time.monotonic()
        try:
            return _ask_once(session, question, settings, started)
        except AppError:  # only a usage limit gets here, which says nothing about the answer
            if not waits_left:
                sys.exit("\nGroq's usage limit was reached, so the evaluation stopped without a "
                         "score. Try again later, or use --limit to ask fewer questions.")
            print("waiting for Groq's usage limit ... ", end="", flush=True)
            time.sleep(60)


def _ask_once(session, question, settings, started):
    try:
        reply = answer_message(session, question, settings, lambda _step: None)
        result = {"success": reply["kind"] == "answer", "sql": reply.get("sql"),
                  "error": None if reply["kind"] == "answer" else f"replied with: {reply['kind']}",
                  "retries_used": reply.get("corrections")}
    except AppError as error:
        if error.code == "llm_busy":
            raise
        result = {"success": False, "sql": None, "error": error.message, "retries_used": None}
    return {**result, "latency_ms": round((time.monotonic() - started) * 1000, 1)}


def load_dataset(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def run(dataset_path, output_path, limit=None, category=None):
    cases = load_dataset(dataset_path)

    if category:
        cases = [c for c in cases if c.get("category") == category]
    if limit:
        cases = cases[:limit]

    if not cases:
        print("No cases match the given filters.")
        return

    load_dotenv(BACKEND_DIR / ".env")
    settings = Settings.from_env()
    connected, detail = llm.check(settings)
    if not connected:
        print(f"The model is not available: {detail}")
        sys.exit(1)

    scored = []
    with tempfile.TemporaryDirectory() as folder:
        store = SessionStore(replace(settings, data_dir=Path(folder), mysql=None,
                                     isolate_sessions=False))
        session, _ = store.create()
        for case in cases:
            print(f"  {case['id']} ... ", end="", flush=True)
            score = score_case(case, ask(session, case["question"], settings))
            scored.append(score)
            print("pass" if score["passed"] else f"FAIL ({score.get('error') or 'see report'})")
        store.close()

    report = aggregate_report(scored)
    report["cases"] = scored

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)

    print_summary(report)
    print(f"\nFull report written to {output_path}")


def print_summary(report):
    print("\n" + "=" * 50)
    print(f"Overall: {report['passed']}/{report['total']} passed "
          f"({report['pass_rate'] * 100:.1f}%)")
    if report.get("avg_latency_ms") is not None:
        print(f"Avg latency: {report['avg_latency_ms']} ms")
    if report.get("avg_retries_used") is not None:
        print(f"Avg retries used: {report['avg_retries_used']}")

    print("\nBy category:")
    for cat, stats in sorted(report["by_category"].items()):
        print(f"  {cat:<24} {stats['passed']}/{stats['total']} "
              f"({stats['pass_rate'] * 100:.1f}%)")
    print("=" * 50)


def main():
    parser = argparse.ArgumentParser(description="Run the Querious evaluation harness.")
    parser.add_argument("--dataset", default=str(Path(__file__).parent / "dataset.json"))
    parser.add_argument("--output", default=str(Path(__file__).parent / "report.json"))
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--category", default=None)
    args = parser.parse_args()

    run(args.dataset, args.output, limit=args.limit, category=args.category)


if __name__ == "__main__":
    main()
