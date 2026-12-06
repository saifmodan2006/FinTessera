from pathlib import Path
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
