"""Build and validate the upload ZIP from the current Git commit."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
MANIFEST = ".codex-plugin/plugin.json"


def validate_archive(path):
    with ZipFile(path) as archive:
        damaged = archive.testzip()
        if damaged is not None:
            raise ValueError(f"Damaged ZIP member: {damaged}")
        manifest = json.loads(archive.read(MANIFEST))
        interface = manifest["interface"]
        for field in ("displayName", "shortDescription", "longDescription", "developerName", "category"):
            value = interface.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{MANIFEST}: interface.{field} must be a nonblank string")
        if not isinstance(interface.get("capabilities"), list):
            raise ValueError(f"{MANIFEST}: interface.capabilities must be an array")
        archive.getinfo("skills/research-investigator/SKILL.md")


def main():
    DIST.mkdir(exist_ok=True)
    target = DIST / "cognitive-research.zip"
    with TemporaryDirectory(dir=DIST) as staging:
        candidate = Path(staging) / target.name
        # Fixed timestamps and stored entries keep identical inputs byte-for-byte stable.
        subprocess.run(
            ["git", "archive", "--format=zip", "-0", "--mtime=2000-01-01T00:00:00Z",
             f"--output={candidate}", "HEAD:.agents", ".codex-plugin", "skills"],
            cwd=ROOT, env={**os.environ, "TZ": "UTC"}, check=True,
        )
        validate_archive(candidate)
        candidate.replace(target)
    print(f"Validated {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
