"""Tests for the evaluation (Phase 4): metric functions and a regression test on the labelled dataset."""

import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

EVALUATION = Path(__file__).parents[2] / "evaluation"
sys.path.insert(0, str(EVALUATION))

import metrics  # noqa: E402
import run_eval  # noqa: E402


def test_binary_scores():
    expected = ["verified", "rejected", "needs_review", "verified", "rejected"]
    predicted = ["verified", "rejected", "verified", "rejected", "needs_review"]
    scores = metrics.binary_scores(expected, predicted)
    # problems: 3 expected, AI found 2 of them (tp=2, fn=1) and raised 1 false alarm (fp=1)
    assert (scores["tp"], scores["fp"], scores["fn"], scores["tn"]) == (2, 1, 1, 1)
    assert scores["precision"] == pytest.approx(2 / 3)
    assert scores["recall"] == pytest.approx(2 / 3)
    assert scores["f1"] == pytest.approx(2 / 3)


def test_confusion_matrix_and_accuracy():
    expected, predicted = ["verified", "rejected", "rejected"], ["verified", "rejected", "verified"]
    assert metrics.confusion_matrix(expected, predicted)["rejected"]["verified"] == 1
    assert metrics.exact_accuracy(expected, predicted) == pytest.approx(2 / 3)


def test_retrieval_scores():
    ranked = [["a.md", "b.md"], ["c.md", "a.md"], ["c.md", "c.md"]]
    relevant = [["a.md"], ["a.md"], ["a.md"]]
    scores = metrics.retrieval_scores(ranked, relevant, k=2)
    assert scores["hit@1"] == pytest.approx(1 / 3)
    assert scores["hit@2"] == pytest.approx(2 / 3)
    assert scores["mrr"] == pytest.approx((1 + 0.5 + 0) / 3)


def test_field_matching_ignores_format():
    assert metrics.field_matches("date_of_birth", "2000-03-12", "12.03.2000")
    assert metrics.field_matches("full_name", "José Pérez", "PEREZ Jose")
    assert metrics.field_matches("overall_score", "7.0", "7")
    assert not metrics.field_matches("overall_score", "7.0", "7.5")
    assert not metrics.field_matches("institution", "Riverside State University", None)


def test_dataset_labels_are_complete():
    labels = json.loads((EVALUATION / "dataset" / "labels.json").read_text())
    categories = {d["category"] for d in labels["documents"]}
    assert {"valid", "invalid", "expired", "inconsistent", "manipulated"} <= categories
    for doc in labels["documents"]:
        assert (EVALUATION / "dataset" / doc["file"]).exists(), doc["file"]
        assert doc["expected_result"] in {"verified", "needs_review", "rejected"}


def test_regression_on_the_labelled_dataset(kb):
    """Runs the whole pipeline (offline model) on all 45 documents. If a change makes the AI checks worse,
    this test fails in the CI pipeline. The 2 known misses need a real LLM (see the evaluation report)."""
    args = Namespace(
        name="ci",
        llm="mock",
        model="",
        prompts="",
        embedding="hash",
        chunking="heading",
        chunk_size=700,
        top_k=4,
        retrieval_only=False,
        limit=0,
        quiet=True,
    )
    result = run_eval.evaluate(args)
    docs = result["documents"]
    assert docs["accuracy_3_class"] >= 0.95
    assert docs["binary"]["precision"] == 1.0  # no valid document is flagged
    assert docs["by_category"]["manipulated"] == 1.0
    assert docs["by_category"]["expired"] == 1.0
    assert result["applications"]["accuracy"] == 1.0
    assert docs["hallucination"]["invented_source_ids"] == 0
