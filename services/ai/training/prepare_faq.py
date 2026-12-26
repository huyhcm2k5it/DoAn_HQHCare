"""Audit the team's draft CSVs and separate questions for evaluation."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from app.nlu.departments import fold

ROOT = Path(__file__).resolve().parents[1]


def _rows(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(
            reader.fieldnames
        ):
            raise ValueError(f"{path}: invalid header")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path}:{reader.line_num}: invalid column count")
            yield {key: value.strip() for key, value in row.items()}


def prepare(drafts: Path):
    """Return three disjoint datasets. Never promote a draft to APPROVED."""
    documents, test, validation = [], [], []
    seen = {}
    ids = set()

    def register(item_id, text):
        # Only the duplicate audit folds accents, never the retrieval pipeline.
        key = fold(text)
        if not key or not item_id or item_id in ids:
            raise ValueError(f"Invalid text or duplicate ID: {item_id}")
        if key in seen:
            raise ValueError(f"Duplicate text: {item_id} and {seen[key]}")
        seen[key] = item_id
        ids.add(item_id)

    for folder, author in (("", "huy"), ("quan", "quan"), ("hung", "hung")):
        rows = list(_rows(drafts / folder / "faq.csv"))
        if len(rows) != 16:
            raise ValueError(f"Expected 16 FAQs for {author}")
        for row in rows:
            code = row["id"]
            register(code, row["question"])
            if (
                row["status"] != "needs_review"
                or not row["source"]
                or not row["draft_answer"]
            ):
                raise ValueError(f"Invalid draft: {code}")
            # Project only content fields. Some contributors put test queries
            # alongside answers. Missing publication metadata stays missing.
            fields = (
                "id",
                "question",
                "draft_answer",
                "source",
                "status",
                "group",
                "intent",
                "facility",
                "version",
                "valid_from",
                "valid_to",
                "source_type",
            )
            doc = {field: row[field] for field in fields if field in row}
            doc["draft_source"] = row.get("draft_source", f"ai_draft_{author}")
            documents.append(doc)
            if author != "hung":
                for i in (1, 2):
                    test.append(
                        {
                            "id": f"{code}-T{i}",
                            "faq_id": code,
                            "query": row[f"query_{i}"],
                            "source": doc["draft_source"],
                            "status": row["status"],
                        }
                    )

    test.extend(_rows(drafts / "hung/faq_test.csv"))
    validation.extend(_rows(drafts / "hung/faq_validation.csv"))
    codes = {doc["id"] for doc in documents}
    answer_texts = {fold(doc["draft_answer"]) for doc in documents}
    for query in test + validation:
        register(query["id"], query["query"])
        if fold(query["query"]) in answer_texts:
            raise ValueError(f"Evaluation text duplicates an answer: {query['id']}")
        if query["status"] != "needs_review" or not query["source"]:
            raise ValueError(f"Invalid query provenance: {query['id']}")
    if Counter(q["faq_id"] for q in test) != dict.fromkeys(codes, 2):
        raise ValueError("Expected two test queries per FAQ")
    if Counter(q["kind"] for q in validation) != {
        "answerable": 48,
        "ambiguous": 6,
        "out_of_scope": 6,
    }:
        raise ValueError("Expected 48/6/6 validation queries")
    answers = [q["faq_id"] for q in validation if q["kind"] == "answerable"]
    if Counter(answers) != dict.fromkeys(codes, 1):
        raise ValueError("Expected one validation answer per FAQ")
    for query in validation:
        choices = query["candidate_ids"]
        if query["kind"] != "answerable" and query["faq_id"]:
            raise ValueError(f"Unexpected target: {query['id']}")
        if query["kind"] == "ambiguous":
            options = choices.split("|")
            if not 2 <= len(options) == len(set(options)) or not set(options) <= codes:
                raise ValueError(f"Invalid clarification choices: {query['id']}")
        elif choices:
            raise ValueError(f"Unexpected candidates: {query['id']}")
    return {"drafts": documents, "test": test, "validation": validation}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo", action="store_true", help="Write separate draft files"
    )
    args = parser.parse_args()
    parts = prepare(ROOT / "data/drafts")
    for name, rows in parts.items():
        print(f"{name}: {len(rows)}")
    if args.demo:
        out = ROOT / "artifacts/demo/faq"
        out.mkdir(parents=True, exist_ok=True)
        for name, rows in parts.items():
            (out / f"{name}.json").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        print(f"Drafts only, no search index: {out}")


if __name__ == "__main__":
    main()
