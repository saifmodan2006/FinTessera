"""Build local preview artifacts, checksums and dependency inventories."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def command(*args, output=None):
    if output:
        with output.open("wb") as destination:
            subprocess.run(args, cwd=ROOT, stdout=destination, check=True)
    else:
        subprocess.run(args, cwd=ROOT, check=True)


def bundle(version, out):
    with tarfile.open(out / f"fintessera-skills-{version}.tar.gz", "w:gz") as archive:
        archive.add(ROOT / "skills", arcname="skills")
        archive.add(ROOT / "LICENSE", arcname="LICENSE")
        archive.add(ROOT / "THIRD_PARTY_NOTICES.md", arcname="THIRD_PARTY_NOTICES.md")
    if (ROOT / "industry-packs").is_dir():
        with tarfile.open(out / f"fintessera-industry-packs-{version}.tar.gz", "w:gz") as archive:
            archive.add(ROOT / "industry-packs", arcname="industry-packs")
            archive.add(ROOT / "LICENSE", arcname="LICENSE")
    with ZipFile(out / f"fintessera-mcp-{version}.zip", "w", ZIP_DEFLATED) as archive:
        archive.write(out / f"fintessera-{version}-py3-none-any.whl", f"fintessera-{version}-py3-none-any.whl")
        archive.write(ROOT / "requirements.lock", "requirements.lock")
        archive.write(ROOT / "examples/mcp.json", "examples/mcp.json")
        archive.write(ROOT / "docs/MCP-PREVIEW.md", "README.md")
        archive.write(ROOT / "docs/MCP-OAUTH.md", "remote-authorization.md")
        archive.write(ROOT / "docs/RELIABILITY-0.5.md", "client-setup.md")
        archive.write(ROOT / "LICENSE", "LICENSE")


def manifest(out, version):
    identity = subprocess.check_output(("git", "rev-parse", "HEAD"), cwd=ROOT, text=True).strip()
    clean = not subprocess.check_output(("git", "status", "--porcelain"), cwd=ROOT, text=True).strip()
    metadata = {"version": version, "commit": identity, "working_tree_clean_at_build": clean,
                "publication": "local artifacts", "sbom_scopes": ["pinned Python requirements", "web runtime lock"]}
    (out / "BUILD-METADATA.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    rows = [f"{sha256(path.read_bytes()).hexdigest()}  {path.name}" for path in sorted(out.iterdir())
            if path.is_file() and path.name != "SHA256SUMS"]
    (out / "SHA256SUMS").write_text("\n".join(rows) + "\n", encoding="utf-8")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, help="Write to a new directory to preserve earlier release artifacts")
    parser.add_argument("--evidence", type=Path, action="append", default=[])
    parser.add_argument("--include-n8n", action="store_true", help="Package the native node with its build dependencies installed")
    args = parser.parse_args()
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    target = args.output_dir or ROOT / "dist" / version
    target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    npm = shutil.which("npm.cmd") if sys.platform == "win32" else shutil.which("npm")
    if not npm:
        raise SystemExit("npm is required")
    command(sys.executable, "-m", "build", "--outdir", str(target))
    command(npm, "pack", "./packages/sdk", "--pack-destination", str(target))
    if args.include_n8n:
        command(npm, "pack", "./extensions/n8n", "--pack-destination", str(target))
    command("git", "archive", "--format=zip", f"--prefix=fintessera-{version}/",
            f"--output={target / f'fintessera-source-{version}.zip'}", "HEAD")
    bundle(version, target)
    command(sys.executable, "-m", "pip_audit", "-r", "requirements.lock", "--disable-pip", "--no-deps",
            "--format", "cyclonedx-json", "--output", str(target / "python-runtime.cdx.json"))
    command(npm, "sbom", "--prefix", "apps/web", "--package-lock-only", "--omit=dev", "--sbom-format", "cyclonedx",
            output=target / "web-runtime.cdx.json")
    if not args.evidence:
        for name in (f"golden-{version}.json", f"benchmark-{version}.json",
                     f"assistant-holdout-{version}.json", f"assistant-reliability-{version}.json",
                     f"close-preparation-holdout-{version}.json",
                     f"controls-and-evidence-holdout-{version}.json", f"industry-holdout-{version}.json",
                     f"assistant-deterministic-{version}.json", f"assistant-ollama-{version}.json",
                     f"assistant-compatible-{version}.json", f"erpnext-sandbox-{version}.json"):
            src = ROOT / "dist" / name
            if src.is_file():
                shutil.copyfile(src, target / name)
    for source in args.evidence:
        destination = target / source.name
        if destination.exists():
            raise SystemExit(f"Evidence filename already exists in release directory: {source.name}")
        shutil.copyfile(source, destination)
    manifest(target, version)
    print(f"Prepared local preview artifacts at {target}")


if __name__ == "__main__":
    main()
