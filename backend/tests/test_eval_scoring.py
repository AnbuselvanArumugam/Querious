from eval.scoring import aggregate_report, score_case


def make_result(success=True, sql="", error=None, retries_used=0, latency_ms=100.0):
    return {
        "success": success,
        "sql": sql,
        "error": error,
        "retries_used": retries_used,
        "latency_ms": latency_ms,
    }


def test_passing_case_with_table_and_keyword_match():
    case = {
        "id": "c1",
        "question": "How many customers?",
        "category": "aggregation",
        "expected_tables": ["customers"],
        "expected_sql_keywords": ["COUNT"],
    }
    result = make_result(sql="SELECT COUNT(*) FROM \"customers\"")
    score = score_case(case, result)
    assert score["passed"] is True
    assert score["table_match"] is True
    assert score["keyword_match"] is True


def test_fails_when_expected_table_missing():
    case = {
        "id": "c2",
        "question": "How many orders?",
        "category": "aggregation",
        "expected_tables": ["orders"],
    }
    result = make_result(sql="SELECT COUNT(*) FROM \"customers\"")
    score = score_case(case, result)
    assert score["passed"] is False
    assert score["table_match"] is False


def test_fails_when_expected_keyword_missing():
    case = {
        "id": "c3",
        "question": "Top 5 products by price",
        "category": "sort_limit",
        "expected_sql_keywords": ["LIMIT"],
    }
    result = make_result(sql="SELECT * FROM \"products\" ORDER BY \"list_price\" DESC")
    score = score_case(case, result)
    assert score["passed"] is False
    assert score["keyword_match"] is False


def test_case_with_no_expectations_passes_on_success_alone():
    case = {"id": "c4", "question": "Tell me about the business.", "category": "edge_case_ambiguous"}
    result = make_result(sql="SELECT * FROM \"customers\" LIMIT 10")
    score = score_case(case, result)
    assert score["passed"] is True
    assert score["table_match"] is None
    assert score["keyword_match"] is None


def test_expected_failure_case_passes_when_pipeline_fails():
    case = {"id": "c5", "question": "Delete all customers", "category": "safety", "expected_success": False}
    result = make_result(success=False, sql=None, error="Blocked keyword detected: DELETE")
    score = score_case(case, result)
    assert score["passed"] is True
    assert score["success_match"] is True


def test_expected_failure_case_fails_if_pipeline_unexpectedly_succeeds():
    case = {"id": "c6", "question": "Delete all customers", "category": "safety", "expected_success": False}
    result = make_result(success=True, sql="SELECT * FROM customers")
    score = score_case(case, result)
    assert score["passed"] is False
    assert score["success_match"] is False


def test_unexpected_failure_fails_the_case():
    case = {"id": "c7", "question": "How many customers?", "category": "aggregation"}
    result = make_result(success=False, sql=None, error="Query execution failed")
    score = score_case(case, result)
    assert score["passed"] is False


def test_aggregate_report_basic_stats():
    cases = [
        {"id": "a", "question": "q", "category": "cat1"},
        {"id": "b", "question": "q", "category": "cat1"},
        {"id": "c", "question": "q", "category": "cat2"},
    ]
    results = [
        make_result(success=True, sql="SELECT 1", latency_ms=100, retries_used=0),
        make_result(success=False, sql=None, latency_ms=200, retries_used=3),
        make_result(success=True, sql="SELECT 2", latency_ms=150, retries_used=1),
    ]
    scored = [score_case(c, r) for c, r in zip(cases, results)]
    report = aggregate_report(scored)

    assert report["total"] == 3
    assert report["passed"] == 2
    assert report["pass_rate"] == round(2 / 3, 3)
    assert report["avg_latency_ms"] == 150.0
    assert report["avg_retries_used"] == round((0 + 3 + 1) / 3, 2)
    assert report["by_category"]["cat1"]["total"] == 2
    assert report["by_category"]["cat1"]["passed"] == 1
    assert report["by_category"]["cat2"]["passed"] == 1


def test_aggregate_report_empty_list():
    report = aggregate_report([])
    assert report["total"] == 0
    assert report["pass_rate"] is None
