"""Build a reproducible development corpus. Clinical labels need reviewed input."""

import csv
import hashlib
import json
from pathlib import Path

from app.nlu.departments import fold
from app.nlu.specialty_model import LABELS
from training.prepare_specialty import checked_parts

DATA = Path(__file__).resolve().parents[1] / "data/specialties/v3"
# Each entry is a separate semantic family. No symptom is assigned a department.
ASK = [
    "tôi chưa biết cần chọn dịch vụ nào",
    "tôi muốn khám nhưng chưa biết khoa",
    "tôi có nhiều vấn đề cần người hướng dẫn",
    "tôi muốn khám mắt hoặc tim chưa quyết định",
    "tôi chưa xác định được nơi cần kiểm tra",
    "tôi muốn hỏi thêm trước khi chọn bác sĩ",
    "tôi cần người giúp chọn loại khám",
    "tôi muốn xem hai khoa rồi mới quyết định",
    "tôi chưa biết nên bắt đầu từ đâu",
    "tôi muốn chọn nơi khám cho người thân nhưng thiếu thông tin",
    "tôi cần làm rõ dịch vụ trước khi đặt",
    "tôi muốn nhân viên hướng dẫn chọn chuyên khoa",
]
OUT = [
    "hãy viết một bài thơ",
    "dự báo thời tiết hôm nay",
    "tôi muốn mua vé máy bay",
    "giúp tôi đặt món ăn",
    "giá vàng hôm nay ra sao",
    "tôi muốn xem kết quả bóng đá",
    "hãy hướng dẫn lập trình",
    "tôi muốn khám da liễu",
    "tôi muốn đăng ký khám răng",
    "tôi muốn khám sản phụ khoa",
    "tôi muốn sửa máy tính",
    "tôi muốn mở tài khoản ngân hàng",
]


def build():
    parts = checked_parts()
    rows = [
        {
            "text": t,
            "target": c,
            "family_id": g,
            "kind": "service_alias",
            "split": k,
            "source_ref": "specialty-v2",
        }
        for k, items in parts.items()
        for t, c, g in items
    ]
    for label, bases in [("ASK_MORE", ASK), ("OUT_OF_SCOPE", OUT)]:
        for i, base in enumerate(bases):
            split = "train" if i < 8 else "validation" if i < 10 else "test"
            for text in [
                base,
                base + " nhé",
                "cho tôi hỏi " + base,
                fold("mình hỏi " + base),
            ]:
                rows.append(
                    {
                        "text": text,
                        "target": label,
                        "family_id": f"{label}-{i:02}",
                        "kind": "ambiguous" if label == "ASK_MORE" else "out_of_scope",
                        "split": split,
                        "source_ref": "group-authored-development",
                    }
                )
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / "samples.csv"
    if path.exists():
        raise FileExistsError("Keep the existing v3 corpus immutable")
    with path.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    manifest = {
        "version": "v3-development",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "clinical_samples": 0,
        "independent": False,
    }
    (DATA / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf8"
    )
    return checked(DATA)


def checked(folder):
    raw = (folder / "samples.csv").read_bytes()
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if manifest["sha256"] != hashlib.sha256(raw).hexdigest():
        raise ValueError("Specialty corpus checksum mismatch")
    with (folder / "samples.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    groups = {}
    seen = set()
    for r in rows:
        if r["target"] not in LABELS or r["split"] not in {
            "train",
            "validation",
            "test",
        }:
            raise ValueError("Invalid label or split")
        # This development corpus intentionally has no clinical labels.
        if r["kind"] == "symptom":
            raise ValueError(
                "Clinical rows must enter through reviewed navigation input"
            )
        key = (r["family_id"], r["split"], r["target"])
        old = groups.setdefault(r["family_id"], key)
        if old != key or not fold(r["text"]) or fold(r["text"]) in seen:
            raise ValueError("Overlapping family or duplicate specialty text")
        seen.add(fold(r["text"]))
    parts = {
        k: [(r["text"], r["target"], r["family_id"]) for r in rows if r["split"] == k]
        for k in ("train", "validation", "test")
    }
    if any({r[1] for r in items} != set(LABELS) for items in parts.values()):
        raise ValueError("Missing label coverage")
    return parts


if __name__ == "__main__":
    result = build()
    print({k: len(v) for k, v in result.items()})
