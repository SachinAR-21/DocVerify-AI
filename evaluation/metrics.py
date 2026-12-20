"""Metrics for the AI evaluation. Pure functions, tested in ai-service/tests/test_eval_metrics.py."""

import re
import statistics

RESULTS = ["verified", "needs_review", "rejected"]


def _norm(text) -> str:
    import unicodedata

    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9.]+", " ", text.lower()).split())


def field_matches(name: str, expected, actual) -> bool:
    """True if an extracted value means the same as the expected value (format may differ)."""
    from datetime import date

    if actual in (None, ""):
        return False
    if name.endswith("date") or name == "date_of_birth":
        from app.textutil import parse_date

        parsed = parse_date(actual)
        return isinstance(parsed, date) and parsed.isoformat() == expected
    numbers_e = re.findall(r"\d+(?:\.\d+)?", str(expected))
    if numbers_e and not re.sub(r"[\d.\s]", "", str(expected)):
        numbers_a = re.findall(r"\d+(?:\.\d+)?", str(actual))
        return bool(numbers_a) and float(numbers_a[0]) == float(numbers_e[0])
    if name == "full_name":
        return sorted(_norm(expected).split()) == sorted(_norm(actual).split())
    return _norm(expected) == _norm(actual)


def classification(expected: list[str], predicted: list[str]) -> dict:
    correct = sum(e == p for e, p in zip(expected, predicted, strict=True))
    return {"accuracy": correct / len(expected) if expected else 0.0, "correct": correct, "total": len(expected)}


def confusion_matrix(expected: list[str], predicted: list[str]) -> dict:
    matrix = {e: {p: 0 for p in RESULTS} for e in RESULTS}
    for e, p in zip(expected, predicted, strict=True):
        matrix[e][p] += 1
    return matrix


def binary_scores(expected: list[str], predicted: list[str]) -> dict:
    """Positive class = 'there is a problem' (expected result is not verified).
    precision: of the documents the AI flagged, how many really had a problem
    recall:    of the documents with a problem, how many the AI flagged"""
    tp = sum(e != "verified" and p != "verified" for e, p in zip(expected, predicted, strict=True))
    fp = sum(e == "verified" and p != "verified" for e, p in zip(expected, predicted, strict=True))
    fn = sum(e != "verified" and p == "verified" for e, p in zip(expected, predicted, strict=True))
    tn = sum(e == "verified" and p == "verified" for e, p in zip(expected, predicted, strict=True))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def exact_accuracy(expected: list[str], predicted: list[str]) -> float:
    return sum(e == p for e, p in zip(expected, predicted, strict=True)) / len(expected) if expected else 0.0


def retrieval_scores(ranked_sources: list[list[str]], relevant: list[list[str]], k: int) -> dict:
    """hit@1, hit@k and MRR: is a relevant knowledge-base file among the retrieved chunks, and how high?"""
    hits1 = hitsk = 0
    reciprocal = []
    precision = []
    for ranked, rel in zip(ranked_sources, relevant, strict=True):
        position = next((i for i, source in enumerate(ranked) if source in rel), None)
        hits1 += position == 0
        hitsk += position is not None and position < k
        reciprocal.append(1 / (position + 1) if position is not None else 0.0)
        top = ranked[:k]
        precision.append(sum(s in rel for s in top) / len(top) if top else 0.0)
    n = len(relevant) or 1
    return {"hit@1": hits1 / n, f"hit@{k}": hitsk / n, "mrr": sum(reciprocal) / n, f"precision@{k}": sum(precision) / n}


def timing(seconds: list[float]) -> dict:
    if not seconds:
        return {"mean": 0.0, "median": 0.0, "p95": 0.0}
    ordered = sorted(seconds)
    return {
        "mean": statistics.mean(ordered),
        "median": statistics.median(ordered),
        "p95": ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))],
    }
