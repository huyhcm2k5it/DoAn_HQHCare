"""Build a local FAQ candidate from reviewed input, then score its frozen indexes."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, TypeAdapter

from app.ml.registry import version_id
from app.nlu.departments import fold
from app.retrieval.decision import FAQSearch, Thresholds
from app.retrieval.faq import BM25_PARAMETERS, BM25Index, FAQVersion, Text
from app.retrieval.hybrid import HybridIndex
from app.retrieval.minilm import EncoderSpec, MiniLMIndex
from app.retrieval.scoring import Score
from training.calibrate_faq import calibrate
from training.eval_faq import (
    Case,
    ValidationRun,
    approved_corpus,
    measure_profiles,
    validate,
)

FILES = ("thresholds.json", "bm25.json", "minilm.json", "calibration.json")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Text
    faq_id: Text
    query: Text
    source: Text
    status: Literal["approved"]


def reviewed(source, validation, facility, at):
    docs = approved_corpus(source, facility, at)
    rows = TypeAdapter(list[FAQVersion]).validate_json(source)
    cases = TypeAdapter(list[Case]).validate_json(validation)
    validate(docs, cases)
    if any(c.status != "approved" for c in cases):
        raise ValueError("Validation queries must be reviewed")
    if any(r.status != "APPROVED" or r.facility_code != facility for r in rows):
        raise ValueError("Expected an approved single-facility snapshot")
    if len({r.version_id for r in rows}) != len(rows):
        raise ValueError("Repeated version in snapshot")
    # Future versions are indexed too, so include them in the leakage audit.
    questions = {fold(s) for r in rows for s in (r.question, r.answer)}
    codes = {r.faq_code for r in rows}
    if any(fold(c.query) in questions or c.id in codes for c in cases):
        raise ValueError("Validation example overlaps an indexed version")
    return rows, docs, cases


def test_cases(payload, rows, docs, validation):
    # Check even scheduled versions, since their terms are present in the indexes.
    seen = {fold(s) for r in rows for s in (r.question, r.answer)}
    ids = {r.faq_code for r in rows} | {c.id for c in validation}
    seen.update(fold(c.query) for c in validation)
    cases = []
    for q in TypeAdapter(list[Query]).validate_json(payload):
        text = fold(q.query)
        if not text or text in seen or q.id in ids:
            raise ValueError(f"Duplicate or overlapping test example: {q.id}")
        seen.add(text)
        ids.add(q.id)
        cases.append(Case(**q.model_dump(), kind="answerable", candidate_ids=""))
    if Counter(c.faq_id for c in cases) != dict.fromkeys(docs, 2):
        raise ValueError("Expected two test queries per active FAQ")
    return cases


class FrozenRun(ValidationRun):
    """Use the serialized indexes, including eligibility filters, for every query."""

    def __init__(self, folder, rows, manifest):
        version = manifest["version"]
        self.spec = EncoderSpec.local()
        data = {}
        for name in FILES:
            data[name] = (folder / name).read_bytes()
            if digest(data[name]) != manifest["sha256"][name]:
                raise ValueError(f"Changed FAQ artifact: {name}")
        report = json.loads(data["calibration.json"])
        if (
            report["model"] != self.spec.model_dump()
            or report["bm25"] != BM25_PARAMETERS
            or report["candidate"] != manifest["candidate"]
            or report["facility"] != manifest["facility"]
            or report["at"] != manifest["at"]
        ):
            raise ValueError("Retrieval configuration changed")
        bm25 = BM25Index.load(data["bm25.json"], expected_version=version)
        mini = MiniLMIndex.load(data["minilm.json"], expected_version=version)
        self.profiles = {
            key: Thresholds.model_validate(report["methods"][key]["trial"])
            for key in ("bm25", "minilm", "hybrid")
        }
        if (
            Thresholds.model_validate_json(data["thresholds.json"])
            != self.profiles[report["candidate"]]
        ):
            raise ValueError("Selected thresholds do not match calibration")
        self.indexes = {
            "bm25": bm25,
            "minilm": mini,
            "hybrid": HybridIndex(bm25, mini, k=self.profiles["hybrid"].rrf_k),
        }
        for key, index in self.indexes.items():
            FAQSearch(index, self.profiles[key])
        self.context = {
            "current": rows,
            "facility": manifest["facility"],
            "at": TypeAdapter(AwareDatetime).validate_python(manifest["at"]),
        }

    def rank(self, query, profile):
        result = self.indexes[profile.method].rank(
            profile.prepare_query(query), **self.context
        )
        if result.status == "NO_MATCH":
            return [()]
        if result.status != "RANKED":
            raise RuntimeError(result.status)
        groups = [chunk.hits for chunk in result.chunks] or [result.hits]
        return [
            tuple(Score(h.version.faq_code, h.score, h.cosine) for h in group)
            for group in groups
        ]


def build(root, version, source, validation, facility, at):
    folder = root / "faq" / version_id(version)
    if folder.exists():
        raise FileExistsError(folder)
    rows, docs, cases = reviewed(source, validation, facility, at)
    report = calibrate(docs, cases, version)
    report.update(facility=facility, at=at, corpus="approved_snapshot")
    selected = report["candidate"]
    folder.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as temp:
        stage = Path(temp) / "bundle"
        stage.mkdir()
        write(stage / "calibration.json", report)
        write(stage / "thresholds.json", report["methods"][selected]["trial"])
        for name, cls in (("bm25", BM25Index), ("minilm", MiniLMIndex)):
            index = cls.build(version, rows)
            write(stage / f"{name}.json", index.model_dump(mode="json"))
        manifest = {
            "version": version,
            "facility": facility,
            "at": at,
            "corpus_sha256": digest(source),
            "validation_sha256": digest(validation),
            "candidate": selected,
            "sha256": {name: digest((stage / name).read_bytes()) for name in FILES},
        }
        run = FrozenRun(stage, rows, manifest)
        # Verify that persisted scores yield the same choices before exposing files.
        for method, profile in run.profiles.items():
            expected = report["methods"][method]["queries"]
            for case, ref in zip(cases, expected, strict=True):
                row = run.measure(case, profile)
                if row["error"] or any(
                    row[k] != ref[k] for k in ("rank", "decision", "selected")
                ):
                    raise ValueError(f"Index parity failed: {method}/{case.id}")
        write(stage / "manifest.json", manifest)
        stage.rename(folder)
    return folder


def score(folder, source, validation, test_path, output):
    if output.exists():
        raise FileExistsError(output)
    raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    if (
        manifest["corpus_sha256"] != digest(source)
        or manifest["validation_sha256"] != digest(validation)
        or manifest["version"] != folder.name
    ):
        raise ValueError("Frozen FAQ inputs changed")
    rows, docs, cases = reviewed(
        source, validation, manifest["facility"], manifest["at"]
    )
    run = FrozenRun(folder, rows, manifest)
    # The test set is first opened here, after all lock and approval checks.
    payload = test_path.read_bytes()
    held_out = test_cases(payload, rows, docs, cases)
    report = measure_profiles(run, held_out, list(run.profiles.values()), split="test")
    report.update(
        manifest_sha256=digest(raw),
        test_sha256=digest(payload),
        candidate=manifest["candidate"],
        version=manifest["version"],
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    write(output, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser("build")
    check = commands.add_parser("score")
    for command in (prepare, check):
        command.add_argument("--source", type=Path, required=True)
        command.add_argument("--validation", type=Path, required=True)
    prepare.add_argument("--root", type=Path, required=True)
    prepare.add_argument("--version", required=True)
    prepare.add_argument("--facility", required=True)
    prepare.add_argument("--at", required=True)
    check.add_argument("--folder", type=Path, required=True)
    check.add_argument("--test", type=Path, required=True)
    check.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        data = args.source.read_bytes(), args.validation.read_bytes()
        if args.action == "build":
            print(build(args.root, args.version, *data, args.facility, args.at))
        else:
            report = score(args.folder, *data, args.test, args.output)
            for name, result in report["methods"].items():
                print(name, result["metrics"])
            if any(
                result["metrics"]["errors"] for result in report["methods"].values()
            ):
                parser.error("Retrieval errors recorded in test report")
    except (KeyError, ValueError, OSError, RuntimeError, ImportError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
