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

try:
    from docx import Document as DocxDocument
    from docx.shared import Inches, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    _HAS_DOCX = True
except ImportError:
    _HAS_DOCX = False

try:
    from pptx import Presentation
    from pptx.util import Inches as PptxInches, Pt as PptxPt, Emu
    _HAS_PPTX = True
except ImportError:
    _HAS_PPTX = False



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
    permissions: Optional[Dict[str, bool]] = None,
) -> bytes:
    if not user_password:
        raise PDFOpError("User password cannot be empty.")
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    writer = PdfWriter()
    for p in reader.pages:
        writer.add_page(p)

    from pypdf.constants import UserAccessPermissions as UAP
    perms_flag = 0
    if permissions:
        flag_map = {
            "print": UAP.PRINT,
            "copy": UAP.EXTRACT,
            "modify": UAP.MODIFY,
            "fill_form": UAP.FILL_FORM_FIELDS,
        }
        for key, flag in flag_map.items():
            if permissions.get(key, True):
                perms_flag |= flag
    else:
        perms_flag = UAP.PRINT | UAP.EXTRACT | UAP.MODIFY | UAP.FILL_FORM_FIELDS

    writer.encrypt(
        user_password=user_password,
        owner_password=owner_password,
        permissions_flag=perms_flag,
    )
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
    color: tuple[float, float, float] = (0, 0, 0),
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
        shape = page.new_shape()
        shape.insert_text((x, y), text, fontsize=font_size, color=color)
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
    color: tuple[float, float, float] = (0, 0, 0),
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
        shape.insert_text((x, y), text, fontsize=font_size, color=color)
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


def crop_pages(
    pdf_bytes: bytes,
    left: float,
    top: float,
    right: float,
    bottom: float,
    pages: list[int] | None = None,
    password: str | None = None,
) -> bytes:
    """
    Crop pages by setting cropbox with margin offsets (in points).
    pages: 1-based list; None = all pages.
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
        target = set(pages)
    else:
        target = set(range(1, n + 1))

    for i in range(n):
        if (i + 1) in target:
            page = doc[i]
            r = page.rect
            new_left = left
            new_top = top
            new_right = r.width - right
            new_bottom = r.height - bottom
            if new_left >= new_right or new_top >= new_bottom:
                doc.close()
                raise PDFOpError(
                    f"Crop margins too large for page {i + 1} "
                    f"({r.width:.0f}x{r.height:.0f} pt)"
                )
            page.set_cropbox(fitz.Rect(new_left, new_top, new_right, new_bottom))

    out = doc.tobytes()
    doc.close()
    return out


def redact_text(
    pdf_bytes: bytes,
    search_text: str,
    pages: list[int] | None = None,
    password: str | None = None,
) -> tuple[bytes, int]:
    """
    Redact (permanently remove) all occurrences of search_text.
    Returns (modified_pdf_bytes, count_of_redactions).
    """
    if not search_text.strip():
        raise PDFOpError("Search text cannot be empty.")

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
        target = set(pages)
    else:
        target = set(range(1, n + 1))

    total_redactions = 0
    for i in range(n):
        if (i + 1) in target:
            page = doc[i]
            hits = page.search_for(search_text)
            for rect in hits:
                page.add_redact_annot(rect, fill=(0, 0, 0))
                total_redactions += 1
            if hits:
                page.apply_redactions()

    out = doc.tobytes(garbage=4)
    doc.close()
    return out, total_redactions


def extract_embedded_images(
    pdf_bytes: bytes,
    password: str | None = None,
) -> list[tuple[str, bytes]]:
    """
    Extract all embedded images from a PDF.
    Returns list of (filename, image_bytes) pairs, deduplicated by xref.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    seen_xrefs: set[int] = set()
    results: list[tuple[str, bytes]] = []

    for i in range(len(doc)):
        page = doc[i]
        img_list = page.get_image_list(full=True)
        for img_info in img_list:
            xref = img_info[0]
            if xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)
            try:
                extracted = doc.extract_image(xref)
                if extracted:
                    ext = extracted.get("ext", "png")
                    img_bytes = extracted["image"]
                    results.append((f"image_{xref}.{ext}", img_bytes))
            except Exception:
                continue

    doc.close()
    return results


def get_bookmarks(
    pdf_bytes: bytes,
    password: str | None = None,
) -> list[list]:
    """
    Get table of contents / bookmarks.
    Returns [[level, title, page], ...].
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    toc = doc.get_toc()
    doc.close()
    return toc


def set_bookmarks(
    pdf_bytes: bytes,
    toc: list[list],
    password: str | None = None,
) -> bytes:
    """
    Set table of contents / bookmarks.
    toc: [[level, title, page], ...] where level starts at 1.
    """
    # Validate TOC structure
    if toc:
        if toc[0][0] != 1:
            raise PDFOpError("First bookmark must have level 1.")
        prev_level = 0
        for entry in toc:
            level = entry[0]
            if level < 1:
                raise PDFOpError(f"Bookmark level must be >= 1, got {level}.")
            if level > prev_level + 1:
                raise PDFOpError(
                    f"Bookmark level jumped from {prev_level} to {level}. "
                    f"Can only increment by 1."
                )
            prev_level = level

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    doc.set_toc(toc)
    out = doc.tobytes()
    doc.close()
    return out


def sanitize_pdf(
    pdf_bytes: bytes,
    strip_metadata: bool = True,
    strip_js: bool = True,
    strip_embedded: bool = True,
    password: str | None = None,
) -> bytes:
    """
    Sanitize a PDF by removing metadata, JavaScript, and embedded files.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    if strip_metadata:
        doc.set_metadata({})

    if strip_js or strip_embedded:
        doc.scrub()

    out = doc.tobytes(garbage=4)
    doc.close()
    return out


def interleave_pdfs(
    pdf_a_bytes: bytes,
    pdf_b_bytes: bytes,
    password_a: str | None = None,
    password_b: str | None = None,
) -> bytes:
    """
    Interleave pages from two PDFs: A1, B1, A2, B2, ...
    If unequal lengths, remaining pages from the longer PDF are appended.
    """
    reader_a = _read_pdf_bytes(pdf_a_bytes, password=password_a)
    reader_b = _read_pdf_bytes(pdf_b_bytes, password=password_b)

    writer = PdfWriter()
    na = len(reader_a.pages)
    nb = len(reader_b.pages)
    max_len = max(na, nb)

    for i in range(max_len):
        if i < na:
            writer.add_page(reader_a.pages[i])
        if i < nb:
            writer.add_page(reader_b.pages[i])

    return _writer_to_bytes(writer)


def resize_pages(
    pdf_bytes: bytes,
    target_size: str = "a4",
    mode: str = "fit",
    pages: list[int] | None = None,
    password: str | None = None,
) -> bytes:
    """
    Resize PDF pages to a standard paper size.
    target_size: "a4", "letter", "legal", "a3", "a5"
    mode: "fit" (scale content to fit), "crop" (crop to size), "expand" (add margins)
    pages: 1-based list; None = all pages.
    """
    size_map = {
        "a4": "a4",
        "letter": "letter",
        "legal": "legal",
        "a3": "a3",
        "a5": "a5",
    }
    if target_size.lower() not in size_map:
        raise PDFOpError(f"Unknown target size: {target_size}. Use one of {list(size_map.keys())}")

    target_w, target_h = fitz.paper_size(size_map[target_size.lower()])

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
        target_pages = set(pages)
    else:
        target_pages = set(range(1, n + 1))

    new_doc = fitz.open()
    for i in range(n):
        src_page = doc[i]
        src_rect = src_page.rect

        if (i + 1) not in target_pages:
            new_doc.insert_pdf(doc, from_page=i, to_page=i)
            continue

        new_page = new_doc.new_page(width=target_w, height=target_h)

        if mode == "fit":
            scale_x = target_w / src_rect.width
            scale_y = target_h / src_rect.height
            scale = min(scale_x, scale_y)
            offset_x = (target_w - src_rect.width * scale) / 2
            offset_y = (target_h - src_rect.height * scale) / 2
            dest_rect = fitz.Rect(
                offset_x, offset_y,
                offset_x + src_rect.width * scale,
                offset_y + src_rect.height * scale,
            )
            new_page.show_pdf_page(dest_rect, doc, i)
        elif mode == "crop":
            new_page.show_pdf_page(new_page.rect, doc, i)
        else:  # expand
            scale = min(target_w / src_rect.width, target_h / src_rect.height, 1.0)
            offset_x = (target_w - src_rect.width * scale) / 2
            offset_y = (target_h - src_rect.height * scale) / 2
            dest_rect = fitz.Rect(
                offset_x, offset_y,
                offset_x + src_rect.width * scale,
                offset_y + src_rect.height * scale,
            )
            new_page.show_pdf_page(dest_rect, doc, i)

    out = new_doc.tobytes()
    new_doc.close()
    doc.close()
    return out


def nup_pages(
    pdf_bytes: bytes,
    n_up: int = 2,
    password: str | None = None,
) -> bytes:
    """
    Arrange multiple pages per sheet (N-up imposition).
    n_up: 2 (2-up), 4 (4-up), 6 (6-up), 9 (9-up)
    """
    valid_nup = {2: (2, 1), 4: (2, 2), 6: (3, 2), 9: (3, 3)}
    if n_up not in valid_nup:
        raise PDFOpError(f"n_up must be one of {list(valid_nup.keys())}")

    cols, rows = valid_nup[n_up]

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    n_pages = len(doc)
    if n_up == 2:
        out_w, out_h = fitz.paper_size("a4-l")  # landscape
    else:
        out_w, out_h = fitz.paper_size("a4")

    cell_w = out_w / cols
    cell_h = out_h / rows

    new_doc = fitz.open()
    pages_per_sheet = n_up

    for sheet_start in range(0, n_pages, pages_per_sheet):
        new_page = new_doc.new_page(width=out_w, height=out_h)

        for slot in range(pages_per_sheet):
            page_idx = sheet_start + slot
            if page_idx >= n_pages:
                break

            col = slot % cols
            row = slot // cols
            x0 = col * cell_w
            y0 = row * cell_h
            dest_rect = fitz.Rect(x0, y0, x0 + cell_w, y0 + cell_h)

            new_page.show_pdf_page(dest_rect, doc, page_idx)

    out = new_doc.tobytes()
    new_doc.close()
    doc.close()
    return out


def booklet_impose(
    pdf_bytes: bytes,
    password: str | None = None,
) -> bytes:
    """
    Booklet imposition: reorder pages for saddle-stitch booklet printing.
    Output has 2-up landscape pages arranged for double-sided printing
    and folding.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    n_pages = len(doc)
    padded = n_pages
    while padded % 4 != 0:
        padded += 1

    order: list[tuple[int, int]] = []
    for i in range(padded // 2):
        if i % 2 == 0:
            left = padded - 1 - i
            right = i
        else:
            left = i
            right = padded - 1 - i
        order.append((left, right))

    out_w, out_h = fitz.paper_size("a4-l")
    half_w = out_w / 2

    new_doc = fitz.open()
    for left_idx, right_idx in order:
        new_page = new_doc.new_page(width=out_w, height=out_h)
        left_rect = fitz.Rect(0, 0, half_w, out_h)
        right_rect = fitz.Rect(half_w, 0, out_w, out_h)

        if left_idx < n_pages:
            new_page.show_pdf_page(left_rect, doc, left_idx)
        if right_idx < n_pages:
            new_page.show_pdf_page(right_rect, doc, right_idx)

    out = new_doc.tobytes()
    new_doc.close()
    doc.close()
    return out


def search_text_in_pdf(
    pdf_bytes: bytes,
    search_text: str,
    password: str | None = None,
) -> list[dict]:
    """
    Search for text across all pages of a PDF.
    Returns list of {page: int, matches: int, snippets: list[str]} dicts.
    """
    if not search_text.strip():
        raise PDFOpError("Search text cannot be empty.")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    results: list[dict] = []
    search_lower = search_text.lower()

    for i in range(len(doc)):
        page = doc[i]
        text = page.get_text("text")
        hits = page.search_for(search_text)

        if hits:
            snippets: list[str] = []
            lines = text.split("\n")
            for line in lines:
                if search_lower in line.lower():
                    snippet = line.strip()
                    if len(snippet) > 200:
                        snippet = snippet[:200] + "..."
                    if snippet not in snippets:
                        snippets.append(snippet)
                    if len(snippets) >= 5:
                        break

            results.append({
                "page": i + 1,
                "matches": len(hits),
                "snippets": snippets,
            })

    doc.close()
    return results


def diff_pdfs(
    pdf_a_bytes: bytes,
    pdf_b_bytes: bytes,
    password_a: str | None = None,
    password_b: str | None = None,
) -> dict:
    """
    Compare two PDFs and return differences.
    Returns {
        "pages_a": int, "pages_b": int,
        "page_diffs": [{page: int, status: str, text_a: str, text_b: str, changes: str}]
    }
    """
    doc_a = fitz.open(stream=pdf_a_bytes, filetype="pdf")
    if doc_a.is_encrypted:
        if not password_a:
            doc_a.close()
            raise PDFOpError("PDF A is encrypted. Provide a password.")
        if not doc_a.authenticate(password_a):
            doc_a.close()
            raise PDFOpError("Incorrect password for PDF A.")

    doc_b = fitz.open(stream=pdf_b_bytes, filetype="pdf")
    if doc_b.is_encrypted:
        if not password_b:
            doc_a.close()
            doc_b.close()
            raise PDFOpError("PDF B is encrypted. Provide a password.")
        if not doc_b.authenticate(password_b):
            doc_a.close()
            doc_b.close()
            raise PDFOpError("Incorrect password for PDF B.")

    na = len(doc_a)
    nb = len(doc_b)
    max_pages = max(na, nb)

    page_diffs: list[dict] = []
    for i in range(max_pages):
        if i >= na:
            page_diffs.append({
                "page": i + 1,
                "status": "added_in_b",
                "text_a": "",
                "text_b": doc_b[i].get_text("text"),
                "changes": "Page only exists in PDF B",
            })
        elif i >= nb:
            page_diffs.append({
                "page": i + 1,
                "status": "removed_in_b",
                "text_a": doc_a[i].get_text("text"),
                "text_b": "",
                "changes": "Page only exists in PDF A",
            })
        else:
            text_a = doc_a[i].get_text("text")
            text_b = doc_b[i].get_text("text")
            if text_a == text_b:
                page_diffs.append({
                    "page": i + 1,
                    "status": "identical",
                    "text_a": "",
                    "text_b": "",
                    "changes": "",
                })
            else:
                lines_a = set(text_a.splitlines())
                lines_b = set(text_b.splitlines())
                added = lines_b - lines_a
                removed = lines_a - lines_b
                summary_parts = []
                if removed:
                    summary_parts.append(f"{len(removed)} line(s) removed")
                if added:
                    summary_parts.append(f"{len(added)} line(s) added")
                page_diffs.append({
                    "page": i + 1,
                    "status": "changed",
                    "text_a": text_a,
                    "text_b": text_b,
                    "changes": "; ".join(summary_parts),
                })

    doc_a.close()
    doc_b.close()

    return {
        "pages_a": na,
        "pages_b": nb,
        "page_diffs": page_diffs,
    }


def audit_pdf(
    pdf_bytes: bytes,
    password: str | None = None,
) -> dict:
    """
    Generate an audit report for a PDF.
    Returns dict with encryption, permissions, metadata, page count,
    embedded files, fonts, etc.
    """
    report: dict = {}

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    report["encrypted"] = doc.is_encrypted
    if doc.is_encrypted:
        if password:
            if not doc.authenticate(password):
                doc.close()
                raise PDFOpError("Incorrect password for encrypted PDF.")
        else:
            report["note"] = "Provide password to see full details."
            report["page_count"] = "unknown (encrypted)"
            doc.close()
            return report

    report["page_count"] = len(doc)
    report["file_size"] = len(pdf_bytes)

    meta = doc.metadata or {}
    report["metadata"] = {k: v for k, v in meta.items() if v}

    page_sizes: list[str] = []
    for i in range(min(len(doc), 10)):
        r = doc[i].rect
        page_sizes.append(f"{r.width:.0f} x {r.height:.0f} pt")
    report["page_sizes_sample"] = page_sizes

    total_images = 0
    seen_xrefs: set[int] = set()
    for i in range(len(doc)):
        for img_info in doc[i].get_image_list(full=True):
            if img_info[0] not in seen_xrefs:
                seen_xrefs.add(img_info[0])
                total_images += 1
    report["embedded_images"] = total_images

    fonts: set[str] = set()
    for i in range(min(len(doc), 20)):
        for font_info in doc[i].get_fonts():
            font_name = font_info[3]
            if font_name:
                fonts.add(font_name)
    report["fonts"] = sorted(fonts)

    toc = doc.get_toc()
    report["bookmarks"] = len(toc)

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        if reader.is_encrypted and password:
            reader.decrypt(password)
        if reader.get_fields():
            report["has_forms"] = True
            report["form_field_count"] = len(reader.get_fields())
        else:
            report["has_forms"] = False
    except Exception:
        pass

    doc.close()
    return report


# ── Document Conversion Functions ─────────────────────────────────────────────

def docx_to_pdf(docx_bytes: bytes) -> bytes:
    """Convert a .docx file to PDF using python-docx + PyMuPDF text rendering."""
    if not _HAS_DOCX:
        raise PDFOpError("python-docx is not installed. Run: pip install python-docx")

    doc = DocxDocument(io.BytesIO(docx_bytes))
    pdf = fitz.open()

    # A4 dimensions in points
    page_w, page_h = fitz.paper_size("a4")
    margin = 72  # 1 inch
    usable_w = page_w - 2 * margin
    y = margin
    page = pdf.new_page(width=page_w, height=page_h)

    def _new_page():
        nonlocal page, y
        page = pdf.new_page(width=page_w, height=page_h)
        y = margin

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            y += 12
            if y > page_h - margin:
                _new_page()
            continue

        # Determine font size based on style
        style_name = (para.style.name or "").lower()
        if "heading 1" in style_name:
            fontsize = 20
            bold = True
        elif "heading 2" in style_name:
            fontsize = 16
            bold = True
        elif "heading 3" in style_name:
            fontsize = 14
            bold = True
        else:
            fontsize = 11
            bold = False

        fontname = "helv" if not bold else "hebo"
        line_height = fontsize * 1.4

        # Word-wrap
        words = text.split()
        lines: list[str] = []
        current_line = ""
        for word in words:
            test = f"{current_line} {word}".strip()
            tw = fitz.get_text_length(test, fontsize=fontsize, fontname=fontname)
            if tw > usable_w and current_line:
                lines.append(current_line)
                current_line = word
            else:
                current_line = test
        if current_line:
            lines.append(current_line)

        for line in lines:
            if y + line_height > page_h - margin:
                _new_page()
            page.insert_text(
                (margin, y),
                line,
                fontsize=fontsize,
                fontname=fontname,
                color=(0, 0, 0),
            )
            y += line_height

        y += fontsize * 0.3  # paragraph spacing

    # Handle tables
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells)
            if not row_text.strip():
                continue
            if y + 16 > page_h - margin:
                _new_page()
            # Truncate if too long
            tw = fitz.get_text_length(row_text, fontsize=9, fontname="helv")
            if tw > usable_w:
                row_text = row_text[:int(len(row_text) * usable_w / tw)] + "..."
            page.insert_text((margin, y), row_text, fontsize=9, fontname="helv", color=(0.2, 0.2, 0.2))
            y += 14

    out = pdf.tobytes()
    pdf.close()
    return out


def pptx_to_pdf(pptx_bytes: bytes, dpi: int = 150) -> bytes:
    """Convert a .pptx file to PDF by rendering slides with PyMuPDF."""
    if not _HAS_PPTX:
        raise PDFOpError("python-pptx is not installed. Run: pip install python-pptx")

    prs = Presentation(io.BytesIO(pptx_bytes))
    pdf = fitz.open()

    slide_w_pt = prs.slide_width.pt if prs.slide_width else 720
    slide_h_pt = prs.slide_height.pt if prs.slide_height else 540

    for slide in prs.slides:
        page = pdf.new_page(width=slide_w_pt, height=slide_h_pt)

        for shape in slide.shapes:
            if shape.has_text_frame:
                tf = shape.text_frame
                x = shape.left.pt if shape.left else 0
                y_pos = shape.top.pt if shape.top else 0
                shape_w = shape.width.pt if shape.width else slide_w_pt

                for para in tf.paragraphs:
                    text = para.text.strip()
                    if not text:
                        y_pos += 14
                        continue

                    # Determine font size from first run or default
                    fontsize = 12
                    if para.runs:
                        run = para.runs[0]
                        if run.font and run.font.size:
                            fontsize = run.font.size.pt

                    fontname = "helv"
                    # Word-wrap within shape width
                    words = text.split()
                    lines: list[str] = []
                    current_line = ""
                    for word in words:
                        test = f"{current_line} {word}".strip()
                        tw = fitz.get_text_length(test, fontsize=fontsize, fontname=fontname)
                        if tw > shape_w and current_line:
                            lines.append(current_line)
                            current_line = word
                        else:
                            current_line = test
                    if current_line:
                        lines.append(current_line)

                    for line in lines:
                        if y_pos < slide_h_pt - 10:
                            page.insert_text(
                                (x, y_pos),
                                line,
                                fontsize=fontsize,
                                fontname=fontname,
                                color=(0, 0, 0),
                            )
                        y_pos += fontsize * 1.3

            elif shape.shape_type == 13 and shape.image:  # Picture
                try:
                    img_bytes = shape.image.blob
                    x = shape.left.pt if shape.left else 0
                    y = shape.top.pt if shape.top else 0
                    w = shape.width.pt if shape.width else 100
                    h = shape.height.pt if shape.height else 100
                    rect = fitz.Rect(x, y, x + w, y + h)
                    page.insert_image(rect, stream=img_bytes)
                except Exception:
                    pass

    out = pdf.tobytes()
    pdf.close()
    return out


def pdf_to_docx(
    pdf_bytes: bytes,
    password: str | None = None,
    extract_images: bool = False,
) -> bytes:
    """Convert a PDF to .docx by extracting text blocks per page."""
    if not _HAS_DOCX:
        raise PDFOpError("python-docx is not installed. Run: pip install python-docx")

    doc_fitz = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc_fitz.is_encrypted:
        if not password:
            doc_fitz.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc_fitz.authenticate(password):
            doc_fitz.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    docx_doc = DocxDocument()

    for i in range(len(doc_fitz)):
        page = doc_fitz[i]

        if i > 0:
            docx_doc.add_page_break()

        # Add page header
        heading = docx_doc.add_heading(f"Page {i + 1}", level=2)

        # Extract text blocks
        blocks = page.get_text("blocks")
        for block in blocks:
            if block[6] == 0:  # text block
                text = block[4].strip()
                if text:
                    docx_doc.add_paragraph(text)

        # Optionally extract page as thumbnail image
        if extract_images:
            try:
                pix = page.get_pixmap(dpi=150, alpha=False)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                img_buf = io.BytesIO()
                img.save(img_buf, format="PNG", optimize=True)
                img_buf.seek(0)
                docx_doc.add_picture(img_buf, width=Inches(6))
            except Exception:
                pass

    doc_fitz.close()

    out_buf = io.BytesIO()
    docx_doc.save(out_buf)
    return out_buf.getvalue()


def pdf_to_pptx(
    pdf_bytes: bytes,
    password: str | None = None,
    dpi: int = 150,
) -> bytes:
    """Convert a PDF to .pptx by rendering each page as a full-slide image."""
    if not _HAS_PPTX:
        raise PDFOpError("python-pptx is not installed. Run: pip install python-pptx")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    prs = Presentation()
    # Use widescreen layout
    prs.slide_width = PptxInches(13.333)
    prs.slide_height = PptxInches(7.5)
    blank_layout = prs.slide_layouts[6]  # blank slide

    for i in range(len(doc)):
        page = doc[i]
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        img_buf = io.BytesIO()
        img.save(img_buf, format="PNG")
        img_buf.seek(0)

        slide = prs.slides.add_slide(blank_layout)
        slide.shapes.add_picture(
            img_buf,
            Emu(0), Emu(0),
            prs.slide_width, prs.slide_height,
        )

    doc.close()

    out_buf = io.BytesIO()
    prs.save(out_buf)
    return out_buf.getvalue()


def auto_convert_to_pdf(filename: str, file_bytes: bytes) -> tuple[str, bytes]:
    """Detect file extension and convert to PDF. Returns (new_filename, pdf_bytes)."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    base = filename.rsplit(".", 1)[0] if "." in filename else filename

    if ext == "docx":
        pdf_bytes_out = docx_to_pdf(file_bytes)
        return f"{base}.pdf", pdf_bytes_out
    elif ext == "pptx":
        pdf_bytes_out = pptx_to_pdf(file_bytes)
        return f"{base}.pdf", pdf_bytes_out
    else:
        raise PDFOpError(f"Unsupported format for auto-conversion: .{ext}")


# ── New Utility Functions ─────────────────────────────────────────────────────

def split_by_bookmarks(
    pdf_bytes: bytes,
    password: str | None = None,
) -> list[tuple[str, bytes]]:
    """
    Split a PDF by level-1 bookmarks (top-level chapters).
    Returns list of (sanitized_title.pdf, pdf_bytes) pairs.
    """
    import re

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    toc = doc.get_toc()
    if not toc:
        doc.close()
        raise PDFOpError("No bookmarks found in this PDF.")

    # Filter to level-1 bookmarks only
    level1 = [(title, page - 1) for level, title, page in toc if level == 1]
    if not level1:
        doc.close()
        raise PDFOpError("No level-1 bookmarks found in this PDF.")

    n = len(doc)
    results: list[tuple[str, bytes]] = []

    for i, (title, start_page) in enumerate(level1):
        end_page = level1[i + 1][1] - 1 if i + 1 < len(level1) else n - 1

        # Sanitize title for filename
        safe_title = re.sub(r'[^\w\s-]', '_', title).strip()
        safe_title = re.sub(r'\s+', '_', safe_title)
        safe_title = safe_title[:50]
        if not safe_title:
            safe_title = f"section_{i + 1}"

        writer = PdfWriter()
        reader = _read_pdf_bytes(pdf_bytes, password=password)
        for p in range(start_page, end_page + 1):
            writer.add_page(reader.pages[p])

        results.append((f"{safe_title}.pdf", _writer_to_bytes(writer)))

    doc.close()
    return results


def add_header_footer(
    pdf_bytes: bytes,
    header_text: str = "",
    footer_text: str = "",
    font_size: int = 9,
    margin: float = 36,
    color: tuple[float, float, float] = (0, 0, 0),
    password: str | None = None,
) -> bytes:
    """
    Add header and/or footer text to every page.
    Supports placeholders: {n} (page number), {total} (total pages), {date}.
    """
    from datetime import date

    if not header_text.strip() and not footer_text.strip():
        raise PDFOpError("At least one of header or footer text must be provided.")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    total = len(doc)
    today = date.today().isoformat()

    for i in range(total):
        page = doc[i]
        rect = page.rect
        num = i + 1

        for text_template, is_header in [(header_text, True), (footer_text, False)]:
            if not text_template.strip():
                continue

            text = (
                text_template
                .replace("{n}", str(num))
                .replace("{total}", str(total))
                .replace("{date}", today)
            )

            text_len = fitz.get_text_length(text, fontsize=font_size)
            x = (rect.width - text_len) / 2

            if is_header:
                y = margin + font_size
            else:
                y = rect.height - margin

            shape = page.new_shape()
            shape.insert_text((x, y), text, fontsize=font_size, color=color)
            shape.commit()

    out = doc.tobytes()
    doc.close()
    return out


def flatten_pdf(
    pdf_bytes: bytes,
    password: str | None = None,
) -> bytes:
    """
    Flatten a PDF: make form fields static and remove annotations.
    """
    # Step 1: Flatten forms using pypdf
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    writer = PdfWriter()
    writer.append(reader)

    # Remove AcroForm to make fields static
    if "/AcroForm" in writer._root_object:
        writer._root_object.pop("/AcroForm")

    intermediate = _writer_to_bytes(writer)

    # Step 2: Remove annotations using PyMuPDF
    doc = fitz.open(stream=intermediate, filetype="pdf")

    for page in doc:
        # Apply any redaction annotations first
        annots = list(page.annots()) if page.annots() else []
        has_redactions = any(a.type[0] == 12 for a in annots)  # 12 = Redact
        if has_redactions:
            page.apply_redactions()

        # Delete all remaining annotations
        annot = page.first_annot
        while annot:
            next_annot = annot.next
            page.delete_annot(annot)
            annot = next_annot

    out = doc.tobytes(garbage=4)
    doc.close()
    return out


def reverse_pages(
    pdf_bytes: bytes,
    password: str | None = None,
) -> bytes:
    """
    Reverse the page order of a PDF.
    """
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)
    writer = PdfWriter()

    for i in range(n - 1, -1, -1):
        writer.add_page(reader.pages[i])

    return _writer_to_bytes(writer)


def detect_text_layer(
    pdf_bytes: bytes,
    password: str | None = None,
) -> list[tuple[int, bool]]:
    """
    Check each page for a text layer.
    Returns [(page_1based, has_text)] where has_text = len(text.strip()) > 10.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    results: list[tuple[int, bool]] = []
    for i in range(len(doc)):
        page = doc[i]
        text = page.get_text("text")
        results.append((i + 1, len(text.strip()) > 10))

    doc.close()
    return results


def ocr_extract_text(
    pdf_bytes: bytes,
    password: str | None = None,
    lang: str = "eng",
    dpi: int = 300,
    deskew: bool = False,
) -> str:
    """
    OCR each page and return concatenated plain text.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    all_text: list[str] = []
    for i in range(len(doc)):
        page = doc[i]
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        if deskew:
            try:
                osd = pytesseract.image_to_osd(img)
                angle = 0
                for line in osd.splitlines():
                    if "Rotate:" in line:
                        angle = int(line.split(":")[1].strip())
                        break
                if angle:
                    img = img.rotate(-angle, expand=True, fillcolor=(255, 255, 255))
            except Exception:
                pass

        text = pytesseract.image_to_string(img, lang=lang)
        all_text.append(f"--- Page {i + 1} ---\n{text}")

    doc.close()
    return "\n\n".join(all_text)


def ocr_to_hocr(
    pdf_bytes: bytes,
    password: str | None = None,
    lang: str = "eng",
    dpi: int = 300,
    deskew: bool = False,
) -> bytes:
    """
    OCR each page and return concatenated HOCR (HTML) output.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    hocr_parts: list[bytes] = []
    for i in range(len(doc)):
        page = doc[i]
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        if deskew:
            try:
                osd = pytesseract.image_to_osd(img)
                angle = 0
                for line in osd.splitlines():
                    if "Rotate:" in line:
                        angle = int(line.split(":")[1].strip())
                        break
                if angle:
                    img = img.rotate(-angle, expand=True, fillcolor=(255, 255, 255))
            except Exception:
                pass

        hocr = pytesseract.image_to_pdf_or_hocr(img, extension="hocr", lang=lang)
        hocr_parts.append(hocr)

    doc.close()
    return b"\n<!-- page break -->\n".join(hocr_parts)


def url_to_pdf(url: str) -> bytes:
    """
    Fetch HTML from a URL and convert to PDF using PyMuPDF.
    """
    import urllib.request

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            html_bytes = resp.read()
    except Exception as e:
        raise PDFOpError(f"Failed to fetch URL: {e}") from e

    try:
        doc = fitz.open(stream=html_bytes, filetype="html")
        pdf_bytes = doc.convert_to_pdf()
        doc.close()
        return pdf_bytes
    except Exception as e:
        raise PDFOpError(f"Failed to convert HTML to PDF: {e}") from e


def flatten_selective(
    pdf_bytes: bytes,
    password: str | None = None,
) -> bytes:
    """
    Selectively flatten: rasterize only pages that have form fields or annotations,
    keep other pages as vector.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    # Identify pages with annotations/widgets
    pages_to_rasterize: set[int] = set()
    for i in range(len(doc)):
        page = doc[i]
        annots = list(page.annots()) if page.annots() else []
        widgets = list(page.widgets()) if page.widgets() else []
        if annots or widgets:
            pages_to_rasterize.add(i)

    if not pages_to_rasterize:
        # No pages need rasterization, just do a standard flatten
        out = doc.tobytes()
        doc.close()
        return out

    new_doc = fitz.open()
    for i in range(len(doc)):
        if i in pages_to_rasterize:
            # Rasterize this page
            page = doc[i]
            pix = page.get_pixmap(dpi=150, alpha=False)
            img_bytes = pix.tobytes("png")
            new_page = new_doc.new_page(width=page.rect.width, height=page.rect.height)
            new_page.insert_image(new_page.rect, stream=img_bytes)
        else:
            # Copy page as-is
            new_doc.insert_pdf(doc, from_page=i, to_page=i)

    out = new_doc.tobytes()
    new_doc.close()
    doc.close()
    return out


# ── Viewer & Annotation helpers ──────────────────────────────────────────────

def render_page_image(
    pdf_bytes: bytes,
    page_num: int,
    dpi: int = 150,
    password: Optional[str] = None,
) -> Tuple[bytes, float, float]:
    """Render a single page as PNG at *dpi*. Returns (png_bytes, width_pts, height_pts)."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    idx = page_num - 1
    if idx < 0 or idx >= len(doc):
        doc.close()
        raise PDFOpError(f"Page {page_num} out of range (1..{len(doc)})")

    page = doc[idx]
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    png_bytes = pix.tobytes("png")
    w_pts, h_pts = page.rect.width, page.rect.height
    doc.close()
    return png_bytes, w_pts, h_pts


def apply_text_markup(
    pdf_bytes: bytes,
    search_text: str,
    markup_type: str,
    pages: Optional[List[int]] = None,
    color: Optional[Tuple[float, float, float]] = None,
    password: Optional[str] = None,
) -> Tuple[bytes, int]:
    """
    Add highlight / underline / strikethrough annotations on every occurrence
    of *search_text*. Returns (modified_pdf_bytes, match_count).
    """
    if not search_text.strip():
        raise PDFOpError("Search text cannot be empty.")
    if markup_type not in ("highlight", "underline", "strikethrough"):
        raise PDFOpError(f"Unknown markup type: {markup_type}")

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
        target = set(pages)
    else:
        target = set(range(1, n + 1))

    _adder = {
        "highlight": "add_highlight_annot",
        "underline": "add_underline_annot",
        "strikethrough": "add_strikeout_annot",
    }
    method_name = _adder[markup_type]
    default_colors = {
        "highlight": (1, 1, 0),
        "underline": (0, 0, 1),
        "strikethrough": (1, 0, 0),
    }
    annot_color = color or default_colors[markup_type]

    total = 0
    for i in range(n):
        if (i + 1) not in target:
            continue
        page = doc[i]
        quads = page.search_for(search_text, quads=True)
        for q in quads:
            annot = getattr(page, method_name)(q)
            annot.set_colors(stroke=annot_color)
            annot.update()
            total += 1

    out = doc.tobytes()
    doc.close()
    return out, total


def apply_canvas_annotations(
    pdf_bytes: bytes,
    page_num: int,
    canvas_objects: List[Dict],
    img_width: float,
    img_height: float,
    password: Optional[str] = None,
) -> bytes:
    """
    Burn fabric.js canvas objects (from streamlit-drawable-canvas) into the PDF page.
    Handles: path (freehand), rect, circle, i-text / textbox.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    idx = page_num - 1
    if idx < 0 or idx >= len(doc):
        doc.close()
        raise PDFOpError(f"Page {page_num} out of range (1..{len(doc)})")

    page = doc[idx]
    pw, ph = page.rect.width, page.rect.height
    sx = pw / img_width
    sy = ph / img_height

    def _hex_to_rgb(hex_str: str) -> Tuple[float, float, float]:
        hex_str = hex_str.lstrip("#")
        if len(hex_str) == 3:
            hex_str = "".join(c * 2 for c in hex_str)
        r, g, b = int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16)
        return (r / 255.0, g / 255.0, b / 255.0)

    for obj in canvas_objects:
        otype = obj.get("type", "")
        stroke_hex = obj.get("stroke", "#000000") or "#000000"
        fill_hex = obj.get("fill", "")
        stroke_w = obj.get("strokeWidth", 2) * sx
        stroke_rgb = _hex_to_rgb(stroke_hex)
        fill_rgb = _hex_to_rgb(fill_hex) if fill_hex and fill_hex != "transparent" else None

        if otype == "path":
            path_cmds = obj.get("path", [])
            if not path_cmds:
                continue
            shape = page.new_shape()
            started = False
            last_pt = None
            for cmd in path_cmds:
                if not cmd:
                    continue
                op = cmd[0]
                if op == "M" and len(cmd) >= 3:
                    last_pt = fitz.Point(cmd[1] * sx, cmd[2] * sy)
                    started = True
                elif op == "L" and len(cmd) >= 3 and started:
                    new_pt = fitz.Point(cmd[1] * sx, cmd[2] * sy)
                    shape.draw_line(last_pt, new_pt)
                    last_pt = new_pt
                elif op == "Q" and len(cmd) >= 5 and started:
                    new_pt = fitz.Point(cmd[3] * sx, cmd[4] * sy)
                    shape.draw_line(last_pt, new_pt)
                    last_pt = new_pt
            shape.finish(color=stroke_rgb, width=stroke_w)
            shape.commit()

        elif otype == "rect":
            left = obj.get("left", 0) * sx
            top = obj.get("top", 0) * sy
            w = obj.get("width", 0) * obj.get("scaleX", 1) * sx
            h = obj.get("height", 0) * obj.get("scaleY", 1) * sy
            rect = fitz.Rect(left, top, left + w, top + h)
            shape = page.new_shape()
            shape.draw_rect(rect)
            shape.finish(color=stroke_rgb, fill=fill_rgb, width=stroke_w)
            shape.commit()

        elif otype == "circle":
            left = obj.get("left", 0) * sx
            top = obj.get("top", 0) * sy
            rx = obj.get("rx", obj.get("radius", 0)) * obj.get("scaleX", 1) * sx
            ry = obj.get("ry", obj.get("radius", 0)) * obj.get("scaleY", 1) * sy
            center = fitz.Point(left + rx, top + ry)
            rect = fitz.Rect(center.x - rx, center.y - ry, center.x + rx, center.y + ry)
            shape = page.new_shape()
            shape.draw_oval(rect)
            shape.finish(color=stroke_rgb, fill=fill_rgb, width=stroke_w)
            shape.commit()

        elif otype in ("i-text", "textbox", "text"):
            left = obj.get("left", 0) * sx
            top = obj.get("top", 0) * sy
            txt = obj.get("text", "")
            font_size = obj.get("fontSize", 16) * sy
            if txt:
                text_color = _hex_to_rgb(fill_hex) if fill_hex and fill_hex != "transparent" else stroke_rgb
                shape = page.new_shape()
                shape.insert_text(
                    fitz.Point(left, top + font_size),
                    txt,
                    fontsize=font_size,
                    color=text_color,
                )
                shape.commit()

    out = doc.tobytes()
    doc.close()
    return out


def add_sticky_note(
    pdf_bytes: bytes,
    page_num: int,
    x_pt: float,
    y_pt: float,
    text: str,
    icon: str = "Note",
    color: Optional[Tuple[float, float, float]] = None,
    password: Optional[str] = None,
) -> bytes:
    """Add a sticky-note (text annotation) at the given point coordinates."""
    if not text.strip():
        raise PDFOpError("Note text cannot be empty.")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    idx = page_num - 1
    if idx < 0 or idx >= len(doc):
        doc.close()
        raise PDFOpError(f"Page {page_num} out of range (1..{len(doc)})")

    page = doc[idx]
    annot = page.add_text_annot(fitz.Point(x_pt, y_pt), text, icon=icon)
    if color:
        annot.set_colors(stroke=color)
        annot.update()

    out = doc.tobytes()
    doc.close()
    return out


def extract_text_blocks(
    pdf_bytes: bytes,
    page_num: int,
    password: Optional[str] = None,
) -> List[dict]:
    """Extract text spans with position/font info from a page.

    Returns list of dicts with keys:
      text, bbox, font, size, color, block_idx, line_idx, span_idx
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    idx = page_num - 1
    if idx < 0 or idx >= len(doc):
        doc.close()
        raise PDFOpError(f"Page {page_num} out of range (1..{len(doc)})")

    page = doc[idx]
    blocks = page.get_text("dict")["blocks"]
    result = []
    for b_idx, block in enumerate(blocks):
        if block["type"] != 0:  # skip image blocks
            continue
        for l_idx, line in enumerate(block["lines"]):
            for s_idx, span in enumerate(line["spans"]):
                text = span["text"]
                if not text.strip():
                    continue
                c = span["color"]
                color_tuple = ((c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF)
                result.append({
                    "text": text,
                    "bbox": list(span["bbox"]),
                    "font": span["font"],
                    "size": span["size"],
                    "color": color_tuple,
                    "block_idx": b_idx,
                    "line_idx": l_idx,
                    "span_idx": s_idx,
                })
    doc.close()
    return result


def extract_links(
    pdf_bytes: bytes,
    password: Optional[str] = None,
) -> List[dict]:
    """Extract all hyperlinks from a PDF.

    Returns list of dicts with keys: page, type, uri, target_page, bbox.
    type is 'external' for URI links or 'internal' for goto links.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    results: List[dict] = []
    for i in range(len(doc)):
        page = doc[i]
        for link in page.get_links():
            kind = link.get("kind", -1)
            entry: dict = {
                "page": i + 1,
                "bbox": list(link.get("from", fitz.Rect()).irect),
            }
            if kind == fitz.LINK_URI:
                entry["type"] = "external"
                entry["uri"] = link.get("uri", "")
                entry["target_page"] = None
            elif kind == fitz.LINK_GOTO:
                entry["type"] = "internal"
                entry["uri"] = ""
                entry["target_page"] = link.get("page", 0) + 1
            else:
                continue
            results.append(entry)

    doc.close()
    return results


def replace_text_in_pdf(
    pdf_bytes: bytes,
    page_num: int,
    replacements: List[dict],
    password: Optional[str] = None,
) -> bytes:
    """Replace text spans on a page.

    Each replacement dict: {bbox, original, new_text, font_size, color}
    color is (R, G, B) with values 0-255.
    """
    if not replacements:
        return pdf_bytes

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    idx = page_num - 1
    if idx < 0 or idx >= len(doc):
        doc.close()
        raise PDFOpError(f"Page {page_num} out of range (1..{len(doc)})")

    page = doc[idx]

    # Add redaction annotations over all original text areas
    for rep in replacements:
        rect = fitz.Rect(rep["bbox"])
        page.add_redact_annot(rect)

    # Apply redactions (removes old text, fills white)
    page.apply_redactions()

    # Insert new text at same positions
    shape = page.new_shape()
    for rep in replacements:
        x0, y0, x1, y1 = rep["bbox"]
        font_size = rep.get("font_size", 11)
        c = rep.get("color", (0, 0, 0))
        color = (c[0] / 255.0, c[1] / 255.0, c[2] / 255.0)
        shape.insert_text(
            (x0, y1 - 2),
            rep["new_text"],
            fontsize=font_size,
            color=color,
        )
    shape.commit()

    out = doc.tobytes()
    doc.close()
    return out


# ---------------------------------------------------------------------------
# Table extraction (PyMuPDF built-in table finder)
# ---------------------------------------------------------------------------

def extract_tables(
    pdf_bytes: bytes,
    pages: Optional[List[int]] = None,
    password: Optional[str] = None,
) -> List[Dict]:
    """Extract tables from PDF pages using PyMuPDF's find_tables().

    Returns a list of dicts, each with:
      - page: 1-based page number
      - table_index: 0-based index on that page
      - rows: list of lists (cell text strings)
      - bbox: (x0, y0, x1, y1) bounding box
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    results: List[Dict] = []
    page_indices = [p - 1 for p in pages] if pages else range(len(doc))

    for idx in page_indices:
        if idx < 0 or idx >= len(doc):
            continue
        page = doc[idx]
        tables = page.find_tables()
        for t_idx, table in enumerate(tables):
            rows = table.extract()  # list of lists
            # Replace None cells with empty strings
            clean_rows = [
                [cell if cell is not None else "" for cell in row]
                for row in rows
            ]
            results.append({
                "page": idx + 1,
                "table_index": t_idx,
                "rows": clean_rows,
                "bbox": tuple(table.bbox),
            })

    doc.close()
    return results


# ---------------------------------------------------------------------------
# PDF to Markdown conversion
# ---------------------------------------------------------------------------

def pdf_to_markdown(
    pdf_bytes: bytes,
    pages: Optional[List[int]] = None,
    password: Optional[str] = None,
) -> str:
    """Convert PDF text to Markdown using font-size heuristics for headings.

    Uses PyMuPDF's text dict to detect heading levels based on font size,
    bold text, and list patterns.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    page_indices = [p - 1 for p in pages] if pages else range(len(doc))
    md_parts: List[str] = []

    for idx in page_indices:
        if idx < 0 or idx >= len(doc):
            continue
        page = doc[idx]
        blocks = page.get_text("dict")["blocks"]

        # Collect all font sizes to determine heading thresholds
        all_sizes: List[float] = []
        for block in blocks:
            if block.get("type") != 0:  # text blocks only
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if span["text"].strip():
                        all_sizes.append(span["size"])

        if not all_sizes:
            continue

        body_size = max(set(all_sizes), key=all_sizes.count)  # most common = body

        page_lines: List[str] = []
        for block in blocks:
            if block.get("type") == 1:
                # Image block — note it
                page_lines.append("![image](embedded-image)")
                page_lines.append("")
                continue
            if block.get("type") != 0:
                continue

            for line in block.get("lines", []):
                line_text = ""
                line_size = 0.0
                is_bold = False
                for span in line.get("spans", []):
                    text = span["text"]
                    line_text += text
                    line_size = max(line_size, span["size"])
                    if "bold" in span.get("font", "").lower():
                        is_bold = True

                line_text = line_text.strip()
                if not line_text:
                    page_lines.append("")
                    continue

                # Heading detection by font size relative to body
                if line_size >= body_size * 1.8:
                    page_lines.append(f"# {line_text}")
                elif line_size >= body_size * 1.4:
                    page_lines.append(f"## {line_text}")
                elif line_size >= body_size * 1.15:
                    page_lines.append(f"### {line_text}")
                elif is_bold and len(line_text) < 120:
                    page_lines.append(f"**{line_text}**")
                else:
                    # Detect list items
                    stripped = line_text.lstrip()
                    if stripped and stripped[0] in ("\u2022", "\u25cf", "\u25cb", "\u25aa", "\u2013", "\u2014"):
                        page_lines.append(f"- {stripped[1:].strip()}")
                    elif len(stripped) > 2 and stripped[0].isdigit() and stripped[1] in (".", ")"):
                        page_lines.append(f"{stripped[0]}. {stripped[2:].strip()}")
                    else:
                        page_lines.append(line_text)

            page_lines.append("")  # block separator

        if page_lines:
            md_parts.append(f"<!-- Page {idx + 1} -->\n")
            md_parts.append("\n".join(page_lines))
            md_parts.append("\n---\n")

    doc.close()
    return "\n".join(md_parts).strip()


# ---------------------------------------------------------------------------
# Barcode / QR code detection
# ---------------------------------------------------------------------------

try:
    from pyzbar import pyzbar as _pyzbar
    _HAS_PYZBAR = True
except ImportError:
    _pyzbar = None  # type: ignore[assignment]
    _HAS_PYZBAR = False


def detect_barcodes(
    pdf_bytes: bytes,
    pages: Optional[List[int]] = None,
    dpi: int = 200,
    password: Optional[str] = None,
) -> List[Dict]:
    """Detect barcodes and QR codes on PDF pages.

    Renders each page as an image and scans with pyzbar.
    Returns a list of dicts:
      - page: 1-based page number
      - type: barcode type (e.g. "QRCODE", "EAN13", "CODE128")
      - data: decoded text
      - bbox: (x, y, w, h) pixel bounding box on the rendered image
    """
    if not _HAS_PYZBAR:
        raise PDFOpError(
            "Barcode detection requires the 'pyzbar' library. "
            "Install it with: pip install pyzbar"
        )

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    page_indices = [p - 1 for p in pages] if pages else range(len(doc))
    results: List[Dict] = []
    mat = fitz.Matrix(dpi / 72, dpi / 72)

    for idx in page_indices:
        if idx < 0 or idx >= len(doc):
            continue
        page = doc[idx]
        pix = page.get_pixmap(matrix=mat)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        decoded = _pyzbar.decode(img)
        for barcode in decoded:
            rect = barcode.rect
            results.append({
                "page": idx + 1,
                "type": barcode.type,
                "data": barcode.data.decode("utf-8", errors="replace"),
                "bbox": (rect.left, rect.top, rect.width, rect.height),
            })

    doc.close()
    return results


# ---------------------------------------------------------------------------
# Page size mix report
# ---------------------------------------------------------------------------

def page_size_report(
    pdf_bytes: bytes,
    password: Optional[str] = None,
) -> List[Dict]:
    """Analyse page sizes across a PDF.

    Returns a list of dicts, one per page:
      - page: 1-based page number
      - width_pt / height_pt: dimensions in points
      - width_in / height_in: dimensions in inches
      - orientation: "portrait" | "landscape" | "square"
      - size_label: closest standard paper size or "Custom"
    """
    reader = _read_pdf_bytes(pdf_bytes, password=password)

    # Standard sizes in points (width, height) — portrait orientation
    _STANDARD_SIZES = {
        "Letter": (612, 792),
        "Legal": (612, 1008),
        "Tabloid": (792, 1224),
        "A3": (841.89, 1190.55),
        "A4": (595.28, 841.89),
        "A5": (419.53, 595.28),
        "B5": (498.90, 708.66),
    }

    results: List[Dict] = []
    for i, page in enumerate(reader.pages):
        mb = page.mediabox
        w = float(mb.width)
        h = float(mb.height)

        if w > h:
            orientation = "landscape"
        elif h > w:
            orientation = "portrait"
        else:
            orientation = "square"

        # Match to standard size (compare the sorted dims, tolerance 2pt)
        dims = tuple(sorted((w, h)))
        size_label = "Custom"
        for name, (sw, sh) in _STANDARD_SIZES.items():
            std = tuple(sorted((sw, sh)))
            if abs(dims[0] - std[0]) < 2 and abs(dims[1] - std[1]) < 2:
                size_label = name
                break

        results.append({
            "page": i + 1,
            "width_pt": round(w, 1),
            "height_pt": round(h, 1),
            "width_in": round(w / 72, 2),
            "height_in": round(h / 72, 2),
            "orientation": orientation,
            "size_label": size_label,
        })

    return results


# ---------------------------------------------------------------------------
# Split by orientation (landscape vs portrait)
# ---------------------------------------------------------------------------

def split_by_orientation(
    pdf_bytes: bytes,
    password: Optional[str] = None,
) -> Dict[str, Optional[bytes]]:
    """Split a PDF into portrait and landscape subsets.

    Returns a dict:
      - "portrait": bytes of the portrait-only PDF (or None if empty)
      - "landscape": bytes of the landscape-only PDF (or None if empty)
    """
    reader = _read_pdf_bytes(pdf_bytes, password=password)

    portrait_pages: List[int] = []
    landscape_pages: List[int] = []

    for i, page in enumerate(reader.pages):
        mb = page.mediabox
        w = float(mb.width)
        h = float(mb.height)
        if w > h:
            landscape_pages.append(i)
        else:
            portrait_pages.append(i)  # square counts as portrait

    result: Dict[str, Optional[bytes]] = {"portrait": None, "landscape": None}

    for label, indices in [("portrait", portrait_pages), ("landscape", landscape_pages)]:
        if indices:
            writer = PdfWriter()
            for idx in indices:
                writer.add_page(reader.pages[idx])
            result[label] = _writer_to_bytes(writer)

    return result


# ---------------------------------------------------------------------------
# Duplicate pages
# ---------------------------------------------------------------------------

def duplicate_pages(
    pdf_bytes: bytes,
    pages_1based: List[int],
    copies: int = 2,
    password: Optional[str] = None,
) -> bytes:
    """Duplicate selected pages in-place.

    Each selected page is repeated *copies* times at its original position.
    Non-selected pages appear once as normal.
    """
    if copies < 1:
        raise PDFOpError("Number of copies must be at least 1.")

    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)
    dup_set = set()
    for p in pages_1based:
        if p < 1 or p > n:
            raise PDFOpError(f"Page {p} out of range (1..{n})")
        dup_set.add(p)

    writer = PdfWriter()
    for i in range(1, n + 1):
        page = reader.pages[i - 1]
        if i in dup_set:
            for _ in range(copies):
                writer.add_page(page)
        else:
            writer.add_page(page)

    return _writer_to_bytes(writer)


# ---------------------------------------------------------------------------
# Replace page
# ---------------------------------------------------------------------------

def replace_page(
    pdf_bytes: bytes,
    page_num: int,
    replacement_pdf_bytes: Optional[bytes] = None,
    replacement_image_bytes: Optional[bytes] = None,
    password: Optional[str] = None,
    replacement_password: Optional[str] = None,
) -> bytes:
    """Replace a single page in a PDF.

    Provide exactly one of:
      - replacement_pdf_bytes: first page of this PDF replaces the target
      - replacement_image_bytes: image is converted to a page and replaces the target
    """
    reader = _read_pdf_bytes(pdf_bytes, password=password)
    n = len(reader.pages)
    if page_num < 1 or page_num > n:
        raise PDFOpError(f"Page {page_num} out of range (1..{n})")

    writer = PdfWriter()

    for i in range(1, n + 1):
        if i == page_num:
            if replacement_pdf_bytes is not None:
                src = _read_pdf_bytes(replacement_pdf_bytes, password=replacement_password)
                if len(src.pages) == 0:
                    raise PDFOpError("Replacement PDF has no pages.")
                writer.add_page(src.pages[0])
            elif replacement_image_bytes is not None:
                # Convert image to a single-page PDF via PyMuPDF, then add via pypdf
                pil_img = Image.open(io.BytesIO(replacement_image_bytes))
                img_w, img_h = pil_img.size
                pil_img.close()

                # Match the original page size
                orig_page = reader.pages[page_num - 1]
                page_w = float(orig_page.mediabox.width)
                page_h = float(orig_page.mediabox.height)

                tmp_doc = fitz.open()
                tmp_page = tmp_doc.new_page(width=page_w, height=page_h)
                # Scale image to fit page, centred
                scale = min(page_w / (img_w * 72 / 96), page_h / (img_h * 72 / 96), 1.0)
                scaled_w = img_w * 72 / 96 * scale
                scaled_h = img_h * 72 / 96 * scale
                x0 = (page_w - scaled_w) / 2
                y0 = (page_h - scaled_h) / 2
                rect = fitz.Rect(x0, y0, x0 + scaled_w, y0 + scaled_h)
                tmp_page.insert_image(rect, stream=replacement_image_bytes)

                img_pdf_bytes = tmp_doc.tobytes()
                tmp_doc.close()

                img_reader = PdfReader(io.BytesIO(img_pdf_bytes))
                writer.add_page(img_reader.pages[0])
            else:
                raise PDFOpError("Provide either a replacement PDF or image.")
        else:
            writer.add_page(reader.pages[i - 1])

    return _writer_to_bytes(writer)


# ── Stamp & Measure annotations ─────────────────────────────────────────────

_STAMP_STYLES = {
    "APPROVED":     (0.0, 0.5, 0.0),   # green
    "DRAFT":        (0.9, 0.6, 0.0),   # orange
    "CONFIDENTIAL": (0.8, 0.0, 0.0),   # red
    "REVIEWED":     (0.0, 0.3, 0.8),   # blue
    "FINAL":        (0.5, 0.0, 0.7),   # purple
    "VOID":         (0.7, 0.0, 0.0),   # dark red
}


def add_stamp_annotation(
    pdf_bytes: bytes,
    stamp_text: str,
    page_nums: Optional[List[int]] = None,
    x: float = 50.0,
    y: float = 50.0,
    font_size: int = 36,
    color: Optional[Tuple[float, float, float]] = None,
    opacity: float = 0.7,
    password: Optional[str] = None,
) -> bytes:
    """Draw a bordered stamp (e.g. APPROVED) on specified pages."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    n = len(doc)
    targets = set(range(1, n + 1)) if page_nums is None else set(page_nums)
    for p in targets:
        if p < 1 or p > n:
            doc.close()
            raise PDFOpError(f"Page {p} out of range (1..{n})")

    stamp_color = color or _STAMP_STYLES.get(stamp_text.upper(), (0.0, 0.0, 0.0))

    for i in range(n):
        if (i + 1) not in targets:
            continue
        page = doc[i]
        pw, ph = page.rect.width, page.rect.height
        x_pt = pw * x / 100.0
        y_pt = ph * y / 100.0

        shape = page.new_shape()
        # Measure text to draw border
        text_len = fitz.get_text_length(stamp_text, fontsize=font_size)
        pad = font_size * 0.4
        opacity_val = max(0.0, min(1.0, opacity))
        rect = fitz.Rect(x_pt - pad, y_pt - font_size - pad,
                         x_pt + text_len + pad, y_pt + pad)
        shape.draw_rect(rect)
        shape.finish(color=stamp_color, width=2.5,
                     stroke_opacity=opacity_val, fill_opacity=opacity_val)
        shape.insert_text((x_pt, y_pt), stamp_text, fontsize=font_size,
                          color=stamp_color, stroke_opacity=opacity_val,
                          fill_opacity=opacity_val)
        shape.commit()

    out = doc.tobytes()
    doc.close()
    return out


def add_measurement(
    pdf_bytes: bytes,
    page_num: int,
    points: List[Tuple[float, float]],
    scale_factor: float = 1.0,
    unit: str = "in",
    password: Optional[str] = None,
) -> bytes:
    """Draw measurement lines + labels on a PDF page.

    *points* are in PDF-point coordinates. For 2 points -> distance,
    3+ points -> perimeter (and area if polygon is closed).
    *scale_factor*: how many real-world *unit*s correspond to 1 inch on the page.
    """
    if len(points) < 2:
        raise PDFOpError("Need at least 2 points for a measurement.")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if doc.is_encrypted:
        if not password:
            doc.close()
            raise PDFOpError("PDF is encrypted. Provide a password.")
        if not doc.authenticate(password):
            doc.close()
            raise PDFOpError("Incorrect password for encrypted PDF.")

    idx = page_num - 1
    if idx < 0 or idx >= len(doc):
        doc.close()
        raise PDFOpError(f"Page {page_num} out of range (1..{len(doc)})")

    page = doc[idx]
    shape = page.new_shape()
    import math

    pts_per_unit = 72.0 / scale_factor  # PDF points per real-world unit

    total_dist = 0.0
    for i in range(len(points) - 1):
        p1 = fitz.Point(points[i])
        p2 = fitz.Point(points[i + 1])
        shape.draw_line(p1, p2)
        seg_len = math.hypot(p2.x - p1.x, p2.y - p1.y)
        total_dist += seg_len

        # Label each segment at midpoint
        mid = fitz.Point((p1.x + p2.x) / 2, (p1.y + p2.y) / 2)
        real_len = seg_len / pts_per_unit
        shape.insert_text((mid.x + 4, mid.y - 4), f"{real_len:.2f} {unit}", fontsize=9, color=(0.8, 0.0, 0.0))

    # Draw arrowheads at endpoints
    for i in range(len(points) - 1):
        p1 = fitz.Point(points[i])
        p2 = fitz.Point(points[i + 1])
        angle = math.atan2(p2.y - p1.y, p2.x - p1.x)
        arrow_len = 8
        for sign in (1, -1):
            ax = p2.x - arrow_len * math.cos(angle + sign * 0.4)
            ay = p2.y - arrow_len * math.sin(angle + sign * 0.4)
            shape.draw_line(p2, fitz.Point(ax, ay))

    shape.finish(color=(0.8, 0.0, 0.0), width=1.2, dashes="[4 2]")

    # Summary label near first point
    total_real = total_dist / pts_per_unit
    summary = f"Total: {total_real:.2f} {unit}"

    # Area for closed polygons (3+ points)
    if len(points) >= 3:
        # Shoelace formula
        area_pts = 0.0
        for i in range(len(points)):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % len(points)]
            area_pts += x1 * y2 - x2 * y1
        area_pts = abs(area_pts) / 2.0
        area_real = area_pts / (pts_per_unit ** 2)
        summary += f"  |  Area: {area_real:.2f} {unit}\u00b2"

    shape.insert_text((points[0][0], points[0][1] - 10), summary, fontsize=10, color=(0.8, 0.0, 0.0))
    shape.commit()

    out = doc.tobytes()
    doc.close()
    return out
