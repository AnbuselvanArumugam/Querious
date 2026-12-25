import pytest

from modules.agents.insights import figures_are_supported
from modules.visualizer import choose_chart


def columns(*specs):
    return [dict(zip(("name", "type"), s.split(":"), strict=True)) for s in specs]


@pytest.mark.parametrize("cols, rows, kind, x, y", [
    (["n:BIGINT"], [[29]], "value", [], [0]),
    (["country:VARCHAR", "n:BIGINT"], [["USA", 13]], "value", [0], [1]),
    (["country:VARCHAR", "n:BIGINT"], [["USA", 13], ["UK", 2]], "bar", [0], [1]),
    (["n:BIGINT", "country:VARCHAR"], [[13, "USA"], [2, "UK"]], "bar", [1], [0]),
    (["day:DATE", "n:DOUBLE"], [["2026-01-01", 1.5], ["2026-01-02", 2]], "line", [0], [1]),
    (["month:VARCHAR", "n:BIGINT"], [["2026-01", 1], ["2026-02", 2]], "line", [0], [1]),
    (["year:BIGINT", "n:BIGINT"], [[2025, 1], [2026, 2]], "line", [0], [1]),
    (["first:VARCHAR", "last:VARCHAR", "n:BIGINT"], [["A", "B", 1], ["A", "C", 2]],
     "bar", [0, 1], [2]),
    (["product_id:BIGINT", "n:HUGEINT"], [[1, 5], [2, 6]], "bar", [0], [1]),
    (["a:VARCHAR", "b:VARCHAR"], [["x", "y"], ["z", "w"]], "table", [], []),
    (["a:VARCHAR", "n:BIGINT"], [["x", 1], ["x", 2]], "table", [], []),
    (["a:VARCHAR", "n:BIGINT"], [["x", None], ["y", None]], "table", [], []),
    (["update_count:BIGINT", "n:BIGINT"], [[1, 2], [3, 4]], "table", [], []),
    (["a:VARCHAR"], [], "table", [], []),
])
def test_chart_choice(cols, rows, kind, x, y):
    chart = choose_chart(columns(*cols), rows)
    assert (chart["type"], chart["x"], chart["y"]) == (kind, x, y)
    assert chart["options"][-1] == "table" and kind in chart["options"]


def test_very_long_lists_become_a_table():
    assert choose_chart(columns("a:VARCHAR", "n:BIGINT"),
                        [[str(i), i] for i in range(300)])["type"] == "table"


@pytest.mark.parametrize("text, expected", [
    ("1,234.57 in total", True), ("about 1,235", True), ("1234.6", True),
    ("1,300", False), ("USA leads", True), ("-1,234.57", True)])
def test_figures_must_match_the_result(text, expected):
    assert figures_are_supported(text, {1234.567}) is expected
