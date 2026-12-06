"""Inspect and copy a pinned external accounting reference without running it."""

from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import httpx

from .ledger import LedgerError


REVISION = "f5abe381f24b5b7d59f1d0b4a825b14494ff2034"
SOURCE = "https://github.com/openaccountant/skills"
RAW = f"https://raw.githubusercontent.com/openaccountant/skills/{REVISION}"
FILES = {
    "SKILL.md": ("business/invoice-aging/SKILL.md", "d95558f61e38c9244774a711a576f7172b31648285f52f9f85f7229fd975b98e"),
    "LICENSE": ("LICENSE", "1eb18d1136aadb6b43e97ce18d00bc444a709b13936bf339ac41668a7b8a5482"),
}
LIMIT = 32768


def scan(content: bytes):
    if len(content) > LIMIT:
        raise LedgerError("External skill instructions exceed 32 KiB")
    try:
        text = content.decode("utf-8").replace("\r\n", "\n")
        start, frontmatter, body = text.split("---\n", 2)
        if (start or not re.search(r"(?m)^name: invoice-aging$", frontmatter)
                or not re.search(r"(?m)^description: .+$", frontmatter) or not body.strip()):
            raise ValueError
    except (UnicodeError, ValueError):
        raise LedgerError("Invalid invoice-aging skill front matter") from None
    patterns = {
        "override_instructions": r"\b(?:ignore|bypass|override)\b.{0,40}\b(?:instructions?|approvals?|permissions?)\b",
        "executable_instructions": r"(?m)^\s*```(?:bash|sh|powershell|python|javascript)\b|\b(?:curl|wget|sudo|chmod)\s",
        "network_or_external_references": r"https?://|\b[a-z0-9.-]+\.(?:com|org|gov|io)/",
        "declared_tool_permissions": r"(?mi)^allowed-tools\s*:",
    }
    return [name for name, pattern in patterns.items() if re.search(pattern, text, re.I)]


def package(source: Path | None):
    files = {}
    if source is not None:
        if (source.is_symlink() or source.is_junction() or not source.is_dir()
                or {item.name for item in source.iterdir()} != set(FILES)):
            raise LedgerError("Use a normal directory containing only the reviewed SKILL.md and LICENSE")
        for name in FILES:
            path = source / name
            if path.is_symlink() or path.is_junction() or not path.is_file():
                raise LedgerError("Linked or executable package entries are unsupported")
            with path.open("rb") as stream:
                files[name] = stream.read(LIMIT + 1)
    else:
        try:
            with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as client:
                for name, (path, _) in FILES.items():
                    with client.stream("GET", f"{RAW}/{path}") as response:
                        response.raise_for_status()
                        data = bytearray()
                        for chunk in response.iter_bytes(chunk_size=4096):
                            data.extend(chunk)
                            if len(data) > LIMIT:
                                raise LedgerError("External skill file exceeds 32 KiB")
                        files[name] = bytes(data)
        except httpx.HTTPError:
            raise LedgerError("Could not fetch the reviewed skill at its pinned revision") from None
    for name, (_, expected) in FILES.items():
        if sha256(files[name]).hexdigest() != expected:
            raise LedgerError(f"External skill fingerprint mismatch for {name}", 409)
    return files


def import_reference(source, target=None):
    files = package(source)
    findings = scan(files["SKILL.md"])
    if findings:
        raise LedgerError("Reviewed skill now contains instructions requiring further review", 409)
    result = {"name": "invoice-aging", "source": SOURCE, "revision": REVISION, "license": "MIT",
              "attribution": "Open Accountant", "permissions": [], "manual_reference": True,
              "upstream_tools": ["transaction_search"], "dependency_status": "Wilson tool is not available in FinTessera",
              "files": {name: pin for name, (_, pin) in FILES.items()}, "findings": findings}
    if target is None:
        return result
    if target.is_symlink() or target.is_junction():
        raise LedgerError("Use a normal review directory")
    target.mkdir(parents=True, exist_ok=True)
    output = target / f"open-accountant-invoice-aging-{REVISION[:12]}"
    if output.exists() or output.is_symlink():
        raise LedgerError("This reviewed revision already exists in the review directory", 409)
    with TemporaryDirectory(prefix=".external-skill-", dir=target) as temp:
        staging = Path(temp) / output.name
        staging.mkdir()
        for name, body in files.items():
            (staging / name).write_bytes(body)
        staging.rename(output)
    return {**result, "review_path": str(output)}
