"""Prepare and activate the local Web trial without approving draft FAQ records."""

import json
import shutil
from pathlib import Path

from dotenv import set_key

from app.local import configure
from app.ml.registry import Dependencies
from app.ml.release import from_environment
from app.retrieval.minilm import EncoderSpec


def main():
    configure()
    registry = from_environment()
    version = "hung-m3-web-preview-v1"
    faq = "faq-web-draft-v1"
    deps = Dependencies("rules-v1", faq, EncoderSpec.local().revision)
    folder = registry.root / "faq" / faq
    folder.mkdir(parents=True, exist_ok=True)
    for source, target in [
        (Path("artifacts/demo/faq/drafts.json"), folder / "drafts.json"),
        (
            Path("artifacts/demo/faq/validation-rank-margin-v3.json"),
            folder / "report.json",
        ),
    ]:
        if target.exists() and source.read_bytes() != target.read_bytes():
            raise ValueError("Existing preview differs. Use a new version.")
        if not target.exists():
            shutil.copyfile(source, target)
    if version not in {row.version for row in registry.list_models()}:
        registry.publish(Path("artifacts/team"), version, "intent-v1", deps)
    registry.load(deps, version)
    env = Path(".env")
    backup = Path("artifacts/web-preview.env.backup")
    if not backup.exists():
        shutil.copyfile(env, backup)
    for key, value in {
        "AI_FAQ_PREVIEW": "true",
        "AI_FAQ_VERSION": faq,
        "AI_RULES_VERSION": deps.rules,
        "AI_ENCODER_VERSION": deps.encoder,
        "AI_FACILITY_CODE": "HQH_LOCAL",
        "AI_FACILITY_NAME": "HQH Care (bản thử)",
        "AI_SPECIALTY_VERSION": "quan-svm2-r4-20270101",
    }.items():
        set_key(env, key, value)
    registry.activate(version, deps)
    registry.engine.dispose()
    print(
        json.dumps(
            {"active": version, "faq": faq, "preview": True, "faq_approved": False}
        )
    )


if __name__ == "__main__":
    main()
