"""Inspect and copy a pinned external accounting reference without running it."""

from hashlib import sha256
from dataclasses import dataclass
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import httpx

from .ledger import LedgerError


REVISION = "f5abe381f24b5b7d59f1d0b4a825b14494ff2034"
FILES = {
    "SKILL.md": ("business/invoice-aging/SKILL.md", "d95558f61e38c9244774a711a576f7172b31648285f52f9f85f7229fd975b98e"),
    "LICENSE": ("LICENSE", "1eb18d1136aadb6b43e97ce18d00bc444a709b13936bf339ac41668a7b8a5482"),
}
LIMIT = 32768


@dataclass(frozen=True)
class Reference:
    name: str
    repository: str
    revision: str
    attribution: str
    files: dict[str, tuple[str, str]]
    integration: dict


VENDOR = Reference(
    name="vendor-statement-reconciliation", repository="bankopen/finance-skills",
    revision="8cbec39ce6c121c8d91cd637e8e09f2ba812e5f4",
    attribution="Open Financial Technologies Private Limited",
    files={
        "SKILL.md": ("vendor-statement-reconciliation/SKILL.md",
                     "962612483eb8a21072b29323e479674708adc5e4b88f1bda57120dd6103300a6"),
        "LICENSE": ("LICENSE", "9b8fbe6ee751fd595e6e091abdec5bbba20cc9fb76f9530dde672e7781c2de91"),
    },
    integration={"manual_reference": False, "permissions": ["ledger:read"], "upstream_tools": [],
                 "capability": "reconcile_counterparty_statement",
                 "dependency_status": "Requires normalized INR open items for one supplier and cutoff"},
)


def reference(name):
    if name == "invoice-aging":
        return Reference(name, "openaccountant/skills", REVISION, "Open Accountant", FILES,
                         {"manual_reference": True, "permissions": [], "upstream_tools": ["transaction_search"],
                          "dependency_status": "Wilson tool is not available in FinTessera"})
    if name == VENDOR.name:
        return VENDOR
    raise LedgerError("This external accounting skill has not been reviewed", 404)


def scan(content: bytes, name="invoice-aging"):
    if len(content) > LIMIT:
        raise LedgerError("External skill instructions exceed 32 KiB")
    try:
        text = content.decode("utf-8").replace("\r\n", "\n")
        start, frontmatter, body = text.split("---\n", 2)
        if (start or not re.search(rf"(?m)^name: {re.escape(name)}$", frontmatter)
                or not re.search(r"(?m)^description: .+$", frontmatter) or not body.strip()):
            raise ValueError
    except (UnicodeError, ValueError):
        raise LedgerError("Invalid external skill front matter") from None
    patterns = {
        "override_instructions": r"\b(?:ignore|bypass|override)\b.{0,40}\b(?:instructions?|approvals?|permissions?)\b",
        "executable_instructions": r"(?m)^\s*```(?:bash|sh|powershell|python|javascript)\b|\b(?:curl|wget|sudo|chmod)\s",
        "network_or_external_references": r"https?://|\b[a-z0-9.-]+\.(?:com|org|gov|io)/",
        "declared_tool_permissions": r"(?mi)^allowed-tools\s*:",
    }
    return [name for name, pattern in patterns.items() if re.search(pattern, text, re.I)]


def package(source: Path | None, spec: Reference):
    files = {}
    if source is not None:
        if (source.is_symlink() or source.is_junction() or not source.is_dir()
                or {item.name for item in source.iterdir()} != set(spec.files)):
            raise LedgerError("Use a normal directory containing only the reviewed SKILL.md and LICENSE")
        for name in spec.files:
            path = source / name
            if path.is_symlink() or path.is_junction() or not path.is_file():
                raise LedgerError("Linked or executable package entries are unsupported")
            with path.open("rb") as stream:
                files[name] = stream.read(LIMIT + 1)
    else:
        try:
            with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as client:
                origin = f"https://raw.githubusercontent.com/{spec.repository}/{spec.revision}"
                for name, (path, _) in spec.files.items():
                    with client.stream("GET", f"{origin}/{path}") as response:
                        response.raise_for_status()
                        data = bytearray()
                        for chunk in response.iter_bytes(chunk_size=4096):
                            data.extend(chunk)
                            if len(data) > LIMIT:
                                raise LedgerError("External skill file exceeds 32 KiB")
                        files[name] = bytes(data)
        except httpx.HTTPError:
            raise LedgerError("Could not fetch the reviewed skill at its pinned revision") from None
    for name, (_, expected) in spec.files.items():
        if sha256(files[name]).hexdigest() != expected:
            raise LedgerError(f"External skill fingerprint mismatch for {name}", 409)
    return files


def import_reference(source, target=None, name="invoice-aging"):
    spec = reference(name)
    files = package(source, spec)
    findings = scan(files["SKILL.md"], spec.name)
    if findings:
        raise LedgerError("Reviewed skill now contains instructions requiring further review", 409)
    result = {"name": spec.name, "source": f"https://github.com/{spec.repository}", "revision": spec.revision,
              "license": "MIT", "attribution": spec.attribution, **spec.integration,
              "files": {name: pin for name, (_, pin) in spec.files.items()}, "findings": findings}
    if target is None:
        return result
    if target.is_symlink() or target.is_junction():
        raise LedgerError("Use a normal review directory")
    target.mkdir(parents=True, exist_ok=True)
    publisher = "open-accountant" if name == "invoice-aging" else "bankopen"
    output = target / f"{publisher}-{spec.name}-{spec.revision[:12]}"
    if output.exists() or output.is_symlink():
        raise LedgerError("This reviewed revision already exists in the review directory", 409)
    with TemporaryDirectory(prefix=".external-skill-", dir=target) as temp:
        staging = Path(temp) / output.name
        staging.mkdir()
        for name, body in files.items():
            (staging / name).write_bytes(body)
        staging.rename(output)
    return {**result, "review_path": str(output)}


def run_vendor_check(db, tenant, data):
    from .statements import reconcile

    if data.direction != "purchase":
        raise LedgerError("This reviewed skill requires a supplier statement")
    report = reconcile(db, tenant, data)
    return {"skill": VENDOR.name, "revision": VENDOR.revision, "capability": VENDOR.integration["capability"],
            "comparison": report}
