"""Check, export or install a trusted team specialty ZIP. Never activate a model."""

import argparse
import json
import shutil
import stat
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from app.ml.specialty_package import FILES, verify_folder

MAX_BYTES = 32 * 1024 * 1024


def export(folder, output):
    metadata = verify_folder(folder)
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        for name in sorted({"manifest.json", *metadata["files"]}):
            archive.write(folder / name, name)
    return metadata


def unpack(archive, folder, allowed=None):
    with ZipFile(archive) as z:
        entries = z.infolist()
        names = [e.filename for e in entries]
        if (
            len(names) != len(set(names))
            or sum(e.file_size for e in entries) > MAX_BYTES
        ):
            raise ValueError("Duplicate entries or oversized package")
        for entry in entries:
            p = PurePosixPath(entry.filename)
            if (
                p.is_absolute()
                or ".." in p.parts
                or "\\" in entry.filename
                or ":" in entry.filename
                or stat.S_ISLNK(entry.external_attr >> 16)
                or entry.is_dir()
                or (allowed is not None and entry.filename not in allowed)
            ):
                raise ValueError("Unsafe archive path or unsupported file")
            target = folder.joinpath(*p.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as source, target.open("xb") as dest:
                shutil.copyfileobj(source, dest)


def install(archive, root):
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        unpack(archive, stage, FILES | {"manifest.json"})
        m = verify_folder(stage)
        root.mkdir(parents=True, exist_ok=True)
        dest = root / m["release"]
        if dest.exists():
            existing = verify_folder(dest)
            if existing != m:
                raise ValueError("Existing release differs; overwrite refused")
            return dest
        portable = root / (".incoming-" + uuid4().hex)
        try:
            shutil.copytree(stage, portable)
            portable.rename(dest)
        finally:
            if portable.exists() and portable.resolve().parent == root.resolve():
                shutil.rmtree(portable)
        return dest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("check", "export", "install"))
    p.add_argument("source", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--root", type=Path, default=Path("artifacts/releases/specialty"))
    args = p.parse_args()
    try:
        if args.action == "check":
            m = verify_folder(args.source)
            print(json.dumps({"release": m["release"], "verified": True}))
        elif args.action == "export":
            if not args.output:
                p.error("--output is required")
            export(args.source, args.output)
            print(args.output)
        else:
            print(install(args.source, args.root))
    except (ValueError, OSError, KeyError) as exc:
        p.exit(
            1,
            f"Package rejected ({type(exc).__name__}); check integrity and compatibility.\n",
        )


if __name__ == "__main__":
    main()
