"""Runs the AI pipeline on the labelled dataset and computes the metrics.

Examples (from the repository root):
    python evaluation/run_eval.py --name baseline_mock --llm mock --embedding hash
    python evaluation/run_eval.py --name ollama_verify_v1 --llm ollama --prompts verify=v1
    python evaluation/run_eval.py --name rag_chunk400_k2 --retrieval-only --chunk-size 400 --top-k 2

Results are written to evaluation/results/<name>.json. Run evaluation/compare.py for the comparison tables.
"""

import argparse
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
# the AI service code: ../ai-service locally, /app inside the ai-service container
for candidate in [ROOT / "ai-service", Path("/app")]:
    if (candidate / "app" / "pipeline.py").exists():
        sys.path.insert(0, str(candidate))
        os.environ.setdefault("PROMPTS_DIR", str(candidate / "prompts"))
        os.environ.setdefault("KNOWLEDGE_BASE_DIR", str(candidate / "knowledge_base"))
        break
sys.path.insert(0, str(HERE))

import metrics  # noqa: E402


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True, help="name of this run (file name of the result)")
    parser.add_argument("--llm", default="mock", choices=["mock", "ollama", "anthropic"])
    parser.add_argument("--model", default="", help="model name, e.g. qwen2.5:3b or claude-haiku-5-5")
    parser.add_argument("--prompts", default="", help='prompt versions, e.g. "verify=v1"')
    parser.add_argument("--embedding", default="hash", choices=["hash", "fastembed"])
    parser.add_argument("--chunking", default="heading", choices=["heading", "fixed"])
    parser.add_argument("--chunk-size", type=int, default=700)
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--retrieval-only", action="store_true", help="only measure retrieval (no LLM needed)")
    parser.add_argument("--limit", type=int, default=0, help="only the first N documents (quick test)")
    return parser.parse_args()


def configure(args) -> None:
    os.environ["LLM_PROVIDER"] = args.llm
    os.environ["EMBEDDING_PROVIDER"] = args.embedding
    os.environ["PROMPT_VERSIONS"] = args.prompts
    os.environ["CHUNK_SIZE"] = str(args.chunk_size)
    os.environ["CHUNKING"] = args.chunking
    os.environ["CHUNK_OVERLAP"] = str(min(100, args.chunk_size // 4))
    os.environ["TOP_K"] = str(args.top_k)
    os.environ["QDRANT_URL"] = ":memory:"  # own in-memory index, so the real database is not touched
    if args.model:
        os.environ["OLLAMA_MODEL" if args.llm == "ollama" else "LLM_MODEL"] = args.model


def main():
    args = parse_args()
    configure(args)
    save(evaluate(args))


def evaluate(args) -> dict:
    """Runs the evaluation and returns the result (also used by the tests)."""
    from app.doc_types import type_from_name
    from app.llm import get_provider
    from app.pipeline import retrieve, verify_application
    from app.prompts import active_versions
    from app.rag import KnowledgeBase
    from app.schemas import VerifyPayload

    labels = json.loads((HERE / "dataset" / "labels.json").read_text())
    docs = labels["documents"][: args.limit or None]
    today = date.fromisoformat(labels["evaluation_date"])
    programme = labels["programme"]

    started = time.perf_counter()
    kb = KnowledgeBase()
    kb.ingest_directory()
    index_seconds = time.perf_counter() - started
    result = {
        "name": args.name,
        "config": {
            "llm": args.llm,
            "model": "",
            "prompt_versions": active_versions(),
            "embedding": kb.embedder.name,
            "chunking": args.chunking,
            "chunk_size": args.chunk_size,
            "top_k": args.top_k,
            "chunks": kb.count(),
            "documents": len(docs),
            "evaluation_date": labels["evaluation_date"],
        },
        "index_seconds": round(index_seconds, 2),
    }

    # ---------------- retrieval quality (uses the labelled fields, so it does not depend on the LLM)
    ranked, relevant = [], []
    for doc in docs:
        doc_type = doc["true_type"]
        hits = retrieve(kb, doc_type, doc["expected_fields"], programme)
        ranked.append([h["source"] for h in hits])
        relevant.append(doc["relevant_sources"])
    result["retrieval"] = metrics.retrieval_scores(ranked, relevant, args.top_k)

    if args.retrieval_only:
        return result

    # ---------------- full pipeline, one document at a time
    llm = get_provider()
    result["config"]["model"] = llm.model
    details, seconds, reports = [], [], {}
    for i, doc in enumerate(docs, 1):
        payload = VerifyPayload(
            programme=programme,
            applicant_name="",
            documents=[{"filename": doc["file"], "document_type": doc["uploaded_as"]}],
        )
        before = dict(llm.usage)
        t0 = time.perf_counter()
        report = verify_application(llm, kb, payload, [(HERE / "dataset" / doc["file"]).read_bytes()], today)
        elapsed = time.perf_counter() - t0
        seconds.append(elapsed)
        d = report.documents[0]
        reports[doc["file"]] = d
        fields_ok = {
            name: metrics.field_matches(name, expected, d.extracted_fields.get(name))
            for name, expected in doc["expected_fields"].items()
        }
        removed_values = sum("was not found in the document" in w for w in d.warnings)
        invented_sources = sum("removed invented source ids" in w for w in d.warnings)
        cited = sum(1 for c in d.checks if c.origin == "llm" and c.sources)
        llm_checks = sum(1 for c in d.checks if c.origin == "llm")
        details.append(
            {
                "file": doc["file"],
                "category": doc["category"],
                "expected": doc["expected_result"],
                "predicted": d.result,
                "confidence": d.confidence,
                "true_type": doc["true_type"],
                "detected_type": d.detected_type,
                "selected_type": type_from_name(doc["uploaded_as"]),
                "fields_correct": sum(fields_ok.values()),
                "fields_total": len(fields_ok),
                "field_results": fields_ok,
                "kept_values": sum(1 for v in d.extracted_fields.values() if v),
                "removed_values": removed_values,
                "invented_sources": invented_sources,
                "llm_checks": llm_checks,
                "cited_checks": cited,
                "failed_checks": [f"{c.name}: {c.explanation}" for c in d.checks if c.status != "passed"],
                "seconds": round(elapsed, 3),
                "calls": llm.usage["calls"] - before["calls"],
                "input_tokens": llm.usage["input_tokens"] - before["input_tokens"],
                "output_tokens": llm.usage["output_tokens"] - before["output_tokens"],
                "problem": doc["problem"],
            }
        )
        if not getattr(args, "quiet", False):
            print(
                f"[{i:2}/{len(docs)}] {doc['file']:45} expected={doc['expected_result']:12} "
                f"got={d.result:12} {elapsed:5.1f}s",
                flush=True,
            )

    expected = [d["expected"] for d in details]
    predicted = [d["predicted"] for d in details]
    readable = [d for d in details if d["detected_type"] != "unknown"]
    kept = sum(d["kept_values"] for d in details)
    removed = sum(d["removed_values"] for d in details)
    categories = sorted({d["category"] for d in details})
    result["documents"] = {
        "accuracy_3_class": metrics.exact_accuracy(expected, predicted),
        "binary": metrics.binary_scores(expected, predicted),
        "confusion": metrics.confusion_matrix(expected, predicted),
        "by_category": {
            c: metrics.exact_accuracy(
                [d["expected"] for d in details if d["category"] == c],
                [d["predicted"] for d in details if d["category"] == c],
            )
            for c in categories
        },
        "classification": metrics.classification(
            [d["true_type"] for d in readable], [d["detected_type"] for d in readable]
        ),
        # only documents whose text could be read (an unreadable photo has no fields to extract)
        "field_accuracy": sum(d["fields_correct"] for d in readable) / max(1, sum(d["fields_total"] for d in readable)),
        "hallucination": {
            "invented_values": removed,
            "value_hallucination_rate": removed / (kept + removed) if kept + removed else 0.0,
            "invented_source_ids": sum(d["invented_sources"] for d in details),
            "llm_checks": sum(d["llm_checks"] for d in details),
            "llm_checks_with_sources": sum(d["cited_checks"] for d in details),
        },
        "seconds_per_document": metrics.timing(seconds),
        "llm_calls_per_document": sum(d["calls"] for d in details) / len(details),
        "tokens_per_document": {
            "input": sum(d["input_tokens"] for d in details) / len(details),
            "output": sum(d["output_tokens"] for d in details) / len(details),
        },
    }
    result["details"] = details

    # ---------------- applications (cross-document checks)
    # computed from the document results above, so the model does not have to run again:
    # same logic as the pipeline (worst document result + name / date of birth consistency)
    from app import guardrails, rules

    app_details = []
    for application in labels["applications"] if not args.limit else []:
        docs_in_app = [reports[f] for f in application["files"]]
        app_checks = rules.consistency(
            [{"filename": r.filename, "fields": r.extracted_fields} for r in docs_in_app], application["applicant_name"]
        )
        predicted = guardrails.worst(*[r.result for r in docs_in_app])
        if any(c.status == "failed" for c in app_checks):
            predicted = guardrails.worst(predicted, "needs_review")
        app_details.append(
            {
                "name": application["name"],
                "expected": application["expected_result"],
                "predicted": predicted,
                "checks": [f"{c.name}: {c.status}" for c in app_checks],
            }
        )
        if not getattr(args, "quiet", False):
            print(f"[app] {application['name']:30} expected={application['expected_result']:12} got={predicted}")
    if app_details:
        result["applications"] = {
            "accuracy": metrics.exact_accuracy(
                [a["expected"] for a in app_details], [a["predicted"] for a in app_details]
            ),
            "details": app_details,
        }
    return result


def save(result: dict) -> None:
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{result['name']}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    docs = result.get("documents")
    print(f"\nsaved {path}")
    print("retrieval:", {k: round(v, 3) for k, v in result["retrieval"].items()})
    if docs:
        print(
            f"accuracy {docs['accuracy_3_class']:.3f} | F1 {docs['binary']['f1']:.3f} | "
            f"fields {docs['field_accuracy']:.3f} | classification {docs['classification']['accuracy']:.3f} | "
            f"{docs['seconds_per_document']['mean']:.2f} s/doc"
        )


if __name__ == "__main__":
    main()
