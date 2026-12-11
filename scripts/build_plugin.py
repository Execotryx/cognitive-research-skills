"""Build the ChatGPT Work and Antigravity ZIPs from the current Git commit."""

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


def write_archive(target, tree, *paths):
    # Archive a tree with a fixed timestamp so unrelated commits preserve the ZIP bytes.
    subprocess.run(
        ["git", "archive", "--format=zip", "-0", "--mtime=2000-01-01T00:00:00Z",
         f"--output={target}", tree, *paths],
        cwd=ROOT, env={**os.environ, "TZ": "UTC"}, check=True,
    )


def main():
    source, packaged = subprocess.check_output(
        ["git", "rev-parse", "HEAD:.agents/skills", "HEAD:skills"],
        cwd=ROOT, text=True,
    ).splitlines()
    if source != packaged:
        raise ValueError("The Antigravity skills/ tree differs from .agents/skills/. "
                         "Sync and commit the skill files before packaging.")

    DIST.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=DIST) as staging:
        work = Path(staging) / "cognitive-research.zip"
        agy = Path(staging) / "cognitive-research-antigravity.zip"
        write_archive(work, "HEAD:.agents", ".codex-plugin", "skills")
        validate_archive(work)
        write_archive(agy, "HEAD^{tree}", "plugin.json", "agents", "skills", "README.md")
        with ZipFile(work) as shared, ZipFile(agy) as bundle:
            expected = {p for p in shared.namelist() if p.startswith("skills/")}
            actual = {p for p in bundle.namelist() if p.startswith("skills/")}
            if actual != expected or any(bundle.read(p) != shared.read(p) for p in expected):
                raise ValueError("Packaged Antigravity skills differ from the shared skills")
            bundle.getinfo("plugin.json")
            bundle.getinfo("agents/research-investigator.md")
        for archive in (work, agy):
            archive.replace(DIST / archive.name)
            print(f"Validated dist/{archive.name}")


if __name__ == "__main__":
    main()
