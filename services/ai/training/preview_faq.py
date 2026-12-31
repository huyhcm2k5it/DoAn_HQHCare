"""Try the calibrated FAQ candidate locally, without serving draft answers."""

import argparse
import hashlib
import json
from pathlib import Path

from app.retrieval.decision import Thresholds
from app.retrieval.faq import BM25_PARAMETERS, tokens
from app.retrieval.minilm import EncoderSpec
from training.eval_faq import DEMO, ValidationRun, draft_corpus

DEFAULT_REPORT = DEMO / "validation-rank-margin-v3.json"


class DraftPreview:
    """One local terminal. Explicit FAQ choices never select appointment cards."""

    def __init__(self, docs, profile):
        self.docs = docs
        self.profile = profile
        self.run = ValidationRun(docs)
        self.pending = {}

    def answer(self, code):
        return f"[{code}] {self.docs[code][1]}"

    def select(self, text):
        command = text.strip().casefold()
        if command == "/faq" or command.startswith("/faq "):
            if command not in self.pending:
                return "Hãy chọn một mục FAQ vừa hiển thị hoặc nhập lại câu hỏi."
            code = self.pending[command]
            self.pending.clear()
            return self.answer(code)

        self.pending.clear()
        return None

    def __call__(self, text):
        selected = self.select(text)
        if selected is not None:
            return selected
        groups = self.run.rank(text, self.profile) if tokens(text) else []
        codes = list(
            dict.fromkeys(
                hit.code for hits in groups for hit in self.profile.candidates(hits)
            )
        )
        if not codes:
            return "Chưa đủ thông tin để trả lời. Bạn có thể hỏi cụ thể hơn không?"
        if len(codes) == 1:
            return self.answer(codes[0])
        self.pending = {
            f"/faq {key}": code for key, code in zip("abc", codes, strict=False)
        }
        return "Bạn muốn hỏi về nội dung nào? Nhập lệnh ở đầu dòng.\n" + "\n".join(
            f"{cmd} · {self.docs[code][0]}" for cmd, code in self.pending.items()
        )


def preview(report, raw):
    version = hashlib.sha256(raw).hexdigest()
    if (
        report["corpus"] != "drafts"
        or report["status"] != "validation_candidate_only"
        or report["corpus_sha256"] != version
        or report["bm25"] != BM25_PARAMETERS
        or report["model"] != EncoderSpec.local().model_dump()
    ):
        raise ValueError("Cần hiệu chỉnh lại trên đúng bản nháp và mô hình hiện tại.")
    name = report["candidate"]
    profile = Thresholds.model_validate(report["methods"][name]["trial"])
    if profile.method != name or profile.faq_version != version:
        raise ValueError("Cấu hình không khớp bản nháp.")
    return DraftPreview(draft_corpus(raw), profile)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("questions", nargs="*")
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_bytes())
        ask = preview(report, (DEMO / "drafts.json").read_bytes())
        print(
            f"BẢN NHÁP CHƯA DUYỆT · {report['candidate']} · Mỗi câu được tra độc lập."
        )
        if args.questions:
            for text in args.questions:
                print(ask(text))
        else:
            while text := input("Nhập câu hỏi (Enter để thoát) > ").strip():
                print(ask(text))
    except (EOFError, KeyboardInterrupt):
        return
    except (KeyError, ValueError, OSError, RuntimeError, ImportError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
