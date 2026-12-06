from pathlib import Path
from tempfile import TemporaryDirectory
import re

from .ledger import LedgerError


FIELD = re.compile(r"^(name|description): (.+)$")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def discover(root: Path):
    if not root.is_dir():
        raise LedgerError("The skill directory is unavailable")
    records = []
    for folder in sorted(root.iterdir()):
        manifest = folder / "SKILL.md"
        if not manifest.is_file():
            continue
        if manifest.stat().st_size > 32768 or manifest.is_symlink() or folder.is_symlink():
            raise LedgerError(f"Unsafe manifest for {folder.name}")
        segments = manifest.read_text(encoding="utf-8").split("---\n", maxsplit=2)
        if len(segments) != 3 or segments[0]:
            raise LedgerError(f"Invalid frontmatter for {folder.name}")
        fields = {}
        for line in segments[1].splitlines():
            match = FIELD.fullmatch(line)
            if match is None or match[1] in fields:
                raise LedgerError(f"Unsupported or duplicate frontmatter field in {folder.name}")
            fields[match[1]] = match[2]
        if (fields.get("name") != folder.name or not NAME.fullmatch(folder.name)
                or not 1 <= len(folder.name) <= 64 or not 1 <= len(fields.get("description", "")) <= 1024
                or not segments[2].strip()):
            raise LedgerError(f"Invalid skill manifest for {folder.name}")
        records.append(fields)
    return records

def install(root: Path, name: str, target: Path):
    """Install a local documentation-only skill into an operator-selected directory."""
    if not NAME.fullmatch(name) or not 1 <= len(name) <= 64:
        raise LedgerError("Provide a supported skill name")
    records = {item["name"]: item for item in discover(root)}
    if name not in records:
        raise LedgerError("Skill not found", 404)
    if target.is_symlink() or target.is_junction():
        raise LedgerError("Use a normal installation directory")
    origin = root / name
    if origin.is_junction():
        raise LedgerError("Linked skill folders are unsupported")
    files = {}
    for relative in ("SKILL.md", "examples/example.md", "tests/cases.md"):
        file = origin / relative
        if file.is_symlink() or file.parent.is_symlink() or file.parent.is_junction():
            raise LedgerError("Linked skill content is unsupported")
        if not file.is_file() or file.stat().st_size > 32768:
            raise LedgerError("The skill documentation is incomplete or too large")
        files[relative] = file.read_bytes()
    target.mkdir(parents=True, exist_ok=True)
    installed = target / name
    if installed.exists() or installed.is_symlink():
        raise LedgerError("The target skill directory already exists", 409)
    with TemporaryDirectory(prefix=".stage-skill-", dir=target) as staging:
        staged = Path(staging) / name
        for relative, raw in files.items():
            path = staged / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        staged.rename(installed)
    return {"name": name, "installed": str(installed), "files": list(files)}
