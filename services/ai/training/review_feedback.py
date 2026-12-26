"""Internal, operator-only feedback review. No automatic learning or raw export."""

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy.exc import SQLAlchemyError

from app.db.connection import database
from app.db.feedback import FeedbackStore
from app.nlu.departments import fold
from app.schemas import Intent
from training.prepare import FIELDS, read_rows

# Fail closed for previews. Only recognized scheduling vocabulary is displayed.
_VOCABULARY = """
tôi bạn mình em cần muốn xin hỏi khám lịch đặt hẹn ngày mai nay sáng chiều
tối sớm nhất rẻ trước sau giờ giá phí dưới trên không có chọn lại đổi hủy
thẻ thứ một hai ba bỏ giới hạn tiền khoa mắt da liễu tim mạch tai mũi họng
bác sĩ nào ở đâu bệnh viện cơ sở quầy đóng thanh toán bảo hiểm giấy tờ mang
thủ tục đến dịch vụ sai đúng chưa trợ lý trả lời gợi ý nhầm mã người thân
đúng nhãn ngữ cảnh phù hợp thiếu căn cứ trùng mẫu họ câu xóa riêng tư quyền
"""
_WORDS = frozenset(_VOCABULARY.split())


def preview(value: str | None) -> str | None:
    if not value:
        return None
    words = re.findall(r"\w+", value.casefold())
    return " ".join(w if w in _WORDS else "…" for w in words)


def review_view(row):
    if not row["consent_to_review"]:
        return None
    return {
        "feedback_id": str(row["feedback_id"]),
        "review_id": str(row["review_id"]) if row["review_id"] else None,
        "source": "chat_feedback",
        "text": preview(row["utterance"]),
        "correction": preview(row["correction"]),
        "reason": preview(row["reason"]),
        **{
            key: row[key]
            for key in (
                "rating",
                "predicted",
                "corrected_intent",
                "decision",
                "consent_to_review",
                "consent_to_train",
            )
        },
    }


class Curated(BaseModel):
    """A human supplies an anonymized rewrite for an exact approved review."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    review_id: UUID
    text: str = Field(min_length=1, max_length=2000)
    group_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    deidentified: Literal[True]


def export_rows(rows, samples: list[Curated], excluded: list[dict]):
    if not excluded:
        raise ValueError("Missing excluded families")
    blocked = {row["group_id"] for row in excluded}
    seen = {fold(row["text"]) for row in excluded}
    approved = {
        row["review_id"]: row
        for row in rows
        if row["consent_to_review"]
        and row["consent_to_train"]
        and row["decision"] == "APPROVED"
    }
    labels = {}
    used = set()
    output = []
    for sample in samples:
        if sample.review_id in used:
            raise ValueError("Repeated review")
        used.add(sample.review_id)
        row = approved.get(sample.review_id)
        if row is None or sample.group_id in blocked:
            continue
        if fold(row["utterance"] or "") in seen or fold(sample.text) in seen:
            continue
        if (
            not fold(sample.text)
            or not sample.text[0].isalpha()
            or re.search(
                r"@|https?://|www\.|(?:\d[ .-]*){6}|[\r\n\t]",
                sample.text,
                re.IGNORECASE,
            )
        ):
            raise ValueError("Check the anonymized sample")
        label = row["corrected_intent"] or row["predicted"]
        if not label:
            continue
        intent = Intent(label).value
        if labels.setdefault(sample.group_id, intent) != intent:
            raise ValueError("Conflicting labels in feedback family")
        seen.add(fold(sample.text))
        output.append(
            {
                "id": f"FB-{len(output) + 1:06d}",
                "text": sample.text,
                "intent": intent,
                "group_id": sample.group_id,
                "source": "chat_feedback",
            }
        )
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    review = sub.add_parser("review")
    review.add_argument("--feedback", required=True, type=UUID)
    review.add_argument("--reviewer", required=True, type=UUID)
    review.add_argument("--decision", choices=("APPROVED", "REJECTED"), required=True)
    review.add_argument("--reason", required=True)
    review.add_argument("--intent", choices=list(Intent), type=Intent)
    export = sub.add_parser("export")
    export.add_argument("--curated", type=Path, required=True)
    export.add_argument("--exclude", type=Path, required=True)
    export.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    engine = database()
    try:
        store = FeedbackStore(engine)
        if args.command == "list":
            for row in store.current():
                if (item := review_view(row)) is not None:
                    print(json.dumps(item, ensure_ascii=False))
        elif args.command == "review":
            print(
                store.review(
                    args.feedback,
                    args.reviewer,
                    approve=args.decision == "APPROVED",
                    reason=args.reason,
                    corrected=args.intent,
                )
            )
        else:
            samples = TypeAdapter(list[Curated]).validate_json(
                args.curated.read_bytes()
            )
            excluded = read_rows(args.exclude)
            rows = export_rows(store.current(for_training=True), samples, excluded)
            with args.output.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            print(f"Exported {len(rows)} approved samples")
    except (SQLAlchemyError, ValueError, OSError):
        parser.error(
            "Feedback operation failed. Check access, input, revision and output path."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
