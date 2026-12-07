"""Bounded local document extraction worker. Reads bytes on stdin and emits JSON."""

from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from pypdf import PdfReader


MAX_IMAGE = 2 * 1024 * 1024
MAX_PAGES = 8
MAX_TEXT = 12000


def ocr(path):
    binary = shutil.which("tesseract")
    if not binary:
        raise RuntimeError("Local OCR is unavailable. Install Tesseract with English training data.")
    try:
        result = subprocess.run([binary, str(path), "stdout", "-l", "eng", "--psm", "6"],
                                capture_output=True, check=True, timeout=4)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        raise ValueError("The local OCR engine could not read this page") from None
    return result.stdout.decode("utf-8", errors="replace")


def lines(value):
    return [re.sub(r"\s+", " ", line).strip()[:320] for line in value[:MAX_TEXT].splitlines()
            if line.strip()][:180]


def extract(raw, media, root):
    if media == "image/png" and raw.startswith(b"\x89PNG\r\n\x1a\n"):
        path = root / "source.png"
    elif media == "image/jpeg" and raw.startswith(b"\xff\xd8\xff"):
        path = root / "source.jpg"
    elif media == "application/pdf" and raw.startswith(b"%PDF-"):
        return pdf(raw, root)
    else:
        raise ValueError("Choose a PDF, PNG, or JPEG document")
    path.write_bytes(raw)
    return [{"page": 1, "method": "ocr", "lines": lines(ocr(path))}]


def pdf(raw, root):
    reader = PdfReader(BytesIO(raw), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= MAX_PAGES:
        raise ValueError("Use an unencrypted PDF with one to eight pages")
    output = []
    path = root / "source.pdf"
    for number, page in enumerate(reader.pages, 1):
        text = lines(page.extract_text(extraction_mode="layout") or "")
        method = "pdf-text"
        if not text:
            if number > 2:
                output.append({"page": number, "method": "unread", "lines": []})
                continue
            renderer = shutil.which("pdftoppm")
            if not renderer:
                raise RuntimeError("Scanned PDFs require Poppler and Tesseract")
            if not path.exists():
                path.write_bytes(raw)
            destination = root / f"page-{number}"
            try:
                subprocess.run([renderer, "-f", str(number), "-l", str(number), "-scale-to", "1800",
                                "-singlefile", "-png", str(path), str(destination)], capture_output=True,
                               check=True, timeout=3)
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
                raise ValueError("The local PDF renderer could not read this page") from None
            text, method = lines(ocr(destination.with_suffix(".png"))), "ocr"
        output.append({"page": number, "method": method, "lines": text})
    return output


def main():
    if os.name == "posix":
        import resource
        memory = 768 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_FSIZE, (12 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (9, 10))
    try:
        raw = sys.stdin.buffer.read(MAX_IMAGE + 1)
        if len(raw) > MAX_IMAGE:
            raise ValueError("Document exceeds 2 MiB")
        if sys.argv[1] in ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           "fintessera-invoice-workbook", "fintessera-statement-workbook"):
            # Executed by absolute path, so import the installed package explicitly.
            from spreadsheet import MEDIA, extract as workbook_extract, extract_accounting_rows

            result = {"bank_rows": workbook_extract(raw)} if sys.argv[1] == MEDIA else {
                "accounting_rows": extract_accounting_rows(raw, sys.argv[1])}
        elif sys.argv[1] == "fintessera-invoice-metadata":
            reader = PdfReader(BytesIO(raw), strict=True)
            if reader.is_encrypted or len(reader.pages) != 1:
                raise ValueError("Use a one-page unencrypted invoice PDF")
            text = (reader.metadata or {}).get("/FinTesseraInvoice", "")
            if not isinstance(text, str) or len(text) > 4096:
                raise ValueError("Invoice metadata must be a bounded JSON object")
            result = {"metadata": text}
        else:
            with TemporaryDirectory(prefix="fintessera-intake-") as temporary:
                result = {"pages": extract(raw, sys.argv[1], Path(temporary))}
    except RuntimeError as exc:
        result = {"unavailable": str(exc)}
    except ValueError as exc:
        result = {"error": str(exc) if type(exc) is ValueError else "The document cannot be read"}
    except Exception:
        result = {"error": "The document cannot be read"}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
