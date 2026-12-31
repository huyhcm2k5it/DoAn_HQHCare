"""Run the Compose AI profile using services/ai/.env after the owner env files."""

import argparse
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("check", "build", "up", "ps", "logs"),
        default="check",
        nargs="?",
    )
    args = parser.parse_args()
    files = [ROOT / "env" / (owner + ".env") for owner in ("quan", "huy", "hung")]
    files.append(ROOT / "services/ai/.env")
    process_env = dict(os.environ)
    command = ["docker", "compose"]
    for path in files:
        if not path.is_file():
            parser.error("Missing env file " + str(path.relative_to(ROOT)))
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            match = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
            if match:
                process_env.pop(match[1], None)
        command.extend(["--env-file", str(path)])
    command += ["-f", str(ROOT / "infra/compose/compose.yaml"), "--profile", "ai"]
    subprocess.run(
        command + ["config", "--quiet"], cwd=ROOT, env=process_env, check=True
    )
    actions = {
        "build": ["build", "ai"],
        "up": ["up", "-d", "--no-deps", "ai"],
        "ps": ["ps", "--all", "ai"],
        "logs": ["logs", "--tail", "60", "ai"],
    }
    if args.action != "check":
        subprocess.run(
            command + actions[args.action], cwd=ROOT, env=process_env, check=True
        )
    else:
        print(
            "Compose AI config valid. Service .env takes precedence over owner files."
        )


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        raise SystemExit("Compose AI command failed.")
