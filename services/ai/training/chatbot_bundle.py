"""Transfer exact trusted team components without changing the shared registry."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from app.ml.registry import Dependencies, check_bundle, version_id
from app.ml.specialty_package import verify_folder
from app.retrieval.minilm import EncoderSpec
from training.package_specialty import unpack

INTENT = {"split.json", "tuned/selection.lock.json", "tuned/validation.json"}
FAQ = {"drafts.json", "report.json", "thresholds.json", "bm25.json", "minilm.json"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(root, lock):
    if lock.get("schema_version") != "chatbot-bundle-v1":
        raise ValueError("Unsupported chatbot bundle")
    for key in ("intent", "specialty", "faq"):
        version_id(lock[key])
    if lock["encoder"] != EncoderSpec.local().revision:
        raise ValueError("Shared encoder revision differs")
    version_id(lock["rules"])
    if not isinstance(lock["faq_preview"], bool):
        raise TypeError("Expected explicit FAQ preview flag")
    faq_folder = root / "faq" / lock["faq"]
    names = {p.name for p in faq_folder.iterdir()} if faq_folder.is_dir() else set()
    required = (
        {"drafts.json", "report.json"} if lock["faq_preview"] else {"thresholds.json"}
    )
    if not required <= names or names - FAQ:
        raise ValueError("Incomplete FAQ bundle")
    files = lock["files"]
    expected = {"README.md"}
    expected.update(lock["intent"] + "/" + n for n in INTENT)
    model = lock["classifier"]
    if model not in ("M1", "M2", "M3"):
        raise ValueError("Invalid intent classifier")
    expected.add(lock["intent"] + "/tuned/" + model + ".joblib")
    for n in files:
        parts = PurePosixPath(n).parts
        if (
            (len(parts) >= 3 and parts[:2] == ("specialty", lock["specialty"]))
            or len(parts) == 3
            and parts[:2] == ("faq", lock["faq"])
            and parts[2] in FAQ
        ):
            expected.add(n)
    if set(files) != expected:
        raise ValueError("Unexpected or missing component file")
    for n, digest in files.items():
        path = PurePosixPath(n)
        if path.is_absolute() or ".." in path.parts or "\\" in n or ":" in n:
            raise ValueError("Unsafe component path")
        p = root.joinpath(*path.parts)
        if p.is_symlink() or not p.is_file() or sha(p) != digest:
            raise ValueError("Chatbot bundle checksum mismatch")
    verify_folder(root / "specialty" / lock["specialty"], lock["encoder"])
    return lock


def export(root, output, *, intent, specialty, faq, rules, faq_preview=False):
    for value in (intent, specialty, faq, rules):
        version_id(value)
    encoder = EncoderSpec.local().revision
    model, _, _ = check_bundle(root / intent, Dependencies(rules, faq, encoder))
    special = verify_folder(root / "specialty" / specialty, encoder)
    selected = [intent + "/" + n for n in sorted(INTENT)]
    selected.append(intent + "/tuned/" + model.name + ".joblib")
    selected.extend(
        "specialty/" + specialty + "/" + n for n in ("manifest.json", *special["files"])
    )
    names = {p.name for p in (root / "faq" / faq).iterdir()}
    required = {"drafts.json", "report.json"} if faq_preview else {"thresholds.json"}
    if not required <= names or names - FAQ:
        raise ValueError("Incomplete or unexpected FAQ files")
    selected.extend("faq/" + faq + "/" + n for n in sorted(names))
    readme = (
        "# HQH Care chatbot bundle\n\n"
        "Use only archives from your trusted team. Hashes do not authenticate the sender.\n"
        "Update to the matching project code and install its pinned requirements first.\n"
        "Run from services/ai:\n\n"
        "python -m training.chatbot_bundle install path/to/bundle.zip\n\n"
        "The installer copies verified bytes only. It does not execute pickle, change .env, "
        "register a release, or switch the shared active model.\n\n"
        f"AI_INTENT_VERSION={intent}\nAI_SPECIALTY_VERSION={specialty}\n"
        f"AI_FAQ_VERSION={faq}\nAI_RULES_VERSION={rules}\nAI_ENCODER_VERSION={encoder}\n"
        f"AI_FAQ_PREVIEW={str(faq_preview).lower()}\n"
        "AI_SPECIALTY_SYMPTOMS_ENABLED=false\nAI_SPECIALTY_RESEARCH_ENABLED=false\n\n"
        "Set DATABASE_URL privately for the AI database. The intent release must already "
        "be registered there with matching hashes. Keep facility settings appropriate.\n"
        "MiniLM weights are shared separately under encoders/<revision>/pytorch. "
        "This ZIP excludes encoder weights, credentials and training/chat records.\n"
        "See docs/MODEL_PACKAGING.md for preflight, rollback and limitations.\n"
    )
    lock = {
        "schema_version": "chatbot-bundle-v1",
        "intent": intent,
        "classifier": model.name,
        "specialty": specialty,
        "faq": faq,
        "rules": rules,
        "faq_preview": faq_preview,
        "encoder": encoder,
        "files": {n: sha(root / n) for n in sorted(selected)},
    }
    lock["files"]["README.md"] = hashlib.sha256(readme.encode("utf8")).hexdigest()
    with TemporaryDirectory() as temp:
        # Validate existing components before exporting the generated README.
        temp_root = Path(temp)
        for n in selected:
            dst = temp_root / n
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / n, dst)
        (temp_root / "README.md").write_text(readme, encoding="utf8", newline="\n")
        check(temp_root, lock)
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as z:
        z.writestr("chatbot-lock.json", json.dumps(lock, indent=2) + "\n")
        for n in sorted(lock["files"]):
            if n == "README.md":
                z.writestr(n, readme.encode("utf8"))
            else:
                z.write(root / n, n)
    return lock


def install(archive, root):
    # Import only copies verified bytes. It never unpickles or activates models.
    with TemporaryDirectory() as temp:
        stage = Path(temp)
        unpack(archive, stage)
        lock = json.loads((stage / "chatbot-lock.json").read_bytes())
        actual = {
            p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()
        }
        if actual != set(lock["files"]) | {"chatbot-lock.json"}:
            raise ValueError("ZIP inventory differs from lock")
        check(stage, lock)
        # Validate all existing targets before making any changes.
        for n, digest in lock["files"].items():
            p = root / n
            if not p.resolve().is_relative_to(root.resolve()):
                raise ValueError("Destination escapes release root")
            if p.exists() and (p.is_symlink() or not p.is_file() or sha(p) != digest):
                raise ValueError("Existing component differs; overwrite refused")
        copied = []
        try:
            for n in lock["files"]:
                target = root / n
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    with target.open("xb") as dest, (stage / n).open("rb") as source:
                        copied.append(target)
                        shutil.copyfileobj(source, dest)
            check(root, lock)
        except BaseException:
            for target in reversed(copied):
                if target.resolve().is_relative_to(root.resolve()):
                    target.unlink(missing_ok=True)
            raise
        return lock


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("export", "install", "check"))
    p.add_argument("source", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--root", type=Path, default=Path("artifacts/releases"))
    for k in ("intent", "specialty", "faq", "rules"):
        p.add_argument("--" + k)
    p.add_argument("--faq-preview", action="store_true")
    a = p.parse_args()
    try:
        if a.action == "export":
            if not all((a.output, a.intent, a.specialty, a.faq, a.rules)):
                p.error("Export requires output and all component versions")
            result = export(
                a.source,
                a.output,
                intent=a.intent,
                specialty=a.specialty,
                faq=a.faq,
                rules=a.rules,
                faq_preview=a.faq_preview,
            )
        elif a.action == "install":
            result = install(a.source, a.root)
        else:
            result = check(a.root, json.loads(a.source.read_bytes()))
        print(
            json.dumps(
                {k: result[k] for k in ("intent", "specialty", "faq", "encoder")}
            )
        )
        print(
            "Set AI_INTENT_VERSION to this registered intent. Shared active was not changed."
        )
    except (ValueError, OSError, KeyError) as e:
        p.exit(1, f"Bundle rejected ({type(e).__name__}). No model was activated.\n")


if __name__ == "__main__":
    main()
