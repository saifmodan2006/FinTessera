from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
import re

from .ledger import LedgerError


FIELD = re.compile(r"^(name|description): (.+)$")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


PROCEDURES = {
    "advance-credit-review": ("ledger:read", "get_credit_balances"),
    "migration-verification": ("ledger:read", "verify_accounting_migration"),
    "bank-workbook-import": ("preparer", "bank workbook import"),
    "budget-variance": ("ledger:read", "get_budget_variance"),
    "cash-flow-verification": ("ledger:read", "get_cash_flow"),
    "cash-forecast-review": ("ledger:read", "get_cash_forecast"),
    "fixed-asset-review": ("ledger:read", "get_fixed_asset_report"),
    "inventory-valuation-review": ("ledger:read", "get_inventory_valuation"),
    "stripe-payout-review": ("ledger:read", "get_stripe_payout"),
    "foreign-invoice-quote": ("ledger:read", "quote_foreign_amount"),
    "foreign-settlement": ("preparer", "foreign settlement review and preparation"),
    "grouped-bank-review": ("preparer", "grouped bank matching"),
    "invoice-document-review": ("preparer", "document review and draft preparation"),
    "journal-entry": ("preparer", "journal draft preparation"),
    "mcp-journal-draft": ("journal:draft", "prepare_journal_draft"),
    "multi-company-review": ("browser session with a company read grant", "workspace company switch and report reads"),
    "payment-allocation": ("preparer", "payment draft preparation"),
    "voucher-readback-verification": ("ledger:read", "verify_posted_voucher"),
}


def bundle(root: Path):
    path = root / "bundle.json"
    if path.is_symlink() or path.is_junction():
        raise LedgerError("A linked skill bundle manifest is unsupported")
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_size > 4096:
        raise LedgerError("Invalid skill bundle manifest")
    try:
        value = json.loads(path.read_bytes())
    except (ValueError, RecursionError):
        raise LedgerError("Invalid skill bundle manifest") from None
    if (not isinstance(value, dict) or set(value) != {"format", "version", "requires_fintessera"}
            or value["format"] != "fintessera.skills/v1"
            or any(not isinstance(value[key], str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value[key])
                   for key in ("version", "requires_fintessera"))):
        raise LedgerError("Invalid skill bundle manifest")
    return value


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

def inspect(root: Path, name: str):
    files, record = contents(root, name)
    manifest = {path: sha256(raw).hexdigest() for path, raw in files.items()}
    fingerprint = sha256("".join(f"{key}:{value}" for key, value in sorted(manifest.items())).encode()).hexdigest()
    from .agents import AGENTS
    from .assistant import SKILLS

    checks = [agent for agent, skill in SKILLS.items() if skill == name and agent in AGENTS]
    procedure = PROCEDURES.get(name)
    metadata = bundle(root)
    return {**record, "sha256": fingerprint, "files": manifest, "execution": "documentation_only",
            "bundle_version": metadata.get("version"), "requires_fintessera": metadata.get("requires_fintessera"),
            "accounting_checks": checks,
            "procedure": {"permission": procedure[0], "tool": procedure[1]} if procedure else None,
            "check_permissions": ["ledger:read"] if checks else [], "skill_dependencies": []}


def contents(root: Path, name: str):
    """Read only the manifest, example and test documentation."""
    if not NAME.fullmatch(name) or not 1 <= len(name) <= 64:
        raise LedgerError("Provide a supported skill name")
    records = {item["name"]: item for item in discover(root)}
    if name not in records:
        raise LedgerError("Skill not found", 404)
    origin = root / name
    if root.is_symlink() or root.is_junction() or origin.is_symlink() or origin.is_junction():
        raise LedgerError("Linked skill folders are unsupported")
    if {path.name for path in origin.iterdir()} != {"SKILL.md", "examples", "tests"}:
        raise LedgerError("Only the documented skill files can be managed")
    files = {}
    for relative in ("SKILL.md", "examples/example.md", "tests/cases.md"):
        file = origin / relative
        if file.is_symlink() or file.parent.is_symlink() or file.parent.is_junction():
            raise LedgerError("Linked skill content is unsupported")
        if not file.is_file() or file.stat().st_size > 32768:
            raise LedgerError("The skill documentation is incomplete or too large")
        if file.parent != origin and {item.name for item in file.parent.iterdir()} != {file.name}:
            raise LedgerError("Unexpected files in skill folder")
        files[relative] = file.read_bytes()
    return files, records[name]


def install(root: Path, name: str, target: Path, expected=None, expected_version=None):
    if target.is_symlink() or target.is_junction():
        raise LedgerError("Use a normal installation directory")
    files, _ = contents(root, name)
    metadata = bundle(root)
    manifest = {path: sha256(raw).hexdigest() for path, raw in files.items()}
    fingerprint = sha256("".join(f"{key}:{value}" for key, value in sorted(manifest.items())).encode()).hexdigest()
    if expected_version is not None and (expected is None or expected_version != metadata.get("version")):
        raise LedgerError("Use the matching FinTessera version and a reviewed SHA-256 pin", 409)
    if metadata and metadata["requires_fintessera"] != version("fintessera"):
        raise LedgerError("The skills bundle requires a different FinTessera version", 409)
    if expected is not None and fingerprint != expected:
        raise LedgerError("The reviewed skill fingerprint does not match", 409)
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
    return {"name": name, "installed": str(installed), "files": list(files), "sha256": fingerprint,
            "bundle_version": metadata.get("version")}


def remove(target: Path, name: str, expected: str):
    record = inspect(target, name)
    if record["sha256"] != expected:
        raise LedgerError("The installed documents differ from the reviewed fingerprint", 409)
    installed = target / name
    staging = Path(mkdtemp(prefix=".stage-skill-", dir=target))
    staged = staging / name
    try:
        installed.rename(staged)
        try:
            if inspect(staging, name)["sha256"] != expected:
                raise LedgerError("The installed documents changed during removal", 409)
        except (OSError, LedgerError):
            staged.rename(installed)
            raise
        for relative in record["files"]:
            (staged / relative).unlink()
        (staged / "examples").rmdir()
        (staged / "tests").rmdir()
        staged.rmdir()
    finally:
        if not staged.exists():
            staging.rmdir()
    return {"name": name, "removed": str(installed), "sha256": expected}
