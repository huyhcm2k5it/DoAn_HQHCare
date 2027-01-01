"""Portable specialty releases. Hashes detect damage, not publisher authenticity."""

import hashlib
import json
import platform
import subprocess
from importlib.metadata import version
from pathlib import Path

from app.ml.registry import version_id
from app.nlu.specialty_model import PREPROCESSING_VERSION, SpecialtyModel
from app.nlu.specialty_policy import NavigationPolicy

ROOT = Path(__file__).resolve().parents[2]
FILES = {
    "specialty-model.json",
    "navigation-policy.json",
    "development.json",
    "evaluation.json",
    "symptom-evaluation.json",
    "README.md",
}
PIPELINE = (
    "app/nlu/specialty_model.py",
    "app/nlu/specialty_legacy.py",
    "app/nlu/accents.py",
    "app/nlu/features.py",
    "app/ml/encoder-config.json",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pipeline_digest():
    value = "".join(
        n + "\n" + (ROOT / n).read_text(encoding="utf8").replace("\r\n", "\n")
        for n in PIPELINE
    )
    return hashlib.sha256(value.encode("utf8")).hexdigest()


def save(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )


def seal(folder):
    folder = Path(folder)
    m = json.loads((folder / "manifest.json").read_bytes())
    model = SpecialtyModel.model_validate_json(
        (folder / "specialty-model.json").read_bytes()
    )
    names = {p.name for p in folder.iterdir()}
    if names - (FILES | {"manifest.json"}):
        raise ValueError("Unexpected release file")
    try:
        repo = ROOT.parents[1]
        prefix = ["git", "-c", "safe.directory=" + str(repo)]
        top = subprocess.check_output(
            prefix + ["rev-parse", "--show-toplevel"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if Path(top).resolve() != repo.resolve():
            raise ValueError("Not the project checkout")
        commit = subprocess.check_output(
            prefix + ["rev-parse", "HEAD"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        dirty = bool(
            subprocess.check_output(
                prefix
                + [
                    "status",
                    "--porcelain",
                    "--",
                    "services/ai/app",
                    "services/ai/training",
                ],
                cwd=repo,
                text=True,
            )
        )
    except (OSError, ValueError, subprocess.CalledProcessError):
        commit = m.get("code_commit", "unavailable")
        dirty = m.get("source_dirty", True)
    m.update(
        schema_version="specialty-release-v4",
        preprocessing_version=model.preprocessing_version,
        pipeline_sha256=pipeline_digest(),
        code_commit=commit,
        source_dirty=dirty,
        python=platform.python_version(),
        runtime_dependencies={n: version(n) for n in ("numpy", "scikit-learn")},
        encoder_revision=model.encoder,
        independent=False,
        model_sha256=digest(folder / "specialty-model.json"),
        files={n: digest(folder / n) for n in sorted(names - {"manifest.json"})},
    )
    if (folder / "navigation-policy.json").exists():
        policy = NavigationPolicy.model_validate_json(
            (folder / "navigation-policy.json").read_bytes()
        )
        m.update(
            policy_sha256=digest(folder / "navigation-policy.json"),
            review_kind=policy.review_kind,
            clinically_validated=policy.clinically_validated,
            policy_decision=policy.decision,
        )
        if not policy.clinically_validated:
            m["navigation_training_samples"] = m.get(
                "navigation_training_samples", m.get("clinical_samples", 0)
            )
            m["clinical_samples"] = 0
    save(folder / "manifest.json", m)
    return verify_folder(folder, model.encoder)


def verify_folder(folder, encoder=None):
    folder = Path(folder)
    m = json.loads((folder / "manifest.json").read_bytes())
    if m.get("schema_version") != "specialty-release-v4":
        raise ValueError("Explicit v4 package required")
    version_id(m["release"])
    checks = m["files"]
    if (
        not isinstance(checks, dict)
        or "specialty-model.json" not in checks
        or set(checks) - FILES
    ):
        raise ValueError("Invalid file inventory")
    if {p.name for p in folder.iterdir()} != set(checks) | {"manifest.json"}:
        raise ValueError("Release inventory mismatch")
    for n, sha in checks.items():
        path = folder / n
        if path.is_symlink() or not path.is_file() or digest(path) != sha:
            raise ValueError("Release checksum mismatch")
    model = SpecialtyModel.model_validate_json(
        (folder / "specialty-model.json").read_bytes()
    )
    if (
        model.preprocessing_version != m["preprocessing_version"]
        or model.preprocessing_version != PREPROCESSING_VERSION
        or pipeline_digest() != m["pipeline_sha256"]
        or model.encoder != m["encoder_revision"]
        or (encoder and model.encoder != encoder)
        or model.dataset != m["dataset"]
        or m["model_sha256"] != checks["specialty-model.json"]
    ):
        raise ValueError("Incompatible model, preprocessing, code or encoder")
    selected = m["selected"]
    if (model.c, model.minimum, model.margin) != (
        selected["C"],
        selected["minimum"],
        selected["margin"],
    ):
        raise ValueError("Locked selection differs from model")
    for n, required in m["runtime_dependencies"].items():
        if version(n) != required:
            raise ValueError("Runtime dependency mismatch: " + n)
    if "navigation-policy.json" in checks:
        policy = NavigationPolicy.model_validate_json(
            (folder / "navigation-policy.json").read_bytes()
        )
        if (
            m["policy_sha256"] != checks["navigation-policy.json"]
            or m["policy_decision"] != policy.decision
        ):
            raise ValueError("Policy metadata mismatch")
        if policy.decision == "DRAFT" and (
            m.get("clinically_validated") or m.get("clinical_samples")
        ):
            raise ValueError("Draft package cannot claim clinical validation")
    return m
