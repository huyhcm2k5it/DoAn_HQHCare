"""Build a candidate BM25 or MiniLM index from approved FAQ versions only."""

import argparse
from pathlib import Path

from pydantic import TypeAdapter

from app.retrieval.faq import BM25Index, FAQVersion
from app.retrieval.minilm import MiniLMIndex

ROOT = Path(__file__).resolve().parents[1]
METHODS = {"bm25": BM25Index, "minilm": MiniLMIndex}


def build(
    source: Path, output: Path, faq_version: str, *, method: str = "bm25"
) -> BM25Index | MiniLMIndex:
    if method not in METHODS:
        raise ValueError(f"Unknown FAQ retrieval method: {method}")
    if output.exists():
        raise FileExistsError(output)
    versions = TypeAdapter(list[FAQVersion]).validate_json(source.read_bytes())
    index = METHODS[method].build(faq_version, versions)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Never replace a previous release, including when experimenting locally.
    payload = index.model_dump_json(indent=2) + "\n"
    with output.open("x", encoding="utf-8") as stream:
        stream.write(payload)
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/faq.json")
    parser.add_argument("--method", choices=METHODS, default="bm25")
    parser.add_argument("--faq-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.source.is_file():
        parser.error(
            "Approved FAQ export missing. Audit drafts with python -m training.prepare_faq."
        )
    try:
        index = build(args.source, args.output, args.faq_version, method=args.method)
    except FileExistsError:
        parser.error("Output already exists. Use a new candidate path.")
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))
    print(
        f"{args.method} {index.faq_version}: {len(index.documents)} approved versions"
    )


if __name__ == "__main__":
    main()
