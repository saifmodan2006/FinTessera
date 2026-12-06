"""Generate the standard PDF invoice used by document review browser tests."""

from pathlib import Path


def main():
    chunks = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    rows = ["Invoice Number: REV-0000000000000", "Invoice Date: 08/07/2026", "Supplier: Copper Finch Studio",
            "Customer: Riverstone Studio", "Taxable Amount: 200.00", "Total GST: 36.00", "Grand Total: INR 236.00"]
    content = ("BT /F1 20 Tf 48 736 Td 31 TL " + " ".join(f"({row}) Tj T*" for row in rows) + " ET").encode()
    chunks.append(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream")
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, data in enumerate(chunks, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode() + data + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(chunks) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size {len(chunks) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    target = Path(__file__).resolve().parents[1] / "fixtures" / "invoice-layout.pdf"
    target.write_bytes(pdf)


if __name__ == "__main__":
    main()
