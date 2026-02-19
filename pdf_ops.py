from __future__ import annotations

import io
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError

import fitz  # PyMuPDF

import os
import tempfile
from typing import Iterable

from PIL import Image
import pytesseract



class PDFOpError(Exception):
    pass


def _read_pdf_bytes(data: bytes, password: Optional[str] = None) -> PdfReader:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            if not password:
                raise PDFOpError("PDF is encrypted. Provide a password.")
            ok = reader.decrypt(password)
            if ok == 0:
                raise PDFOpError("Incorrect password for encrypted PDF.")
        return reader
    except PdfReadError as e:
        raise PDFOpError(f"Failed to read PDF: {e}") from e
    except Exception as e:
        raise PDFOpError(f"Failed to read PDF: {e}") from e


def _writer_to_bytes(writer: PdfWriter) -> bytes:
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def page_count(pdf_bytes: bytes, password: Optional[str] = None) -> int:
    r = _read_pdf_bytes(pdf_bytes, password=password)
    return len(r.pages)


def merge_pdfs(pdfs: List[Tuple[str, bytes]], passwords: Optional[Dict[str, str]] = None) -> bytes:
    """
    pdfs: list of (filename, bytes) in desired order
    passwords: optional mapping filename->password (for encrypted inputs)
    """
    passwords = passwords or {}
    writer = PdfWriter()

    for name, data in pdfs:
        reader = _read_pdf_bytes(data, password=passwords.get(name))
        for p in reader.pages:
            writer.add_page(p)

    return _writer_to_bytes(writer)


def extract_pages(
    pdf_bytes: bytes,
    pages_1based: List[int],
    password: Optional[str] = None,
) -> bytes:
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)
    writer = PdfWriter()

    seen = []
    for p in pages_1based:
        if p < 1 or p > n:
            raise PDFOpError(f"Page {p} out of range (1..{n})")
        if p not in seen:
            seen.append(p)

    for p in seen:
        writer.add_page(reader.pages[p - 1])

    return _writer_to_bytes(writer)


def delete_pages(
    pdf_bytes: bytes,
    delete_1based: List[int],
    password: Optional[str] = None,
) -> bytes:
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)
    delete_set = set()

    for p in delete_1based:
        if p < 1 or p > n:
            raise PDFOpError(f"Page {p} out of range (1..{n})")
        delete_set.add(p)

    writer = PdfWriter()
    for i in range(1, n + 1):
        if i not in delete_set:
            writer.add_page(reader.pages[i - 1])

    return _writer_to_bytes(writer)


def reorder_pages(
    pdf_bytes: bytes,
    new_order_1based: List[int],
    password: Optional[str] = None,
) -> bytes:
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)

    if len(new_order_1based) != n:
        raise PDFOpError(f"New order must contain exactly {n} pages.")

    if set(new_order_1based) != set(range(1, n + 1)):
        raise PDFOpError("New order must be a permutation of all pages exactly once.")

    writer = PdfWriter()
    for p in new_order_1based:
        writer.add_page(reader.pages[p - 1])

    return _writer_to_bytes(writer)


def split_all_pages(
    pdf_bytes: bytes,
    password: Optional[str] = None,
) -> List[Tuple[str, bytes]]:
    """
    Returns list of (suggested_filename, pdf_bytes_for_single_page)
    """
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)
    outputs: List[Tuple[str, bytes]] = []

    for i in range(n):
        w = PdfWriter()
        w.add_page(reader.pages[i])
        outputs.append((f"page_{i+1:04d}.pdf", _writer_to_bytes(w)))

    return outputs


def split_by_ranges(
    pdf_bytes: bytes,
    ranges_1based: List[Tuple[int, int]],
    password: Optional[str] = None,
) -> List[Tuple[str, bytes]]:
    """
    ranges_1based: list of (start, end) inclusive, 1-based
    """
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)
    outputs: List[Tuple[str, bytes]] = []

    for idx, (a, b) in enumerate(ranges_1based, start=1):
        if a < 1 or b < 1 or a > n or b > n or a > b:
            raise PDFOpError(f"Invalid range {a}-{b} for PDF with {n} pages.")
        w = PdfWriter()
        for p in range(a, b + 1):
            w.add_page(reader.pages[p - 1])
        outputs.append((f"part_{idx:02d}_{a:04d}-{b:04d}.pdf", _writer_to_bytes(w)))

    return outputs


def rotate_pages(
    pdf_bytes: bytes,
    rotation_degrees: int,
    pages_1based: Optional[List[int]] = None,
    password: Optional[str] = None,
) -> bytes:
    if rotation_degrees not in (90, 180, 270, -90, -180, -270):
        raise PDFOpError("Rotation must be one of 90/180/270 (or negative equivalents).")

    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)

    target = set(pages_1based) if pages_1based else set(range(1, n + 1))
    for p in target:
        if p < 1 or p > n:
            raise PDFOpError(f"Page {p} out of range (1..{n})")

    writer = PdfWriter()
    for i in range(1, n + 1):
        page = reader.pages[i - 1]
        if i in target:
            page.rotate(rotation_degrees)
        writer.add_page(page)

    return _writer_to_bytes(writer)


def get_metadata(pdf_bytes: bytes, password: Optional[str] = None) -> Dict[str, str]:
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    meta = reader.metadata or {}
    out = {}
    for k, v in meta.items():
        out[str(k)] = "" if v is None else str(v)
    return out


def set_metadata(
    pdf_bytes: bytes,
    updates: Dict[str, str],
    password: Optional[str] = None,
) -> bytes:
    """
    updates keys should be PDF info keys like:
      /Title /Author /Subject /Keywords /Creator /Producer
    """
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    writer = PdfWriter()
    for p in reader.pages:
        writer.add_page(p)

    # preserve original meta, then update
    meta = dict(reader.metadata or {})
    for k, v in updates.items():
        if not k.startswith("/"):
            k = "/" + k
        meta[k] = v
    writer.add_metadata(meta)
    return _writer_to_bytes(writer)


def encrypt_pdf(
    pdf_bytes: bytes,
    user_password: str,
    owner_password: Optional[str] = None,
    password: Optional[str] = None,
) -> bytes:
    if not user_password:
        raise PDFOpError("User password cannot be empty.")
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    writer = PdfWriter()
    for p in reader.pages:
        writer.add_page(p)
    writer.encrypt(user_password=user_password, owner_password=owner_password)
    return _writer_to_bytes(writer)


def decrypt_pdf(
    pdf_bytes: bytes,
    password: str,
) -> bytes:
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    writer = PdfWriter()
    for p in reader.pages:
        writer.add_page(p)
    return _writer_to_bytes(writer)


def watermark_pdf(
    base_pdf_bytes: bytes,
    watermark_pdf_bytes: bytes,
    watermark_page_1based: int = 1,
    password_base: Optional[str] = None,
    password_watermark: Optional[str] = None,
) -> bytes:
    base = _read_pdf_bytes(base_pdf_bytes, password=password_base)
    wm = _read_pdf_bytes(watermark_pdf_bytes, password=password_watermark)

    if watermark_page_1based < 1 or watermark_page_1based > len(wm.pages):
        raise PDFOpError(f"Watermark page out of range (1..{len(wm.pages)})")

    wm_page = wm.pages[watermark_page_1based - 1]

    writer = PdfWriter()
    for p in base.pages:
        # overlay watermark on each page
        p.merge_page(wm_page)
        writer.add_page(p)

    return _writer_to_bytes(writer)


def add_text_stamp(
    pdf_bytes: bytes,
    text: str,
    font_size: int = 12,
    x: float = 36,
    y: float = 36,
    opacity: float = 0.6,
    password: Optional[str] = None,
) -> bytes:
    """
    Uses PyMuPDF for reliable text drawing.
    Coordinates are in points; (0,0) is top-left in PyMuPDF.
    """
    if not text.strip():
        raise PDFOpError("Text cannot be empty.")

    # open with PyMuPDF
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            raise PDFOpError("PDF is encrypted. Provide a password.")
        ok = doc.authenticate(password)
        if not ok:
            raise PDFOpError("Incorrect password for encrypted PDF.")

    for page in doc:
        # draw text with opacity
        # PyMuPDF uses a Shape for opacity
        shape = page.new_shape()
        shape.insert_text((x, y), text, fontsize=font_size)
        shape.commit(opacity=max(0.0, min(1.0, opacity)))

    out = doc.tobytes()  # bytes
    doc.close()
    return out


def compress_pdf_best_effort(pdf_bytes: bytes, password: str | None = None) -> bytes:
    """
    Best-effort size reduction using PyMuPDF supported save options.
    NOTE: Linearization/Fast-Web-View is no longer supported by PyMuPDF.
    """
    import fitz
    import io

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")

    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    out = io.BytesIO()
    try:
        # Supported optimization flags (no linearization)
        doc.save(
            out,
            garbage=4,          # cleanup
            deflate=True,       # compress streams
            clean=True,         # sanitize/repair
            pretty=False,       # smaller
            incremental=False,  # full rewrite for max cleanup
            # linear=True,      # ❌ removed/unsupported in newer PyMuPDF
        )
        return out.getvalue()
    finally:
        doc.close()


def render_page_thumbnails(
    pdf_bytes: bytes,
    password: str | None = None,
    max_dim: int = 260,
    dpi: int = 96,
) -> list[tuple[int, bytes]]:
    """
    Returns list of (page_1based, png_bytes) thumbnails.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            raise PDFOpError("Incorrect password for encrypted PDF.")

    out: list[tuple[int, bytes]] = []
    for i in range(len(doc)):
        page = doc[i]
        pix = page.get_pixmap(dpi=dpi, alpha=False)

        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

        # scale down while preserving aspect ratio
        w, h = img.size
        scale = min(max_dim / max(w, h), 1.0)
        if scale < 1.0:
            img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        out.append((i + 1, buf.getvalue()))

    doc.close()
    return out

def ocr_to_searchable_pdf(
    pdf_bytes: bytes,
    password: str | None = None,
    lang: str = "eng",
    dpi: int = 300,
) -> bytes:
    """
    Convert a scanned PDF into a searchable PDF using Tesseract.
    Uses pytesseract's supported API.
    """
    import io
    import fitz
    from PIL import Image
    import pytesseract
    from pypdf import PdfReader, PdfWriter

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")

    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    writer = PdfWriter()

    for i in range(len(doc)):
        page = doc[i]

        # Render page to image
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        # OCR → searchable PDF page (bytes)
        pdf_bytes_page = pytesseract.image_to_pdf_or_hocr(
            img,
            extension="pdf",
            lang=lang,
        )

        # Read generated one-page PDF and append
        reader = PdfReader(io.BytesIO(pdf_bytes_page))
        writer.add_page(reader.pages[0])

    doc.close()

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def pdf_to_images(
    pdf_bytes: bytes,
    format: str = "png",
    dpi: int = 150,
    pages: list[int] | None = None,
    password: str | None = None,
) -> list[tuple[str, bytes]]:
    """
    Convert PDF pages to images.
    pages: 1-based list of pages to convert; None = all pages.
    Returns list of (filename, image_bytes) pairs.
    """
    fmt = format.lower().strip()
    if fmt not in ("png", "jpg", "jpeg"):
        raise PDFOpError(f"Unsupported image format: {fmt}")
    pil_fmt = "PNG" if fmt == "png" else "JPEG"
    ext = "png" if fmt == "png" else "jpg"

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    n = len(doc)
    if pages is not None:
        for p in pages:
            if p < 1 or p > n:
                doc.close()
                raise PDFOpError(f"Page {p} out of range (1..{n})")
        target = pages
    else:
        target = list(range(1, n + 1))

    out: list[tuple[str, bytes]] = []
    for p in target:
        page = doc[p - 1]
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        buf = io.BytesIO()
        img.save(buf, format=pil_fmt, optimize=True)
        out.append((f"page_{p:04d}.{ext}", buf.getvalue()))

    doc.close()
    return out


def images_to_pdf(
    images: list[tuple[str, bytes]],
    page_size: str = "auto",
) -> bytes:
    """
    Convert images to a PDF.
    page_size: "auto" (match image), "a4", or "letter".
    """
    if not images:
        raise PDFOpError("No images provided.")

    doc = fitz.open()

    for name, img_bytes in images:
        # Open image to get dimensions
        pil_img = Image.open(io.BytesIO(img_bytes))
        img_w, img_h = pil_img.size
        pil_img.close()

        if page_size == "auto":
            # Page matches image size (pixels -> points at 72 dpi)
            page_w = img_w * 72 / 96  # assume 96 dpi screen
            page_h = img_h * 72 / 96
        elif page_size.lower() == "a4":
            page_w, page_h = fitz.paper_size("a4")
        elif page_size.lower() == "letter":
            page_w, page_h = fitz.paper_size("letter")
        else:
            raise PDFOpError(f"Unknown page size: {page_size}")

        page = doc.new_page(width=page_w, height=page_h)

        if page_size == "auto":
            rect = fitz.Rect(0, 0, page_w, page_h)
        else:
            # Center image, scale to fit preserving aspect ratio
            margin = 36
            avail_w = page_w - 2 * margin
            avail_h = page_h - 2 * margin
            scale = min(avail_w / (img_w * 72 / 96), avail_h / (img_h * 72 / 96), 1.0)
            scaled_w = img_w * 72 / 96 * scale
            scaled_h = img_h * 72 / 96 * scale
            x0 = (page_w - scaled_w) / 2
            y0 = (page_h - scaled_h) / 2
            rect = fitz.Rect(x0, y0, x0 + scaled_w, y0 + scaled_h)

        page.insert_image(rect, stream=img_bytes)

    out_bytes = doc.tobytes()
    doc.close()
    return out_bytes


def extract_text(
    pdf_bytes: bytes,
    password: str | None = None,
    pages: list[int] | None = None,
) -> list[tuple[int, str]]:
    """
    Extract text from PDF pages.
    pages: 1-based list; None = all pages.
    Returns list of (page_1based, text) pairs.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    n = len(doc)
    if pages is not None:
        for p in pages:
            if p < 1 or p > n:
                doc.close()
                raise PDFOpError(f"Page {p} out of range (1..{n})")
        target = pages
    else:
        target = list(range(1, n + 1))

    out: list[tuple[int, str]] = []
    for p in target:
        page = doc[p - 1]
        text = page.get_text("text")
        out.append((p, text))

    doc.close()
    return out


def insert_pages(
    pdf_bytes: bytes,
    insert_after: int,
    source_bytes: bytes | None = None,
    source_pages: list[int] | None = None,
    count: int = 1,
    password: str | None = None,
    source_password: str | None = None,
) -> bytes:
    """
    Insert pages into a PDF.
    insert_after: 0 = before first page.
    source_bytes=None: insert blank pages (count determines how many).
    source_bytes provided: insert pages from source PDF (source_pages 1-based, None=all).
    """
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)

    if insert_after < 0 or insert_after > n:
        raise PDFOpError(f"Insert position must be 0..{n} (got {insert_after})")

    writer = PdfWriter()

    # Add pages before insertion point
    for i in range(insert_after):
        writer.add_page(reader.pages[i])

    if source_bytes is None:
        # Insert blank pages
        first_page = reader.pages[0]
        w = first_page.mediabox.width
        h = first_page.mediabox.height
        for _ in range(count):
            writer.add_blank_page(width=w, height=h)
    else:
        # Insert from source PDF
        src_reader = _read_pdf_bytes(source_bytes, password=source_password)
        sn = len(src_reader.pages)
        if source_pages is not None:
            for p in source_pages:
                if p < 1 or p > sn:
                    raise PDFOpError(f"Source page {p} out of range (1..{sn})")
            targets = source_pages
        else:
            targets = list(range(1, sn + 1))
        for p in targets:
            writer.add_page(src_reader.pages[p - 1])

    # Add remaining pages after insertion point
    for i in range(insert_after, n):
        writer.add_page(reader.pages[i])

    return _writer_to_bytes(writer)


def add_page_numbers(
    pdf_bytes: bytes,
    position: str = "bottom-center",
    format_str: str = "Page {n} of {total}",
    font_size: int = 10,
    margin: float = 36,
    start_num: int = 1,
    password: str | None = None,
) -> bytes:
    """
    Add page numbers to every page.
    position: bottom-center, bottom-left, bottom-right, top-center, top-left, top-right.
    format_str: uses {n} for current page number, {total} for total pages.
    """
    valid_positions = {
        "bottom-center", "bottom-left", "bottom-right",
        "top-center", "top-left", "top-right",
    }
    if position not in valid_positions:
        raise PDFOpError(f"Invalid position: {position}. Use one of {valid_positions}")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    total = len(doc)
    for i in range(total):
        page = doc[i]
        rect = page.rect
        num = start_num + i
        text = format_str.replace("{n}", str(num)).replace("{total}", str(total))

        text_len = fitz.get_text_length(text, fontsize=font_size)

        # Calculate position
        vert, horiz = position.split("-")
        if vert == "bottom":
            y = rect.height - margin
        else:
            y = margin + font_size

        if horiz == "left":
            x = margin
        elif horiz == "right":
            x = rect.width - margin - text_len
        else:  # center
            x = (rect.width - text_len) / 2

        shape = page.new_shape()
        shape.insert_text((x, y), text, fontsize=font_size)
        shape.commit()

    out = doc.tobytes()
    doc.close()
    return out


def list_form_fields(pdf_bytes: bytes, password: str | None = None) -> dict[str, str]:
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    fields = reader.get_fields() or {}
    out: dict[str, str] = {}
    for name, meta in fields.items():
        val = meta.get("/V")
        out[str(name)] = "" if val is None else str(val)
    return out


def fill_form_fields(
    pdf_bytes: bytes,
    values: dict[str, str],
    password: str | None = None,
    flatten: bool = False,
) -> bytes:
    """
    Fill AcroForm fields with provided values.
    Optionally flatten the form.
    """
    reader = PdfReader(io.BytesIO(pdf_bytes))

    if reader.is_encrypted:
        if not password:
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not reader.decrypt(password):
            raise PDFOpError("Incorrect password.")

    writer = PdfWriter()
    writer.append(reader)

    # Fill values
    for page in writer.pages:
        writer.update_page_form_field_values(page, values)

    if flatten:
        # Remove AcroForm so fields become static
        if "/AcroForm" in writer._root_object:
            writer._root_object.pop("/AcroForm")

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()
