from __future__ import annotations

import io
import zipfile
from typing import Dict, List, Tuple

import streamlit as st

from pdf_ops import (
    PDFOpError,
    add_text_stamp,
    compress_pdf_best_effort,
    decrypt_pdf,
    delete_pages,
    encrypt_pdf,
    extract_pages,
    fill_form_fields,
    get_metadata,
    list_form_fields,
    merge_pdfs,
    ocr_to_searchable_pdf,
    page_count,
    reorder_pages,
    render_page_thumbnails,
    rotate_pages,
    set_metadata,
    split_all_pages,
    split_by_ranges,
    watermark_pdf,
)

st.set_page_config(page_title="PDF Manager", layout="wide")


def parse_pages_list(text: str) -> List[int]:
    """
    Parses:
      "1,2,5" -> [1,2,5]
      "1-3,8" -> [1,2,3,8]
    """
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
    # stable unique
    seen: List[int] = []
    for x in out:
        if x not in seen:
            seen.append(x)
    return seen


def parse_ranges(text: str) -> List[Tuple[int, int]]:
    """
    Parses "1-3, 5-7" -> [(1,3),(5,7)]
    """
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


st.title("📄 PDF Manager")

with st.sidebar:
    st.header("Upload")
    uploaded = st.file_uploader(
        "Upload one or more PDFs",
        type=["pdf"],
        accept_multiple_files=True,
    )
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

        if st.button("✅ Merge", type="primary"):
            try:
                selected = [(n, pdf_map[n]) for n in order]
                result = merge_pdfs(selected, passwords=pw_map)
                st.success(f"Merged OK • {bytes_size(len(result))}")
                st.download_button(
                    "⬇️ Download merged PDF",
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
        if st.button("✅ Split all pages"):
            try:
                parts = split_all_pages(base_bytes, password=pw or None)
                z = to_zip_bytes(parts)
                st.success(f"Created {len(parts)} PDFs • ZIP {bytes_size(len(z))}")
                st.download_button(
                    "⬇️ Download ZIP",
                    data=z,
                    file_name=f"{base_name}_split_pages.zip",
                    mime="application/zip",
                )
            except Exception as e:
                st.error(str(e))
    else:
        ranges_text = st.text_input("Ranges (e.g. 1-3, 4-10, 11-11)", value="1-1")
        if st.button("✅ Split by ranges"):
            try:
                ranges = parse_ranges(ranges_text)
                parts = split_by_ranges(base_bytes, ranges, password=pw or None)
                z = to_zip_bytes(parts)
                st.success(f"Created {len(parts)} PDFs • ZIP {bytes_size(len(z))}")
                st.download_button(
                    "⬇️ Download ZIP",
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

    if st.button("✅ Extract"):
        try:
            pages = parse_pages_list(pages_text)
            if not pages:
                raise PDFOpError("No pages selected.")
            result = extract_pages(base_bytes, pages, password=pw or None)
            st.success(f"Extracted {len(pages)} page(s) • {bytes_size(len(result))}")
            st.download_button(
                "⬇️ Download extracted PDF",
                data=result,
                file_name=out_name,
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))

# ---------- EDIT PAGES ----------
with tab_edit:
    st.subheader("Edit Pages (delete / reorder / rotate)")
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
    if st.button("🗑️ Delete"):
        try:
            pages = parse_pages_list(del_text)
            if not pages:
                raise PDFOpError("No pages selected for deletion.")
            result = delete_pages(base_bytes, pages, password=pw or None)
            st.success(f"Deleted {len(pages)} page(s) • {bytes_size(len(result))}")
            st.download_button(
                "⬇️ Download PDF",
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
    if st.button("🔀 Reorder"):
        try:
            order = [int(x.strip()) for x in reorder_text.split(",") if x.strip()]
            result = reorder_pages(base_bytes, order, password=pw or None)
            st.success(f"Reordered pages • {bytes_size(len(result))}")
            st.download_button(
                "⬇️ Download PDF",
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
    if st.button("⤾ Rotate"):
        try:
            pages = parse_pages_list(rot_pages_text) if rot_pages_text.strip() else None
            result = rotate_pages(base_bytes, rot, pages_1based=pages, password=pw or None)
            st.success(f"Rotated • {bytes_size(len(result))}")
            st.download_button(
                "⬇️ Download PDF",
                data=result,
                file_name=f"{base_name}_rotated.pdf",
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
            if st.button("Extract selected → PDF"):
                try:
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
            if st.button("Delete selected → PDF"):
                try:
                    if not selected_pages:
                        raise PDFOpError("Select at least one page.")
                    result = delete_pages(base_bytes, selected_pages, password=pw or None)
                    st.download_button(
                        "Download deleted PDF",
                        data=result,
                        file_name=f"{base_name}_deleted_selected.pdf",
                        mime="application/pdf",
                    )
                except Exception as e:
                    st.error(str(e))

        with colC:
            if st.button("Reorder to selection order → PDF"):
                try:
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

    if st.button("Run OCR → Searchable PDF", type="primary"):
        try:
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

        flatten = st.checkbox("Flatten (rasterize) after filling", value=False)

        if st.button("Apply form values"):
            try:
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

        if st.button("✅ Apply watermark"):
            try:
                result = watermark_pdf(
                    base_pdf_bytes=base_bytes,
                    watermark_pdf_bytes=wm_bytes,
                    watermark_page_1based=int(wm_page),
                    password_base=pw_base or None,
                    password_watermark=pw_wm or None,
                )
                st.success(f"Watermarked • {bytes_size(len(result))}")
                st.download_button(
                    "⬇️ Download PDF",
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

        if st.button("✅ Apply text stamp"):
            try:
                result = add_text_stamp(
                    base_bytes,
                    text=text,
                    font_size=int(font_size),
                    x=float(x),
                    y=float(y),
                    opacity=float(opacity),
                    password=pw_base or None,
                )
                st.success(f"Stamped • {bytes_size(len(result))}")
                st.download_button(
                    "⬇️ Download PDF",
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
        if st.button("🔎 View metadata"):
            try:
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

        if st.button("✅ Save metadata"):
            try:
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
                st.success(f"Metadata updated • {bytes_size(len(result))}")
                st.download_button(
                    "⬇️ Download PDF",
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

        if st.button("🔐 Encrypt", type="primary"):
            try:
                result = encrypt_pdf(
                    base_bytes,
                    user_password=user_pw,
                    owner_password=owner_pw or None,
                    password=existing_pw or None,
                )
                st.success(f"Encrypted • {bytes_size(len(result))}")
                st.download_button(
                    "⬇️ Download PDF",
                    data=result,
                    file_name=f"{base_name}_encrypted.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))

    else:
        pw = st.text_input("Current password", type="password", key="sec_decrypt_pw")
        if st.button("🔓 Decrypt", type="primary"):
            try:
                result = decrypt_pdf(base_bytes, password=pw)
                st.success(f"Decrypted • {bytes_size(len(result))}")
                st.download_button(
                    "⬇️ Download PDF",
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

    if st.button("🧹 Optimize / compress"):
        try:
            result = compress_pdf_best_effort(base_bytes, password=pw or None)
            st.success(f"Optimized • {bytes_size(len(result))}")
            st.download_button(
                "⬇️ Download PDF",
                data=result,
                file_name=f"{base_name}_optimized.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))
