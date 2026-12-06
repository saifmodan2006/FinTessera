"""Read ledger masters from a locally exported TallyPrime XML file."""

from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

from .ledger import LedgerError

MAX_EXPORT = 2 * 1024 * 1024


def ledger_export(path: Path, company: str):
    supplied_company = company.strip()
    if not supplied_company or len(supplied_company) > 120:
        raise LedgerError("Specify the company associated with this export")
    with path.open("rb") as file:
        raw = file.read(MAX_EXPORT + 1)
    if len(raw) > MAX_EXPORT:
        raise LedgerError("TallyPrime export exceeds 2 MiB", 413)
    try:
        text = raw.decode("utf-8-sig")
        if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper() or "\x00" in text:
            raise ValueError
        root = ElementTree.fromstring(text)
        if root.tag != "ENVELOPE" or root.findall(".//LINEERROR"):
            raise ValueError
        objects = root.findall(".//TALLYMESSAGE/LEDGER")
        if not 1 <= len(objects) <= 1000:
            raise ValueError
        ledgers = []
        seen = set()
        for node in objects:
            name = (node.get("NAME") or node.findtext("NAME") or "").strip()
            group = (node.findtext("PARENT") or "").strip()
            external = (node.findtext("GUID") or "").strip() or None
            if (not name or not group or len(name) > 160 or len(group) > 160
                    or (external and len(external) > 120) or name.casefold() in seen):
                raise ValueError
            seen.add(name.casefold())
            ledgers.append({"name": name, "parent_group": group, "external_id": external})
    except (ValueError, ElementTree.ParseError):
        raise LedgerError("Use a UTF-8 TallyPrime ledger-master XML export with unique names and parent groups") from None
    return {"connector": "tallyprime-xml", "company_label": supplied_company, "company_verification": "operator_supplied",
            "sha256": sha256(raw).hexdigest(), "ledgers": ledgers}
