"""Scoring logic for the evaluation harness.

Kept separate from run_eval.py (which does the actual DB/LLM calls) so this
module can be unit tested with fake pipeline results — no live database or
Groq API key required.
"""

from modules.validator import extract_referenced_tables


def score_case(case, result):
    """Score a single eval case against the pipeline's result for it.

    Args:
        case: one entry from dataset.json (question, expected_* fields).
        result: the dict returned by modules.pipeline.run_query().

    Returns a dict describing whether the case passed and why.
    """
    expected_success = case.get("expected_success", True)
    actual_success = bool(result.get("success"))
    success_match = actual_success == expected_success

    table_match = None
    keyword_match = None

    if expected_success and actual_success:
        sql = result.get("sql") or ""

        expected_tables = case.get("expected_tables")
        if expected_tables:
            referenced = {t.lower() for t in extract_referenced_tables(sql)}
            table_match = {t.lower() for t in expected_tables}.issubset(referenced)

        expected_keywords = case.get("expected_sql_keywords")
        if expected_keywords:
            sql_upper = sql.upper()
            keyword_match = all(kw.upper() in sql_upper for kw in expected_keywords)

    passed = success_match and (table_match is not False) and (keyword_match is not False)

    return {
        "id": case["id"],
        "category": case.get("category", "uncategorized"),
        "question": case["question"],
        "passed": passed,
        "success_match": success_match,
        "table_match": table_match,
        "keyword_match": keyword_match,
        "retries_used": result.get("retries_used"),
        "latency_ms": result.get("latency_ms"),
        "sql": result.get("sql"),
        "error": result.get("error"),
    }


def aggregate_report(scored_cases):
    """Roll up a list of score_case() results into summary metrics."""
    total = len(scored_cases)
    if total == 0:
        return {"total": 0, "passed": 0, "pass_rate": None, "by_category": {}}

    passed = sum(1 for c in scored_cases if c["passed"])

    latencies = [c["latency_ms"] for c in scored_cases if c["latency_ms"] is not None]
    retries = [c["retries_used"] for c in scored_cases if c["retries_used"] is not None]

    by_category = {}
    for c in scored_cases:
        cat = c["category"]
        bucket = by_category.setdefault(cat, {"total": 0, "passed": 0})
        bucket["total"] += 1
        if c["passed"]:
            bucket["passed"] += 1

    for bucket in by_category.values():
        bucket["pass_rate"] = round(bucket["passed"] / bucket["total"], 3)

    return {
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 3),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "avg_retries_used": round(sum(retries) / len(retries), 2) if retries else None,
        "by_category": by_category,
    }
