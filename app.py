from __future__ import annotations

import io
import zipfile
from typing import Dict, List, Tuple

import streamlit as st

from pdf_ops import (
    PDFOpError,
    add_page_numbers,
    add_text_stamp,
    compress_pdf_best_effort,
    decrypt_pdf,
    delete_pages,
    encrypt_pdf,
    extract_pages,
    extract_text,
    fill_form_fields,
    get_metadata,
    images_to_pdf,
    insert_pages,
    list_form_fields,
    merge_pdfs,
    ocr_to_searchable_pdf,
    page_count,
    pdf_to_images,
    reorder_pages,
    render_page_thumbnails,
    rotate_pages,
    set_metadata,
    split_all_pages,
    split_by_ranges,
    watermark_pdf,
)

_VERSION = "0.3.0"

st.set_page_config(page_title="PDF Manager", layout="wide", page_icon="\U0001f4c4")

# ── Custom CSS theme ──────────────────────────────────────────────────────────
st.markdown("""
<style>
/* ---------- Sidebar ---------- */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #12141c 0%, #1a1d2b 100%);
}
section[data-testid="stSidebar"] .stMarkdown h1,
section[data-testid="stSidebar"] .stMarkdown h2,
section[data-testid="stSidebar"] .stMarkdown h3 {
    color: #c0b8ff;
}

/* ---------- Tab bar ---------- */
button[data-baseweb="tab"] {
    font-weight: 600;
    font-size: 0.85rem;
    border-radius: 8px 8px 0 0;
    padding: 0.55rem 1rem;
    transition: background 0.2s, color 0.2s;
}
button[data-baseweb="tab"]:hover {
    background: rgba(108,99,255,0.12);
}
button[data-baseweb="tab"][aria-selected="true"] {
    background: rgba(108,99,255,0.18);
    color: #9d95ff !important;
    border-bottom: 2px solid #6C63FF;
}

/* ---------- Primary buttons ---------- */
.stButton > button[kind="primary"],
.stButton > button[data-testid="stBaseButton-primary"] {
    background: linear-gradient(135deg, #6C63FF 0%, #8B83FF 100%);
    border: none;
    box-shadow: 0 2px 8px rgba(108,99,255,0.3);
    transition: transform 0.15s, box-shadow 0.15s;
}
.stButton > button[kind="primary"]:hover,
.stButton > button[data-testid="stBaseButton-primary"]:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 14px rgba(108,99,255,0.45);
}

/* ---------- All buttons: rounder ---------- */
.stButton > button, .stDownloadButton > button {
    border-radius: 8px;
}

/* ---------- Download buttons ---------- */
.stDownloadButton > button {
    border: 1px solid rgba(108,99,255,0.4);
    color: #b0aaff;
    transition: background 0.2s;
}
.stDownloadButton > button:hover {
    background: rgba(108,99,255,0.15);
}

/* ---------- File uploader ---------- */
section[data-testid="stFileUploader"] {
    border: 2px dashed rgba(108,99,255,0.35);
    border-radius: 12px;
    padding: 0.5rem;
    transition: border-color 0.2s;
}
section[data-testid="stFileUploader"]:hover {
    border-color: rgba(108,99,255,0.65);
}

/* ---------- Expander ---------- */
details[data-testid="stExpander"] {
    border: 1px solid rgba(108,99,255,0.2);
    border-radius: 10px;
}

/* ---------- Info card used in sidebar ---------- */
.file-info-card {
    background: rgba(108,99,255,0.08);
    border: 1px solid rgba(108,99,255,0.22);
    border-radius: 10px;
    padding: 0.65rem 0.85rem;
    margin-bottom: 0.5rem;
    font-size: 0.82rem;
    line-height: 1.55;
}
.file-info-card .fname {
    font-weight: 700;
    color: #c0b8ff;
    word-break: break-all;
}
.file-info-card .fmeta {
    color: #999;
}
.file-info-card .badge {
    display: inline-block;
    font-size: 0.7rem;
    padding: 1px 7px;
    border-radius: 6px;
    font-weight: 600;
}
.badge-ok   { background: rgba(46,204,113,0.18); color: #2ecc71; }
.badge-lock { background: rgba(231,76,60,0.18);  color: #e74c3c; }

/* ---------- Branded header ---------- */
.brand-header {
    padding: 0.3rem 0 0.6rem 0;
}
.brand-header h1 {
    font-size: 2rem;
    font-weight: 800;
    margin: 0;
    background: linear-gradient(135deg, #6C63FF, #b8b3ff);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
.brand-header .tagline {
    color: #888;
    font-size: 0.88rem;
    margin-top: 0.15rem;
}
.brand-header .ver {
    display: inline-block;
    font-size: 0.65rem;
    background: rgba(108,99,255,0.18);
    color: #9d95ff;
    padding: 1px 8px;
    border-radius: 6px;
    margin-left: 0.5rem;
    vertical-align: middle;
    font-weight: 600;
}

/* ---------- Metric cards for optimize ---------- */
.metric-row {
    display: flex;
    gap: 1rem;
    margin: 0.5rem 0;
}
.metric-card {
    flex: 1;
    background: rgba(108,99,255,0.07);
    border: 1px solid rgba(108,99,255,0.2);
    border-radius: 10px;
    padding: 0.75rem 1rem;
    text-align: center;
}
.metric-card .label { font-size: 0.75rem; color: #888; }
.metric-card .value { font-size: 1.3rem; font-weight: 700; color: #c0b8ff; }
.metric-card .delta-good { color: #2ecc71; font-size: 0.85rem; font-weight: 600; }
.metric-card .delta-bad  { color: #e74c3c; font-size: 0.85rem; font-weight: 600; }
</style>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────

def parse_pages_list(text: str) -> List[int]:
    text = (text or "").strip()
    if not text:
        return []
    out: List[int] = []
    parts = [p.strip() for p in text.split(",") if p.strip()]
    for p in parts:
        if "-" in p:
            a, b = p.split("-", 1)
            a, b = int(a.strip()), int(b.strip())
            if a > b:
                a, b = b, a
            out.extend(list(range(a, b + 1)))
        else:
            out.append(int(p))
    seen: List[int] = []
    for x in out:
        if x not in seen:
            seen.append(x)
    return seen


def parse_ranges(text: str) -> List[Tuple[int, int]]:
    text = (text or "").strip()
    if not text:
        return []
    out: List[Tuple[int, int]] = []
    parts = [p.strip() for p in text.split(",") if p.strip()]
    for p in parts:
        if "-" not in p:
            a = int(p)
            out.append((a, a))
        else:
            a, b = p.split("-", 1)
            out.append((int(a.strip()), int(b.strip())))
    return out


def to_zip_bytes(files: List[Tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            z.writestr(name, data)
    return buf.getvalue()


def bytes_size(n: int) -> str:
    x = float(n)
    for unit in ["B", "KB", "MB", "GB"]:
        if x < 1024:
            return f"{x:.0f} {unit}"
        x /= 1024
    return f"{x:.1f} TB"


# ── Branded header ────────────────────────────────────────────────────────────
st.markdown(f"""
<div class="brand-header">
    <h1>PDF Manager <span class="ver">v{_VERSION}</span></h1>
    <div class="tagline">Local-first PDF toolkit &mdash; no uploads, no tracking, no compromises</div>
</div>
""", unsafe_allow_html=True)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Upload")
    uploaded = st.file_uploader(
        "Upload one or more PDFs",
        type=["pdf"],
        accept_multiple_files=True,
    )

    # File info cards
    if uploaded:
        st.markdown("#### Uploaded files")
        for f in uploaded:
            raw = f.getvalue()
            size_str = bytes_size(len(raw))
            # Try to get page count
            try:
                n = page_count(raw)
                pages_str = f"{n} page{'s' if n != 1 else ''}"
            except Exception:
                pages_str = "? pages"
            # Check encryption
            try:
                from pypdf import PdfReader as _PR
                _r = _PR(io.BytesIO(raw))
                is_enc = _r.is_encrypted
            except Exception:
                is_enc = False
            enc_badge = (
                '<span class="badge badge-lock">Encrypted</span>'
                if is_enc
                else '<span class="badge badge-ok">Open</span>'
            )
            st.markdown(f"""
            <div class="file-info-card">
                <div class="fname">{f.name}</div>
                <div class="fmeta">{size_str} &middot; {pages_str} &middot; {enc_badge}</div>
            </div>
            """, unsafe_allow_html=True)

    st.divider()
    st.caption("Tip: For merge, the upload order matters. You can re-order in the Merge tool too.")

if not uploaded:
    st.info("Upload PDF(s) from the sidebar to begin.")
    st.stop()

# Cache uploaded bytes in session
st.session_state.pdfs = [(f.name, f.getvalue()) for f in uploaded]
pdf_map: Dict[str, bytes] = dict(st.session_state.pdfs)
pdf_names = list(pdf_map.keys())

tabs = st.tabs(
    [
        "Merge",
        "Split",
        "Extract",
        "Edit Pages",
        "Pages (Thumbnails)",
        "OCR",
        "Forms",
        "Watermark / Stamp",
        "Metadata",
        "Encrypt / Decrypt",
        "Optimize",
        "PDF to Images",
        "Images to PDF",
        "Extract Text",
        "Page Numbers",
        "Batch",
    ]
)

(
    tab_merge,
    tab_split,
    tab_extract,
    tab_edit,
    tab_pages,
    tab_ocr,
    tab_forms,
    tab_watermark,
    tab_meta,
    tab_security,
    tab_opt,
    tab_pdf2img,
    tab_img2pdf,
    tab_text,
    tab_pagenum,
    tab_batch,
) = tabs

# ---------- MERGE ----------
with tab_merge:
    st.subheader("Merge PDFs")
    st.write("Combine multiple PDFs into one.")

    order = st.multiselect(
        "Select PDFs (order = merge order)",
        options=pdf_names,
        default=pdf_names,
    )

    if not order:
        st.warning("Select at least one PDF.")
    else:
        pw_map: Dict[str, str] = {}
        with st.expander("Passwords (only if some inputs are encrypted)"):
            for name in order:
                pw_map[name] = st.text_input(
                    f"Password for {name}",
                    type="password",
                    key=f"merge_pw_{name}",
                )

        colA, colB = st.columns([1, 2])
        with colA:
            out_name = st.text_input("Output filename", value="merged.pdf")

        if st.button("Merge", type="primary"):
            try:
                with st.spinner("Merging PDFs..."):
                    selected = [(n, pdf_map[n]) for n in order]
                    result = merge_pdfs(selected, passwords=pw_map)
                st.success(f"Merged OK - {bytes_size(len(result))}")
                st.download_button(
                    "Download merged PDF",
                    data=result,
                    file_name=out_name,
                    mime="application/pdf",
                )
            except PDFOpError as e:
                st.error(str(e))
            except Exception as e:
                st.error(str(e))

# ---------- SPLIT ----------
with tab_split:
    st.subheader("Split PDF")
    base_name = st.selectbox("Choose a PDF to split", options=pdf_names, key="split_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="split_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
        st.caption(f"Pages: {n_pages}")
    except PDFOpError as e:
        st.error(str(e))
        st.stop()

    mode = st.radio("Split mode", ["All pages (ZIP)", "By ranges (ZIP)"], horizontal=True)

    if mode == "All pages (ZIP)":
        if st.button("Split all pages"):
            try:
                with st.spinner("Splitting PDF into individual pages..."):
                    parts = split_all_pages(base_bytes, password=pw or None)
                    z = to_zip_bytes(parts)
                st.success(f"Created {len(parts)} PDFs - ZIP {bytes_size(len(z))}")
                st.download_button(
                    "Download ZIP",
                    data=z,
                    file_name=f"{base_name}_split_pages.zip",
                    mime="application/zip",
                )
            except Exception as e:
                st.error(str(e))
    else:
        ranges_text = st.text_input("Ranges (e.g. 1-3, 4-10, 11-11)", value="1-1")
        if st.button("Split by ranges"):
            try:
                with st.spinner("Splitting PDF by ranges..."):
                    ranges = parse_ranges(ranges_text)
                    parts = split_by_ranges(base_bytes, ranges, password=pw or None)
                    z = to_zip_bytes(parts)
                st.success(f"Created {len(parts)} PDFs - ZIP {bytes_size(len(z))}")
                st.download_button(
                    "Download ZIP",
                    data=z,
                    file_name=f"{base_name}_split_ranges.zip",
                    mime="application/zip",
                )
            except Exception as e:
                st.error(str(e))

# ---------- EXTRACT ----------
with tab_extract:
    st.subheader("Extract Pages")
    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="extract_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="extract_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
        st.caption(f"Pages: {n_pages}")
    except PDFOpError as e:
        st.error(str(e))
        st.stop()

    pages_text = st.text_input("Pages to extract (e.g. 1,2,5 or 1-3,8)", value="1")
    out_name = st.text_input("Output filename", value=f"{base_name}_extracted.pdf")

    if st.button("Extract"):
        try:
            with st.spinner("Extracting pages..."):
                pages = parse_pages_list(pages_text)
                if not pages:
                    raise PDFOpError("No pages selected.")
                result = extract_pages(base_bytes, pages, password=pw or None)
            st.success(f"Extracted {len(pages)} page(s) - {bytes_size(len(result))}")
            st.download_button(
                "Download extracted PDF",
                data=result,
                file_name=out_name,
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))

# ---------- EDIT PAGES ----------
with tab_edit:
    st.subheader("Edit Pages (delete / reorder / rotate / insert)")
    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="edit_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="edit_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
        st.caption(f"Pages: {n_pages}")
    except PDFOpError as e:
        st.error(str(e))
        st.stop()

    st.markdown("### Delete pages")
    del_text = st.text_input("Pages to delete (e.g. 2,4 or 10-12)", value="")
    if st.button("Delete pages"):
        try:
            with st.spinner("Deleting pages..."):
                pages = parse_pages_list(del_text)
                if not pages:
                    raise PDFOpError("No pages selected for deletion.")
                result = delete_pages(base_bytes, pages, password=pw or None)
            st.success(f"Deleted {len(pages)} page(s) - {bytes_size(len(result))}")
            st.download_button(
                "Download PDF",
                data=result,
                file_name=f"{base_name}_deleted.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))

    st.divider()
    st.markdown("### Reorder pages")
    st.write("Provide a full permutation like: `3,1,2,...` (must include every page exactly once).")
    reorder_text = st.text_input("New order", value=",".join(str(i) for i in range(1, n_pages + 1)))
    if st.button("Reorder"):
        try:
            with st.spinner("Reordering pages..."):
                order = [int(x.strip()) for x in reorder_text.split(",") if x.strip()]
                result = reorder_pages(base_bytes, order, password=pw or None)
            st.success(f"Reordered pages - {bytes_size(len(result))}")
            st.download_button(
                "Download PDF",
                data=result,
                file_name=f"{base_name}_reordered.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))

    st.divider()
    st.markdown("### Rotate pages")
    rot = st.selectbox("Rotation", options=[90, 180, 270, -90, -180, -270], index=0)
    rot_pages_text = st.text_input("Pages to rotate (blank = all pages)", value="")
    if st.button("Rotate"):
        try:
            with st.spinner("Rotating pages..."):
                pages = parse_pages_list(rot_pages_text) if rot_pages_text.strip() else None
                result = rotate_pages(base_bytes, rot, pages_1based=pages, password=pw or None)
            st.success(f"Rotated - {bytes_size(len(result))}")
            st.download_button(
                "Download PDF",
                data=result,
                file_name=f"{base_name}_rotated.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))

    st.divider()
    st.markdown("### Insert pages")
    insert_pos = st.number_input(
        "Insert after page (0 = before first page)",
        min_value=0, max_value=n_pages, value=n_pages, step=1, key="insert_pos",
    )
    insert_mode = st.radio("Insert", ["Blank pages", "Pages from another PDF"], horizontal=True, key="insert_mode")

    if insert_mode == "Blank pages":
        blank_count = st.number_input("Number of blank pages", min_value=1, max_value=100, value=1, step=1, key="blank_count")
        if st.button("Insert blank pages"):
            try:
                with st.spinner("Inserting blank pages..."):
                    result = insert_pages(
                        base_bytes,
                        insert_after=int(insert_pos),
                        count=int(blank_count),
                        password=pw or None,
                    )
                st.success(f"Inserted {blank_count} blank page(s) - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_inserted.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))
    else:
        src_name = st.selectbox("Source PDF", options=pdf_names, key="insert_src_pdf")
        src_bytes = pdf_map[src_name]
        src_pw = st.text_input("Source PDF password (if encrypted)", type="password", key="insert_src_pw")
        src_pages_text = st.text_input("Pages from source (blank = all)", value="", key="insert_src_pages")
        if st.button("Insert pages from source"):
            try:
                with st.spinner("Inserting pages..."):
                    src_pages = parse_pages_list(src_pages_text) if src_pages_text.strip() else None
                    result = insert_pages(
                        base_bytes,
                        insert_after=int(insert_pos),
                        source_bytes=src_bytes,
                        source_pages=src_pages,
                        password=pw or None,
                        source_password=src_pw or None,
                    )
                st.success(f"Pages inserted - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_inserted.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))

# ---------- PAGES (THUMBNAILS) ----------
with tab_pages:
    st.subheader("Pages: thumbnails + selection")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="thumb_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="thumb_pw")
    max_dim = st.slider("Thumbnail size", 120, 420, 240, 20)

    thumbs_key = f"thumbs::{base_name}::{max_dim}"
    if st.button("Generate thumbnails"):
        try:
            with st.spinner("Generating thumbnails..."):
                thumbs = render_page_thumbnails(base_bytes, password=pw or None, max_dim=max_dim)
            st.session_state[thumbs_key] = thumbs
            st.success(f"Rendered {len(thumbs)} thumbnails.")
        except Exception as e:
            st.error(str(e))

    thumbs = st.session_state.get(thumbs_key)
    if thumbs:
        st.caption("Select pages. Selection order is preserved.")
        selected_pages: List[int] = []

        cols = st.columns(4)
        for idx, (pno, png) in enumerate(thumbs):
            with cols[idx % 4]:
                st.image(png, caption=f"Page {pno}", use_container_width=True)
                if st.checkbox(f"Select {pno}", key=f"sel_{base_name}_{pno}"):
                    selected_pages.append(pno)

        st.write("Selected:", selected_pages if selected_pages else "None")

        colA, colB, colC = st.columns(3)

        with colA:
            if st.button("Extract selected"):
                try:
                    with st.spinner("Extracting selected pages..."):
                        if not selected_pages:
                            raise PDFOpError("Select at least one page.")
                        result = extract_pages(base_bytes, selected_pages, password=pw or None)
                    st.download_button(
                        "Download extracted PDF",
                        data=result,
                        file_name=f"{base_name}_selected.pdf",
                        mime="application/pdf",
                    )
                except Exception as e:
                    st.error(str(e))

        with colB:
            if st.button("Delete selected"):
                try:
                    with st.spinner("Deleting selected pages..."):
                        if not selected_pages:
                            raise PDFOpError("Select at least one page.")
                        result = delete_pages(base_bytes, selected_pages, password=pw or None)
                    st.download_button(
                        "Download result PDF",
                        data=result,
                        file_name=f"{base_name}_deleted_selected.pdf",
                        mime="application/pdf",
                    )
                except Exception as e:
                    st.error(str(e))

        with colC:
            if st.button("Reorder to selection"):
                try:
                    with st.spinner("Reordering pages..."):
                        if not selected_pages:
                            raise PDFOpError("Select at least one page.")
                        n = page_count(base_bytes, password=pw or None)
                        rest = [p for p in range(1, n + 1) if p not in selected_pages]
                        new_order = selected_pages + rest
                        result = reorder_pages(base_bytes, new_order, password=pw or None)
                    st.download_button(
                        "Download reordered PDF",
                        data=result,
                        file_name=f"{base_name}_reordered_selected_first.pdf",
                        mime="application/pdf",
                    )
                except Exception as e:
                    st.error(str(e))

# ---------- OCR ----------
with tab_ocr:
    st.subheader("OCR: make scanned PDFs searchable")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="ocr_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="ocr_pw")

    lang = st.text_input("Tesseract language(s)", value="eng")
    dpi = st.slider("OCR DPI", 150, 400, 300, 50)

    if st.button("Run OCR", type="primary"):
        try:
            with st.spinner("Running OCR... this may take a while for large documents."):
                result = ocr_to_searchable_pdf(base_bytes, password=pw or None, lang=lang, dpi=int(dpi))
            st.success("OCR complete.")
            st.download_button(
                "Download searchable PDF",
                data=result,
                file_name=f"{base_name}_ocr.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))
            st.info("Tip: ensure Tesseract is installed and on PATH (or configured).")

# ---------- FORMS ----------
with tab_forms:
    st.subheader("Forms: fill + flatten")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="form_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="form_pw")

    if st.button("Load form fields"):
        try:
            with st.spinner("Reading form fields..."):
                fields = list_form_fields(base_bytes, password=pw or None)
            st.session_state["form_fields"] = fields
            st.success(f"Found {len(fields)} field(s).")
        except Exception as e:
            st.error(str(e))

    fields = st.session_state.get("form_fields", {})
    if fields:
        st.caption("Edit values below, then Fill or Fill+Flatten.")
        edited: Dict[str, str] = {}
        for k, v in fields.items():
            edited[k] = st.text_input(k, value=v, key=f"ff_{k}")

        flatten = st.checkbox("Flatten after filling (removes form interactivity)", value=False)

        if st.button("Apply form values"):
            try:
                with st.spinner("Filling form fields..."):
                    result = fill_form_fields(base_bytes, edited, password=pw or None, flatten=flatten)
                out_name = f"{base_name}_filled.pdf" if not flatten else f"{base_name}_filled_flattened.pdf"
                st.download_button(
                    "Download result",
                    data=result,
                    file_name=out_name,
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))

# ---------- WATERMARK / STAMP ----------
with tab_watermark:
    st.subheader("Watermark / Text Stamp")
    base_name = st.selectbox("Base PDF", options=pdf_names, key="wm_base")
    base_bytes = pdf_map[base_name]
    pw_base = st.text_input("Base PDF password (if encrypted)", type="password", key="wm_base_pw")

    tool = st.radio("Tool", ["PDF watermark (overlay another PDF)", "Text stamp"], horizontal=True)

    if tool == "PDF watermark (overlay another PDF)":
        wm_name = st.selectbox("Watermark PDF", options=pdf_names, key="wm_pdf")
        wm_bytes = pdf_map[wm_name]
        pw_wm = st.text_input("Watermark PDF password (if encrypted)", type="password", key="wm_pw")
        wm_page = st.number_input("Watermark page (1-based)", min_value=1, value=1, step=1)

        if st.button("Apply watermark"):
            try:
                with st.spinner("Applying watermark..."):
                    result = watermark_pdf(
                        base_pdf_bytes=base_bytes,
                        watermark_pdf_bytes=wm_bytes,
                        watermark_page_1based=int(wm_page),
                        password_base=pw_base or None,
                        password_watermark=pw_wm or None,
                    )
                st.success(f"Watermarked - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_watermarked.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))
    else:
        text = st.text_input("Stamp text", value="CONFIDENTIAL")
        font_size = st.number_input("Font size", min_value=6, max_value=120, value=24, step=1)
        x = st.number_input("X (points)", min_value=0.0, value=72.0, step=1.0)
        y = st.number_input("Y (points)", min_value=0.0, value=72.0, step=1.0)
        opacity = st.slider("Opacity", min_value=0.0, max_value=1.0, value=0.4)

        if st.button("Apply text stamp"):
            try:
                with st.spinner("Stamping text..."):
                    result = add_text_stamp(
                        base_bytes,
                        text=text,
                        font_size=int(font_size),
                        x=float(x),
                        y=float(y),
                        opacity=float(opacity),
                        password=pw_base or None,
                    )
                st.success(f"Stamped - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_stamped.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))

# ---------- METADATA ----------
with tab_meta:
    st.subheader("Metadata")
    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="meta_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="meta_pw")

    col1, col2 = st.columns(2)

    with col1:
        if st.button("View metadata"):
            try:
                with st.spinner("Reading metadata..."):
                    meta = get_metadata(base_bytes, password=pw or None)
                if not meta:
                    st.info("No metadata found.")
                else:
                    st.json(meta)
            except Exception as e:
                st.error(str(e))

    with col2:
        st.write("Edit common fields (leave blank to keep unchanged).")
        title = st.text_input("Title", value="")
        author = st.text_input("Author", value="")
        subject = st.text_input("Subject", value="")
        keywords = st.text_input("Keywords", value="")

        if st.button("Save metadata"):
            try:
                with st.spinner("Updating metadata..."):
                    updates: Dict[str, str] = {}
                    if title.strip():
                        updates["/Title"] = title.strip()
                    if author.strip():
                        updates["/Author"] = author.strip()
                    if subject.strip():
                        updates["/Subject"] = subject.strip()
                    if keywords.strip():
                        updates["/Keywords"] = keywords.strip()

                    if not updates:
                        raise PDFOpError("No metadata updates provided.")

                    result = set_metadata(base_bytes, updates=updates, password=pw or None)
                st.success(f"Metadata updated - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_metadata.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))

# ---------- SECURITY ----------
with tab_security:
    st.subheader("Encrypt / Decrypt")
    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="sec_pdf")
    base_bytes = pdf_map[base_name]

    action = st.radio("Action", ["Encrypt", "Decrypt"], horizontal=True)

    if action == "Encrypt":
        existing_pw = st.text_input("Existing password (if encrypted already)", type="password", key="sec_existing_pw")
        user_pw = st.text_input("New user password", type="password", key="sec_user_pw")
        owner_pw = st.text_input("New owner password (optional)", type="password", key="sec_owner_pw")

        if st.button("Encrypt", type="primary"):
            try:
                with st.spinner("Encrypting PDF..."):
                    result = encrypt_pdf(
                        base_bytes,
                        user_password=user_pw,
                        owner_password=owner_pw or None,
                        password=existing_pw or None,
                    )
                st.success(f"Encrypted - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_encrypted.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))

    else:
        pw = st.text_input("Current password", type="password", key="sec_decrypt_pw")
        if st.button("Decrypt", type="primary"):
            try:
                with st.spinner("Decrypting PDF..."):
                    result = decrypt_pdf(base_bytes, password=pw)
                st.success(f"Decrypted - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_decrypted.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))

# ---------- OPTIMIZE ----------
with tab_opt:
    st.subheader("Optimize (best-effort)")
    st.write("Attempts to reduce size / clean PDF streams using PyMuPDF save optimization.")
    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="opt_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="opt_pw")

    st.caption(f"Original size: **{bytes_size(len(base_bytes))}**")

    if st.button("Optimize / compress", type="primary"):
        try:
            with st.spinner("Optimizing PDF..."):
                result = compress_pdf_best_effort(base_bytes, password=pw or None)

            orig = len(base_bytes)
            opt = len(result)
            if orig > 0:
                pct = (1 - opt / orig) * 100
            else:
                pct = 0.0

            if pct >= 0:
                delta_cls = "delta-good"
                delta_str = f"-{pct:.1f}%"
            else:
                delta_cls = "delta-bad"
                delta_str = f"+{abs(pct):.1f}%"

            st.markdown(f"""
            <div class="metric-row">
                <div class="metric-card">
                    <div class="label">Original</div>
                    <div class="value">{bytes_size(orig)}</div>
                </div>
                <div class="metric-card">
                    <div class="label">Optimized</div>
                    <div class="value">{bytes_size(opt)}</div>
                </div>
                <div class="metric-card">
                    <div class="label">Reduction</div>
                    <div class="value"><span class="{delta_cls}">{delta_str}</span></div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            st.download_button(
                "Download optimized PDF",
                data=result,
                file_name=f"{base_name}_optimized.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))

# ---------- PDF TO IMAGES ----------
with tab_pdf2img:
    st.subheader("PDF to Images")
    st.write("Convert PDF pages to PNG or JPG images.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="pdf2img_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="pdf2img_pw")

    col1, col2 = st.columns(2)
    with col1:
        img_format = st.selectbox("Image format", ["PNG", "JPG"], key="pdf2img_fmt")
    with col2:
        img_dpi = st.slider("DPI", min_value=72, max_value=600, value=150, step=10, key="pdf2img_dpi")

    pages_text = st.text_input("Pages (blank = all)", value="", key="pdf2img_pages")

    if st.button("Convert to images", type="primary", key="pdf2img_btn"):
        try:
            with st.spinner("Converting pages to images..."):
                sel_pages = parse_pages_list(pages_text) if pages_text.strip() else None
                images = pdf_to_images(
                    base_bytes,
                    format=img_format.lower(),
                    dpi=int(img_dpi),
                    pages=sel_pages,
                    password=pw or None,
                )
                z = to_zip_bytes(images)
            st.success(f"Converted {len(images)} page(s) - ZIP {bytes_size(len(z))}")
            st.download_button(
                "Download ZIP",
                data=z,
                file_name=f"{base_name}_images.zip",
                mime="application/zip",
            )
        except Exception as e:
            st.error(str(e))

# ---------- IMAGES TO PDF ----------
with tab_img2pdf:
    st.subheader("Images to PDF")
    st.write("Combine images into a single PDF.")

    img_files = st.file_uploader(
        "Upload images",
        type=["png", "jpg", "jpeg", "bmp", "tiff", "webp"],
        accept_multiple_files=True,
        key="img2pdf_upload",
    )

    if img_files:
        img_names = [f.name for f in img_files]
        img_order = st.multiselect(
            "Image order (drag to reorder)",
            options=img_names,
            default=img_names,
            key="img2pdf_order",
        )
        img_page_size = st.selectbox("Page size", ["auto", "a4", "letter"], key="img2pdf_size")

        if st.button("Create PDF", type="primary", key="img2pdf_btn"):
            try:
                with st.spinner("Creating PDF from images..."):
                    img_map = {f.name: f.getvalue() for f in img_files}
                    ordered = [(n, img_map[n]) for n in img_order if n in img_map]
                    if not ordered:
                        raise PDFOpError("No images selected.")
                    result = images_to_pdf(ordered, page_size=img_page_size)
                st.success(f"Created PDF - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name="images_combined.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))
    else:
        st.info("Upload one or more images to begin.")

# ---------- EXTRACT TEXT ----------
with tab_text:
    st.subheader("Extract Text")
    st.write("Extract text content from PDF pages.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="text_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="text_pw")
    pages_text = st.text_input("Pages (blank = all)", value="", key="text_pages")

    if st.button("Extract text", type="primary", key="text_btn"):
        try:
            with st.spinner("Extracting text..."):
                sel_pages = parse_pages_list(pages_text) if pages_text.strip() else None
                page_texts = extract_text(base_bytes, password=pw or None, pages=sel_pages)

            st.success(f"Extracted text from {len(page_texts)} page(s).")

            # Display per-page text
            all_text = ""
            for pno, txt in page_texts:
                st.markdown(f"**Page {pno}**")
                st.text_area(f"Page {pno} text", value=txt, height=200, key=f"text_page_{pno}")
                all_text += f"--- Page {pno} ---\n{txt}\n\n"

            st.download_button(
                "Download as .txt",
                data=all_text.encode("utf-8"),
                file_name=f"{base_name}_text.txt",
                mime="text/plain",
            )
        except Exception as e:
            st.error(str(e))

# ---------- PAGE NUMBERS ----------
with tab_pagenum:
    st.subheader("Add Page Numbers")
    st.write("Add page numbers to every page of a PDF.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="pagenum_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="pagenum_pw")

    position = st.selectbox(
        "Position",
        ["bottom-center", "bottom-left", "bottom-right", "top-center", "top-left", "top-right"],
        key="pagenum_pos",
    )
    fmt_str = st.text_input("Format string", value="Page {n} of {total}", key="pagenum_fmt")

    col1, col2, col3 = st.columns(3)
    with col1:
        pn_font_size = st.number_input("Font size", min_value=6, max_value=48, value=10, step=1, key="pagenum_fs")
    with col2:
        pn_margin = st.number_input("Margin (points)", min_value=10.0, max_value=200.0, value=36.0, step=1.0, key="pagenum_margin")
    with col3:
        pn_start = st.number_input("Start number", min_value=0, max_value=9999, value=1, step=1, key="pagenum_start")

    if st.button("Add page numbers", type="primary", key="pagenum_btn"):
        try:
            with st.spinner("Adding page numbers..."):
                result = add_page_numbers(
                    base_bytes,
                    position=position,
                    format_str=fmt_str,
                    font_size=int(pn_font_size),
                    margin=float(pn_margin),
                    start_num=int(pn_start),
                    password=pw or None,
                )
            st.success(f"Page numbers added - {bytes_size(len(result))}")
            st.download_button(
                "Download PDF",
                data=result,
                file_name=f"{base_name}_numbered.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))

# ---------- BATCH OPERATIONS ----------
with tab_batch:
    st.subheader("Batch Operations")
    st.write("Apply an operation to all uploaded PDFs at once.")

    batch_op = st.selectbox(
        "Operation",
        ["Optimize all", "Add page numbers to all", "OCR all", "Rotate all", "Watermark all (text stamp)"],
        key="batch_op",
    )

    # Operation-specific options
    batch_opts: dict = {}
    if batch_op == "Add page numbers to all":
        batch_opts["position"] = st.selectbox(
            "Position", ["bottom-center", "bottom-left", "bottom-right", "top-center", "top-left", "top-right"],
            key="batch_pn_pos",
        )
        batch_opts["format_str"] = st.text_input("Format string", value="Page {n} of {total}", key="batch_pn_fmt")
        batch_opts["font_size"] = st.number_input("Font size", min_value=6, max_value=48, value=10, step=1, key="batch_pn_fs")
    elif batch_op == "OCR all":
        batch_opts["lang"] = st.text_input("Tesseract language(s)", value="eng", key="batch_ocr_lang")
        batch_opts["dpi"] = st.slider("OCR DPI", 150, 400, 300, 50, key="batch_ocr_dpi")
    elif batch_op == "Rotate all":
        batch_opts["rotation"] = st.selectbox("Rotation", [90, 180, 270, -90, -180, -270], key="batch_rot")
    elif batch_op == "Watermark all (text stamp)":
        batch_opts["text"] = st.text_input("Stamp text", value="CONFIDENTIAL", key="batch_wm_text")
        batch_opts["font_size"] = st.number_input("Font size", min_value=6, max_value=120, value=24, step=1, key="batch_wm_fs")
        batch_opts["opacity"] = st.slider("Opacity", 0.0, 1.0, 0.4, key="batch_wm_op")

    if st.button("Run batch operation", type="primary", key="batch_btn"):
        results: list[tuple[str, bytes]] = []
        errors: list[str] = []
        progress = st.progress(0, text="Processing...")

        for idx, (name, data) in enumerate(st.session_state.pdfs):
            progress.progress((idx) / len(st.session_state.pdfs), text=f"Processing {name}...")
            try:
                if batch_op == "Optimize all":
                    out = compress_pdf_best_effort(data)
                    results.append((f"{name}_optimized.pdf", out))
                elif batch_op == "Add page numbers to all":
                    out = add_page_numbers(
                        data,
                        position=batch_opts["position"],
                        format_str=batch_opts["format_str"],
                        font_size=int(batch_opts["font_size"]),
                    )
                    results.append((f"{name}_numbered.pdf", out))
                elif batch_op == "OCR all":
                    out = ocr_to_searchable_pdf(data, lang=batch_opts["lang"], dpi=int(batch_opts["dpi"]))
                    results.append((f"{name}_ocr.pdf", out))
                elif batch_op == "Rotate all":
                    out = rotate_pages(data, int(batch_opts["rotation"]))
                    results.append((f"{name}_rotated.pdf", out))
                elif batch_op == "Watermark all (text stamp)":
                    out = add_text_stamp(
                        data,
                        text=batch_opts["text"],
                        font_size=int(batch_opts["font_size"]),
                        opacity=float(batch_opts["opacity"]),
                    )
                    results.append((f"{name}_stamped.pdf", out))
            except Exception as e:
                errors.append(f"{name}: {e}")

        progress.progress(1.0, text="Done!")

        if errors:
            st.warning(f"{len(errors)} file(s) had errors:")
            for err in errors:
                st.caption(f"- {err}")

        if results:
            st.success(f"Processed {len(results)} file(s) successfully.")
            z = to_zip_bytes(results)
            st.download_button(
                "Download results as ZIP",
                data=z,
                file_name="batch_results.zip",
                mime="application/zip",
            )
        elif not errors:
            st.info("No files to process.")
