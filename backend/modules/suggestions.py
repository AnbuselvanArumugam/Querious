"""Starter questions for the active data."""

NORTHWIND_QUESTIONS = [
    "Which country has the highest number of customers?",
    "Show the top 5 most expensive products",
    "What is the total quantity ordered per product category?",
    "List all employees based in London",
    "What is the total freight cost grouped by shipping company?",
    "Show all discontinued products with their unit prices",
]

_NUMERIC = ("INT", "DOUBLE", "FLOAT", "DECIMAL", "REAL")


def _title(name: str) -> str:
    return name.replace("_", " ")


def _is_id(name: str) -> bool:
    return name in ("id", "row_id") or name.endswith("_id")


def suggest_questions(tables: list[dict], limit: int = 6) -> list[str]:
    """`tables` is the output of Session.schema(). Uploads come before samples."""
    questions = []
    for table in tables:
        if table["source"] == "sample":
            continue
        columns = [c for c in table["columns"] if not _is_id(c["name"])]
        numbers = [c["name"] for c in columns if any(t in c["type"] for t in _NUMERIC)]
        labels = [c["name"] for c in columns if c["type"] == "VARCHAR"]
        name = _title(table["name"])
        if numbers and labels:
            questions += [
                f"Show the top 5 {_title(labels[0])} by {_title(numbers[0])} in {name}",
                f"What is the total {_title(numbers[0])} for each {_title(labels[-1])} in {name}?",
            ]
        elif labels:
            questions.append(f"How many rows are there for each {_title(labels[0])} in {name}?")
        elif numbers:
            questions.append(f"What is the average {_title(numbers[0])} in {name}?")
        questions.append(f"Show the first 10 rows of {name}")
    if any(t["source"] == "sample" for t in tables):
        questions += NORTHWIND_QUESTIONS
    return list(dict.fromkeys(questions))[:limit]
