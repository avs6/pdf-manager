from __future__ import annotations

import io
import json
import os
import datetime
import zipfile
from typing import Dict, List, Tuple
from pathlib import Path
import streamlit.components.v1 as components
import streamlit as st
import hashlib

from dotenv import load_dotenv
load_dotenv()

try:
    from streamlit_sortables import sort_items
    _HAS_SORTABLES = True
except ImportError:
    _HAS_SORTABLES = False

from analytics import record_event, render_admin_analytics

from pdf_ops import (
    PDFOpError,
    add_header_footer,
    add_page_numbers,
    add_text_stamp,
    audit_pdf,
    auto_convert_to_pdf,
    booklet_impose,
    compress_pdf_best_effort,
    crop_pages,
    decrypt_pdf,
    delete_pages,
    detect_text_layer,
    diff_pdfs,
    docx_to_pdf,
    encrypt_pdf,
    extract_embedded_images,
    extract_links,
    extract_pages,
    extract_text,
    fill_form_fields,
    flatten_pdf,
    flatten_selective,
    get_bookmarks,
    get_metadata,
    images_to_pdf,
    insert_pages,
    interleave_pdfs,
    list_form_fields,
    merge_pdfs,
    nup_pages,
    ocr_extract_text,
    ocr_to_hocr,
    ocr_to_searchable_pdf,
    page_count,
    pdf_to_docx,
    pdf_to_images,
    pdf_to_pptx,
    pptx_to_pdf,
    redact_text,
    reorder_pages,
    render_page_thumbnails,
    resize_pages,
    reverse_pages,
    rotate_pages,
    sanitize_pdf,
    search_text_in_pdf,
    set_bookmarks,
    set_metadata,
    split_all_pages,
    split_by_bookmarks,
    split_by_ranges,
    url_to_pdf,
    watermark_pdf,
    extract_tables,
    pdf_to_markdown,
    detect_barcodes,
    page_size_report,
    split_by_orientation,
    duplicate_pages,
    replace_page,
)

_VERSION = "0.6.0"
_TAGLINE = "Local-first PDF workspace for editing, conversion, OCR, review, and export"

_ASSETS_DIR = Path(__file__).parent / "assets"


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""

def _inject_assets() -> None:
    # Load theme assets from the bundled assets directory when present.
    try:
        css = _read_text(_ASSETS_DIR / "styles.css")
        if css:
            st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    except Exception:
        pass

    try:
        js = _read_text(_ASSETS_DIR / "script.js")
        if js:
            st.markdown(f"<script>{js}</script>", unsafe_allow_html=True)
    except Exception:
        pass

def _begin_shell() -> None:
    st.markdown(
        """
        <div class="saas-shell">
          <div class="saas-main">
        """,
        unsafe_allow_html=True,
    )


def _end_shell() -> None:
    st.markdown(
        """
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.set_page_config(page_title="GhostPDF", layout="wide", page_icon="\U0001f47b", initial_sidebar_state="expanded")
st.markdown("""
<style>

/* Hide top right toolbar (includes Deploy) */
[data-testid="stToolbar"] {
    display: none !important;
}

/* Hide Streamlit header decoration */
[data-testid="stDecoration"] {
    display: none !important;
}

/* Hide footer */
footer {
    display: none !important;
}

/* Hide main menu (three dots) */
#MainMenu {
    visibility: hidden;
}

</style>
""", unsafe_allow_html=True)

# ── Auth (no full gate — freemium model) ──────────────────────────────────────
from auth import init_auth_state, check_auth_callback, render_login_page
init_auth_state()
check_auth_callback()

# ── Pipeline operation definitions ────────────────────────────────────────────
PIPELINE_OPS = {
    "optimize":      {"label": "Optimize",          "config_fields": []},
    "page_numbers":  {"label": "Add Page Numbers",  "config_fields": ["position", "format_str", "font_size"]},
    "header_footer": {"label": "Add Header/Footer", "config_fields": ["header_text", "footer_text", "font_size"]},
    "rotate":        {"label": "Rotate",            "config_fields": ["rotation"]},
    "watermark":     {"label": "Watermark (Text)",  "config_fields": ["text", "font_size", "opacity"]},
    "resize":        {"label": "Resize",            "config_fields": ["target_size", "mode"]},
    "flatten":       {"label": "Flatten",           "config_fields": []},
    "reverse":       {"label": "Reverse Pages",     "config_fields": []},
    "ocr":           {"label": "OCR",               "config_fields": ["lang", "dpi"]},
}

# ── Tool group definitions ────────────────────────────────────────────────────
TOOL_GROUPS = {
    "Combine & Split": {
        "📎 Merge & Interleave": "merge",
        "✂️ Split": "split",
        "📑 Split by Bookmarks": "splitbm",
    },
    "Page Tools": {
        "📄 Edit Pages": "edit",
        "📐 Page Format": "pagefmt",
        "📑 Extract Pages": "extract",
        "📰 Layout": "layout",
        "📏 Page Size Report": "pagesizes",
        "🔀 Split by Orientation": "splitorient",
        "📋 Duplicate Pages": "dupepages",
        "🔄 Replace Page": "replacepage",
    },
    "Convert": {
        "🔄 Convert Hub": "convert",
    },
    "Content": {
        "📝 Text & OCR": "textocr",
        "🔎 Search": "search",
        "██ Redact": "redact",
        "📋 Forms": "forms",
        "🔖 Bookmarks": "bookmarks",
        "💧 Watermark / Stamp": "watermark",
        "🖼️ Extract Images": "extractimg",
        "🔗 Links": "links",
        "📊 Tables": "tables",
        "📝 PDF → Markdown": "pdf2md",
        "📱 Barcode / QR": "barcode",
    },
    "View & Annotate": {
        "👁️ PDF Viewer": "viewer",
        "✏️ Annotate": "annotate",
        "👀 Side-by-Side": "sidebyside",
    },
    "Review & Security": {
        "📊 Diff / Compare": "diff",
        "📋 Audit Report": "audit",
        "🔒 Security Hub": "securityhub",
    },
    "Automation & Files": {
        "⚙️ Batch Operations": "batch",
        "🔗 Pipeline Builder": "pipeline",
        "📂 Files & History": "fileshub",
        "📧 Email Result": "email",
        "☁️ Cloud Export": "cloudexport",
    },
}

# ── Free / Premium tier classification ────────────────────────────────────────
FREE_TOOLS = {"home", "merge", "split", "edit", "extract", "convert", "search", "watermark", "viewer"}

# Build reverse lookup: tool_key -> display label
_TOOL_KEY_TO_LABEL: Dict[str, str] = {}
for _grp in TOOL_GROUPS.values():
    for _label, _key in _grp.items():
        _TOOL_KEY_TO_LABEL[_key] = _label

# ── Custom CSS theme (Blue / Teal — Glassmorphism) ───────────────────────────

_inject_assets()
_begin_shell()

# ── Helpers ───────────────────────────────────────────────────────────────────
import hashlib
import re
def _bytes_sha1(data: bytes, n: int = 12) -> str:
    return hashlib.sha1(data).hexdigest()[:n]

def _uploaded_file_id(f) -> str:
    # streamlit UploadedFile supports getvalue()
    return _bytes_sha1(f.getvalue())

def _safe_slug(s: str, max_len: int = 60) -> str:
    s = re.sub(r"[^a-zA-Z0-9._-]+", "_", s).strip("_")
    return s[:max_len] if len(s) > max_len else s

def _stable_id(*parts: str, n: int = 10) -> str:
    raw = "||".join(parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:n]

def make_key(prefix: str, filename: str, pno: int, extra: str = "") -> str:
    # prefix helps avoid collisions across sections (home/grid/sidebar/etc.)
    slug = _safe_slug(filename)
    sid = _stable_id(filename, str(pno), extra, prefix)
    return f"{prefix}_{slug}_{pno}_{sid}"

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


# ── Template persistence helpers ──────────────────────────────────────────────
_TEMPLATES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipeline_templates.json")


def _load_templates_from_disk() -> dict:
    try:
        with open(_TEMPLATES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_templates_to_disk() -> None:
    try:
        with open(_TEMPLATES_FILE, "w", encoding="utf-8") as f:
            json.dump(st.session_state.get("pipeline_templates", {}), f, indent=2)
    except Exception:
        pass


# ── Session state defaults ────────────────────────────────────────────────────
if "active_tool" not in st.session_state:
    st.session_state["active_tool"] = "home"
if "pipeline_steps" not in st.session_state:
    st.session_state["pipeline_steps"] = []
if "pipeline_templates" not in st.session_state:
    defaults = {
        "Office Standard": [
            {"op": "optimize", "config": {}},
            {"op": "page_numbers", "config": {"position": "bottom-center", "format_str": "Page {n} of {total}", "font_size": 10}},
        ],
        "Confidential": [
            {"op": "watermark", "config": {"text": "CONFIDENTIAL", "font_size": 48, "opacity": 0.3}},
            {"op": "flatten", "config": {}},
        ],
    }
    disk = _load_templates_from_disk()
    defaults.update(disk)
    st.session_state["pipeline_templates"] = defaults
if "pipeline_result" not in st.session_state:
    st.session_state["pipeline_result"] = None
if "op_history" not in st.session_state:
    st.session_state["op_history"] = []


def set_tool(key: str) -> None:
    st.session_state["active_tool"] = key


# ── Pipeline & history helpers ────────────────────────────────────────────────

def _record_history(operation_type: str, input_filename: str, output_bytes: bytes, display_name: str | None = None) -> None:
    entry = {
        "name": display_name or f"{operation_type} → {input_filename}",
        "input_filename": input_filename,
        "output_bytes": output_bytes,
        "output_size": len(output_bytes),
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "operation_type": operation_type,
    }
    hist = st.session_state["op_history"]
    hist.append(entry)
    if len(hist) > 10:
        st.session_state["op_history"] = hist[-10:]
    try:
        record_event(operation_type, input_filename, len(output_bytes))
    except Exception:
        pass


def _execute_pipeline(pdf_bytes: bytes, steps: list, progress_bar) -> bytes:
    current = pdf_bytes
    total = len(steps)
    for i, step in enumerate(steps):
        op = step["op"]
        cfg = step.get("config", {})
        progress_bar.progress((i) / total, text=f"Running step {i + 1}/{total}: {PIPELINE_OPS[op]['label']}...")

        if op == "optimize":
            current = compress_pdf_best_effort(current)
        elif op == "page_numbers":
            current = add_page_numbers(
                current,
                position=cfg.get("position", "bottom-center"),
                format_str=cfg.get("format_str", "Page {n} of {total}"),
                font_size=int(cfg.get("font_size", 10)),
            )
        elif op == "header_footer":
            current = add_header_footer(
                current,
                header_text=cfg.get("header_text", ""),
                footer_text=cfg.get("footer_text", ""),
                font_size=int(cfg.get("font_size", 9)),
            )
        elif op == "rotate":
            current = rotate_pages(current, int(cfg.get("rotation", 90)))
        elif op == "watermark":
            current = add_text_stamp(
                current,
                text=cfg.get("text", "WATERMARK"),
                font_size=int(cfg.get("font_size", 48)),
                opacity=float(cfg.get("opacity", 0.3)),
            )
        elif op == "resize":
            current = resize_pages(
                current,
                target_size=cfg.get("target_size", "A4"),
                mode=cfg.get("mode", "fit"),
            )
        elif op == "flatten":
            current = flatten_pdf(current)
        elif op == "reverse":
            current = reverse_pages(current)
        elif op == "ocr":
            current = ocr_to_searchable_pdf(
                current,
                lang=cfg.get("lang", "eng"),
                dpi=int(cfg.get("dpi", 300)),
            )

    progress_bar.progress(1.0, text="Pipeline complete!")
    return current


def _render_pipeline_step_config(idx: int, step: dict) -> None:
    op = step["op"]
    cfg = step.get("config", {})
    fields = PIPELINE_OPS[op]["config_fields"]

    if not fields:
        st.caption("No configuration needed.")
        return

    if op == "page_numbers":
        cfg["position"] = st.selectbox(
            "Position", ["bottom-center", "bottom-left", "bottom-right", "top-center", "top-left", "top-right"],
            index=["bottom-center", "bottom-left", "bottom-right", "top-center", "top-left", "top-right"].index(cfg.get("position", "bottom-center")),
            key=f"pipe_pn_pos_{idx}",
        )
        cfg["format_str"] = st.text_input("Format", value=cfg.get("format_str", "Page {n} of {total}"), key=f"pipe_pn_fmt_{idx}")
        cfg["font_size"] = st.number_input("Font size", min_value=6, max_value=48, value=int(cfg.get("font_size", 10)), key=f"pipe_pn_fs_{idx}")
    elif op == "header_footer":
        cfg["header_text"] = st.text_input("Header", value=cfg.get("header_text", ""), key=f"pipe_hf_h_{idx}")
        cfg["footer_text"] = st.text_input("Footer", value=cfg.get("footer_text", ""), key=f"pipe_hf_f_{idx}")
        cfg["font_size"] = st.number_input("Font size", min_value=6, max_value=48, value=int(cfg.get("font_size", 9)), key=f"pipe_hf_fs_{idx}")
    elif op == "rotate":
        cfg["rotation"] = st.selectbox("Degrees", [90, 180, 270], index=[90, 180, 270].index(int(cfg.get("rotation", 90))), key=f"pipe_rot_{idx}")
    elif op == "watermark":
        cfg["text"] = st.text_input("Text", value=cfg.get("text", "WATERMARK"), key=f"pipe_wm_t_{idx}")
        cfg["font_size"] = st.number_input("Font size", min_value=6, max_value=120, value=int(cfg.get("font_size", 48)), key=f"pipe_wm_fs_{idx}")
        cfg["opacity"] = st.slider("Opacity", 0.0, 1.0, float(cfg.get("opacity", 0.3)), key=f"pipe_wm_op_{idx}")
    elif op == "resize":
        sizes = ["A4", "Letter", "Legal", "A3", "A5"]
        cfg["target_size"] = st.selectbox("Target size", sizes, index=sizes.index(cfg.get("target_size", "A4")) if cfg.get("target_size", "A4") in sizes else 0, key=f"pipe_rs_sz_{idx}")
        modes = ["fit", "crop", "expand"]
        cfg["mode"] = st.selectbox("Mode", modes, index=modes.index(cfg.get("mode", "fit")) if cfg.get("mode", "fit") in modes else 0, key=f"pipe_rs_md_{idx}")
    elif op == "ocr":
        cfg["lang"] = st.text_input("Language(s)", value=cfg.get("lang", "eng"), key=f"pipe_ocr_l_{idx}")
        cfg["dpi"] = st.slider("DPI", 150, 400, int(cfg.get("dpi", 300)), 50, key=f"pipe_ocr_d_{idx}")

    step["config"] = cfg


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    # Branding
    st.markdown(f"""
    <div class="brand-header">
        <h1>GhostPDF <span class="ver">v{_VERSION}</span></h1>
        <div class="tagline">{_TAGLINE}</div>
    </div>
    """, unsafe_allow_html=True)

    # Home button
    active = st.session_state["active_tool"]
    home_type = "primary" if active == "home" else "secondary"
    if st.button("🏠 Home", type=home_type, key="nav_home", use_container_width=True):
        set_tool("home")
        st.rerun()

    st.markdown("---")

    # Tool group navigation
    is_authed = st.session_state.get("authenticated", False)
    for group_name, tools in TOOL_GROUPS.items():
        # auto-expand only the group that contains the active tool
        contains_active = active in tools.values()

        with st.expander(group_name, expanded=contains_active):
            for label, key in tools.items():
                display_label = label if (is_authed or key in FREE_TOOLS) else f"🔒 {label}"
                btn_type = "primary" if active == key else "secondary"
                if st.button(display_label, type=btn_type, key=f"nav_{key}", use_container_width=True):
                    set_tool(key)
                    st.rerun()

    st.markdown("---")
    from auth import render_logout_button
    if is_authed:
        render_logout_button()
    else:
        if st.button("🔑 Sign in", key="nav_signin", use_container_width=True):
            set_tool("login")
            st.rerun()

    # Admin analytics (hidden from non-admins)
    if st.session_state.get("auth_mode") == "admin":
        st.markdown("---")
        btn_type_ana = "primary" if active == "admin_analytics" else "secondary"
        if st.button("Admin Analytics", type=btn_type_ana, key="nav_admin_analytics", use_container_width=True):
            set_tool("admin_analytics")
            st.rerun()

    # Sidebar ad (free users only)
    from ads import render_sidebar_ad
    render_sidebar_ad()


# ── Main area ─────────────────────────────────────────────────────────────────
active_tool = st.session_state["active_tool"]


# ── Home view ─────────────────────────────────────────────────────────────────
def render_home() -> None:
    st.markdown(f"""
    <div class="brand-header">
        <h1>GhostPDF <span class="ver">v{_VERSION}</span></h1>
        <div class="tagline">{_TAGLINE}</div>
    </div>
    """, unsafe_allow_html=True)

    # Home page ad banner (free users only)
    from ads import render_home_banner
    render_home_banner()

    # Quick action ribbon (STICKY)
    st.markdown('<div class="ribbon-sticky"><div class="ribbon-wrap">', unsafe_allow_html=True)

    rc1, rc2, rc3, rc4 = st.columns(4)
    with rc1:
        if st.button("📎 Merge", key="ribbon_merge", use_container_width=True):
            set_tool("merge")
            st.rerun()
    with rc2:
        if st.button("✂️ Split", key="ribbon_split", use_container_width=True):
            set_tool("split")
            st.rerun()
    with rc3:
        if st.button("🔄 Convert", key="ribbon_convert", use_container_width=True):
            set_tool("convert")
            st.rerun()
    with rc4:
        if st.button("⚡ Compress", key="ribbon_compress", use_container_width=True):
            set_tool("opt")
            st.rerun()

    st.markdown('</div></div>', unsafe_allow_html=True)

    # ── URL to PDF section ────────────────────────────────────────────────
    with st.expander("🌐 Convert a webpage to PDF", expanded=False):
        url_col1, url_col2 = st.columns([3, 1])
        with url_col1:
            url_input = st.text_input(
                "Enter a URL",
                placeholder="https://example.com",
                key="home_url_input",
                label_visibility="collapsed",
            )
        with url_col2:
            url_btn = st.button("Convert to PDF", key="home_url_btn", use_container_width=True)

        if url_btn and url_input:
            url = url_input.strip()
            if not url.startswith(("http://", "https://")):
                url = "https://" + url
            try:
                with st.spinner(f"Fetching and converting {url} ..."):
                    pdf_data = url_to_pdf(url)
                # Derive a filename from the URL
                from urllib.parse import urlparse
                hostname = urlparse(url).hostname or "webpage"
                fname = hostname.replace(".", "_") + ".pdf"

                st.success(f"Converted — {len(pdf_data):,} bytes")
                dl_col, add_col = st.columns(2)
                with dl_col:
                    st.download_button(
                        "Download PDF",
                        data=pdf_data,
                        file_name=fname,
                        mime="application/pdf",
                        key="home_url_dl",
                    )
                with add_col:
                    if st.button("Add to workspace", key="home_url_add"):
                        existing = st.session_state.get("pdfs", [])
                        fid = hashlib.md5(pdf_data[:1024]).hexdigest()[:6]
                        unique_name = f"{fname} \u00b7 {fid}"
                        existing.append((unique_name, pdf_data))
                        st.session_state["pdfs"] = existing
                        st.rerun()
            except PDFOpError as e:
                st.error(str(e))
        elif url_btn and not url_input:
            st.warning("Please enter a URL first.")

    uploaded = st.file_uploader(
        "Upload PDFs, DOCX, or PPTX files",
        type=["pdf", "docx", "pptx"],
        accept_multiple_files=True,
        key="home_upload",
    )

    if not uploaded:
        st.markdown("""
        <div class="empty-state">
        <div class="empty-title">Drop files to start</div>
        <div class="empty-sub">
            Upload <b>PDF</b>, <b>DOCX</b>, or <b>PPTX</b>. Files stay in your running workspace until you download or export them.
        </div>
        <div class="empty-hint">Tip: Use the sidebar to pick a tool after upload.</div>
        </div>
        """, unsafe_allow_html=True)
        return

    # Process uploaded files — PDFs pass through, DOCX/PPTX auto-convert
    # IMPORTANT: make each upload unique even if filename repeats
    pdf_list: list[tuple[str, bytes]] = []

    # Build a map of already-stored session PDFs by their *base* filename
    existing_pdfs = st.session_state.get("pdfs", [])
    existing_map = {name.split(" · ")[0]: (name, data) for name, data in existing_pdfs}

    seen_in_this_upload: set[str] = set()
    dup_names_in_this_upload: set[str] = set()

    for f in uploaded:
        base_name = f.name

        # Detect duplicates within the *current* upload selection
        if base_name in seen_in_this_upload:
            dup_names_in_this_upload.add(base_name)
            continue
        seen_in_this_upload.add(base_name)

        # If it's already in session, just reuse it (no error banner, no hard refresh needed)
        if base_name in existing_map:
            pdf_list.append(existing_map[base_name])
            continue

        raw = f.getvalue()
        fid = _uploaded_file_id(f)  # unique per content
        ext = base_name.rsplit(".", 1)[-1].lower() if "." in base_name else ""

        if ext == "pdf":
            display_name = f"{base_name} · {fid}"
            pdf_list.append((display_name, raw))

        elif ext in ("docx", "pptx"):
            conv_key = f"converted::{fid}"
            if conv_key not in st.session_state:
                try:
                    with st.spinner(f"Converting {base_name} to PDF..."):
                        new_name, pdf_bytes = auto_convert_to_pdf(base_name, raw)

                    # If the converted output name already exists in session, reuse it
                    if new_name in existing_map:
                        st.session_state[conv_key] = existing_map[new_name]
                    else:
                        display_name = f"{new_name} · {fid}"
                        st.session_state[conv_key] = (display_name, pdf_bytes)

                    st.toast(f"Converted {base_name} → {new_name}", icon="✅")
                except Exception as e:
                    st.error(f"Failed to convert {base_name}: {e}")
                    continue

            converted = st.session_state.get(conv_key)
            if converted:
                pdf_list.append(converted)

    # Show ONE warning for duplicates within the same upload batch (optional)
    if dup_names_in_this_upload:
        st.warning(
            "Skipped duplicate file(s) in this upload: "
            + ", ".join(sorted(dup_names_in_this_upload))
        )

    # If user didn’t add anything new, but session already has files, keep using session files
    if not pdf_list and existing_pdfs:
        pdf_list = existing_pdfs

    if not pdf_list:
        st.warning("No valid files to process.")
        return

    # Store in session for tools
    st.session_state["pdfs"] = pdf_list

    # File info cards
    st.markdown("#### Uploaded files")
    card_cols = st.columns(min(len(pdf_list), 4))
    for idx, (name, raw) in enumerate(pdf_list):
        size_str = bytes_size(len(raw))
        try:
            n = page_count(raw)
            pages_str = f"{n} page{'s' if n != 1 else ''}"
        except Exception:
            pages_str = "? pages"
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
        with card_cols[idx % len(card_cols)]:
            st.markdown(f"""
            <div class="file-info-card">
                <div class="fname">{name}</div>
                <div class="fmeta">{size_str} &middot; {pages_str} &middot; {enc_badge}</div>
            </div>
            """, unsafe_allow_html=True)

    # Auto-thumbnail grid with "Load more"
    st.markdown("#### Page previews")
    _AUTO_THUMB_STEP = 20
    for name, raw in pdf_list:
        cache_key = f"auto_thumbs::{name}"
        if cache_key not in st.session_state:
            try:
                with st.spinner(f"Generating thumbnails for {name}..."):
                    thumbs = render_page_thumbnails(raw, max_dim=200, dpi=72)
                st.session_state[cache_key] = thumbs
            except Exception:
                st.session_state[cache_key] = []

        thumbs = st.session_state[cache_key]
        if not thumbs:
            continue

        show_key = f"home_thumb_page_idx::{name}"
        if show_key not in st.session_state:
            st.session_state[show_key] = _AUTO_THUMB_STEP
        show_count = st.session_state[show_key]

        show = thumbs[:show_count]
        remaining = len(thumbs) - show_count

        st.caption(f"**{name}** — {len(thumbs)} page(s)")
        selected_pages: List[int] = []
        cols = st.columns(5)
        for tidx, (pno, png) in enumerate(show):
            with cols[tidx % 5]:
                st.image(png, caption=f"Page {pno}", use_container_width=True)
                cb_key = make_key("home_sel", name, pno, extra="grid")
                if st.checkbox(f"Select {pno}", key=cb_key):
                    selected_pages.append(pno)

        # Also check pages beyond current view that were previously selected
        for pno, _png in thumbs:
            if pno not in [p for p, _ in show]:
                cb_key = make_key("home_sel", name, pno, extra="grid")
                if st.session_state.get(cb_key, False):
                    selected_pages.append(pno)

        if remaining > 0:
            if st.button(f"Load more ({remaining} remaining)", key=f"home_loadmore_{name}"):
                st.session_state[show_key] = show_count + _AUTO_THUMB_STEP
                st.rerun()

        # Quick actions bar
        if selected_pages:
            st.write(f"**Selected:** {selected_pages}")
        qa1, qa2, qa3, qa4, qa5 = st.columns(5)
        raw_for_actions = raw
        with qa1:
            if st.button("Rotate 90°", key=f"home_rot90_{name}", use_container_width=True):
                try:
                    result = rotate_pages(raw_for_actions, 90, pages_1based=selected_pages or None)
                    st.session_state.pop(f"home_qa_thumbs_{name}", None)
                    st.session_state[f"home_qa_result_{name}"] = (result, f"{name}_rotated90.pdf")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        with qa2:
            if st.button("Rotate 180°", key=f"home_rot180_{name}", use_container_width=True):
                try:
                    result = rotate_pages(raw_for_actions, 180, pages_1based=selected_pages or None)
                    st.session_state.pop(f"home_qa_thumbs_{name}", None)
                    st.session_state[f"home_qa_result_{name}"] = (result, f"{name}_rotated180.pdf")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        with qa3:
            if st.button("Delete selected", key=f"home_del_{name}", use_container_width=True, disabled=not selected_pages):
                try:
                    result = delete_pages(raw_for_actions, selected_pages)
                    st.session_state.pop(f"home_qa_thumbs_{name}", None)
                    st.session_state[f"home_qa_result_{name}"] = (result, f"{name}_deleted.pdf")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        with qa4:
            if st.button("Extract selected", key=f"home_ext_{name}", use_container_width=True, disabled=not selected_pages):
                try:
                    result = extract_pages(raw_for_actions, selected_pages)
                    st.session_state.pop(f"home_qa_thumbs_{name}", None)
                    st.session_state[f"home_qa_result_{name}"] = (result, f"{name}_extracted.pdf")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        with qa5:
            if st.button("Insert blank after", key=f"home_ins_{name}", use_container_width=True, disabled=not selected_pages):
                try:
                    last_sel = max(selected_pages)
                    result = insert_pages(raw_for_actions, insert_after=last_sel, count=1)
                    st.session_state.pop(f"home_qa_thumbs_{name}", None)
                    st.session_state[f"home_qa_result_{name}"] = (result, f"{name}_inserted.pdf")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

        # ── Drag-and-drop reorder ──────────────────────────────────
        n_pages_home = len(thumbs)
        if n_pages_home > 1:
            with st.expander("Reorder pages"):
                if _HAS_SORTABLES and n_pages_home <= 100:
                    st.write("Drag to reorder pages:")
                    page_labels = [f"Page {i}" for i in range(1, n_pages_home + 1)]
                    sorted_labels = sort_items(page_labels, key=f"home_dnd_sort_{name}")
                    new_order_dnd = [int(lbl.replace("Page ", "")) for lbl in sorted_labels]
                    if st.button("Apply reorder", key=f"home_dnd_apply_{name}"):
                        try:
                            with st.spinner("Reordering pages..."):
                                result = reorder_pages(raw_for_actions, new_order_dnd)
                            st.session_state.pop(f"home_qa_thumbs_{name}", None)
                            st.session_state[f"home_qa_result_{name}"] = (result, f"{name}_reordered.pdf")
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))
                else:
                    st.write("Enter new page order as comma-separated numbers (e.g. `3,1,2`):")
                    reorder_text = st.text_input(
                        "New order",
                        value=",".join(str(i) for i in range(1, n_pages_home + 1)),
                        key=f"home_reorder_text_{name}",
                    )
                    if st.button("Apply reorder", key=f"home_reorder_apply_{name}"):
                        try:
                            with st.spinner("Reordering pages..."):
                                order = [int(x.strip()) for x in reorder_text.split(",") if x.strip()]
                                result = reorder_pages(raw_for_actions, order)
                            st.session_state.pop(f"home_qa_thumbs_{name}", None)
                            st.session_state[f"home_qa_result_{name}"] = (result, f"{name}_reordered.pdf")
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))

        # ── Before / after preview for quick-action result ─────────
        qa_result = st.session_state.get(f"home_qa_result_{name}")
        if qa_result:
            res_data, res_fname = qa_result
            st.success(f"Result ready — {bytes_size(len(res_data))}")

            # Generate / cache result thumbnails
            thumbs_key = f"home_qa_thumbs_{name}"
            if thumbs_key not in st.session_state:
                try:
                    st.session_state[thumbs_key] = render_page_thumbnails(res_data, max_dim=200, dpi=72)
                except Exception:
                    st.session_state[thumbs_key] = []
            res_thumbs = st.session_state[thumbs_key]

            col_orig, col_result = st.columns(2)
            _PREVIEW_MAX = 12
            _PREVIEW_COLS = 4

            with col_orig:
                st.markdown("**Original**")
                orig_show = thumbs[:_PREVIEW_MAX]
                ocols = st.columns(_PREVIEW_COLS)
                for tidx, (pno, png) in enumerate(orig_show):
                    with ocols[tidx % _PREVIEW_COLS]:
                        st.image(png, caption=f"P{pno}", use_container_width=True)
                if len(thumbs) > _PREVIEW_MAX:
                    st.caption(f"… and {len(thumbs) - _PREVIEW_MAX} more page(s)")

            with col_result:
                st.markdown("**Result**")
                if res_thumbs:
                    res_show = res_thumbs[:_PREVIEW_MAX]
                    rcols = st.columns(_PREVIEW_COLS)
                    for tidx, (pno, png) in enumerate(res_show):
                        with rcols[tidx % _PREVIEW_COLS]:
                            st.image(png, caption=f"P{pno}", use_container_width=True)
                    if len(res_thumbs) > _PREVIEW_MAX:
                        st.caption(f"… and {len(res_thumbs) - _PREVIEW_MAX} more page(s)")
                else:
                    st.info("Preview not available.")

            dl_col, dismiss_col = st.columns(2)
            with dl_col:
                st.download_button(
                    "Download result",
                    data=res_data,
                    file_name=res_fname,
                    mime="application/pdf",
                    key=f"home_qa_dl_{name}",
                )
            with dismiss_col:
                if st.button("Dismiss", key=f"home_qa_dismiss_{name}"):
                    st.session_state.pop(f"home_qa_result_{name}", None)
                    st.session_state.pop(f"home_qa_thumbs_{name}", None)
                    st.rerun()


# ── Tool rendering helpers ────────────────────────────────────────────────────

def _get_pdfs() -> Tuple[Dict[str, bytes], List[str]]:
    """Return (pdf_map, pdf_names) from session state, or stop if none."""
    pdfs = st.session_state.get("pdfs", [])
    if not pdfs:
        st.warning("No PDFs uploaded. Go to **Home** to upload files first.")
        st.stop()

    pdf_map: Dict[str, bytes] = {}
    pdf_names: List[str] = []
    for name, data in pdfs:
        # names are already unique due to " · <fid>"
        pdf_map[name] = data
        pdf_names.append(name)

    return pdf_map, pdf_names


# ── Tool: Merge ───────────────────────────────────────────────────────────────
def render_merge() -> None:
    pdf_map, pdf_names = _get_pdfs()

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

    st.divider()
    st.markdown("### Interleave two PDFs")
    st.write("Interleave pages: A1, B1, A2, B2, ...")

    if len(pdf_names) < 2:
        st.info("Upload at least two PDFs to use interleave.")
    else:
        col_ia, col_ib = st.columns(2)
        with col_ia:
            interleave_a = st.selectbox("PDF A", options=pdf_names, key="interleave_a")
        with col_ib:
            interleave_b = st.selectbox("PDF B", options=[n for n in pdf_names if n != interleave_a] or pdf_names, key="interleave_b")

        col_pa, col_pb = st.columns(2)
        with col_pa:
            pw_ia = st.text_input("PDF A password", type="password", key="interleave_pw_a")
        with col_pb:
            pw_ib = st.text_input("PDF B password", type="password", key="interleave_pw_b")

        if st.button("Interleave", type="primary", key="interleave_btn"):
            try:
                with st.spinner("Interleaving PDFs..."):
                    result = interleave_pdfs(
                        pdf_map[interleave_a],
                        pdf_map[interleave_b],
                        password_a=pw_ia or None,
                        password_b=pw_ib or None,
                    )
                st.success(f"Interleaved - {bytes_size(len(result))}")
                st.download_button(
                    "Download interleaved PDF",
                    data=result,
                    file_name="interleaved.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))


# ── Tool: Split ──────────────────────────────────────────────────────────────
def render_split() -> None:
    pdf_map, pdf_names = _get_pdfs()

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


# ── Tool: Extract Pages ──────────────────────────────────────────────────────
def render_extract() -> None:
    pdf_map, pdf_names = _get_pdfs()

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


# ── Tool: Edit Pages ─────────────────────────────────────────────────────────
def render_edit() -> None:
    pdf_map, pdf_names = _get_pdfs()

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
            _record_history("Delete pages", base_name, result)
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

    # Drag-and-drop reorder (if streamlit-sortables available)
    if _HAS_SORTABLES and n_pages <= 100:
        st.write("Drag to reorder pages:")
        page_labels = [f"Page {i}" for i in range(1, n_pages + 1)]
        sorted_labels = sort_items(page_labels, key="edit_dnd_sort")
        new_order_dnd = [int(lbl.replace("Page ", "")) for lbl in sorted_labels]
        if st.button("Apply drag-and-drop order", key="edit_dnd_apply"):
            try:
                with st.spinner("Reordering pages..."):
                    result = reorder_pages(base_bytes, new_order_dnd, password=pw or None)
                st.success(f"Reordered pages - {bytes_size(len(result))}")
                _record_history("Reorder (drag-drop)", base_name, result)
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_reordered.pdf",
                    mime="application/pdf",
                    key="edit_dnd_dl",
                )
            except Exception as e:
                st.error(str(e))
        st.markdown("---")
        st.write("Or enter order manually:")

    st.write("Provide a full permutation like: `3,1,2,...` (must include every page exactly once).")
    reorder_text = st.text_input("New order", value=",".join(str(i) for i in range(1, n_pages + 1)))
    if st.button("Reorder"):
        try:
            with st.spinner("Reordering pages..."):
                order = [int(x.strip()) for x in reorder_text.split(",") if x.strip()]
                result = reorder_pages(base_bytes, order, password=pw or None)
            st.success(f"Reordered pages - {bytes_size(len(result))}")
            _record_history("Reorder", base_name, result)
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
            _record_history("Rotate", base_name, result)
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

    st.divider()
    st.markdown("### Reverse page order")
    st.write("Reverse the order of all pages in this PDF.")
    if st.button("Reverse page order", type="primary", key="edit_reverse_btn"):
        try:
            with st.spinner("Reversing page order..."):
                result = reverse_pages(base_bytes, password=pw or None)
            st.success(f"Reversed - {bytes_size(len(result))}")
            _record_history("Reverse", base_name, result)
            st.download_button(
                "Download reversed PDF",
                data=result,
                file_name=f"{base_name}_reversed.pdf",
                mime="application/pdf",
                key="edit_reverse_dl",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Crop ────────────────────────────────────────────────────────────────
def render_crop() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Crop Pages")
    st.write("Trim margins from PDF pages (values in points; 72 pt = 1 inch).")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="crop_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="crop_pw")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        crop_left = st.number_input("Left (pt)", min_value=0.0, value=0.0, step=1.0, key="crop_left")
    with col2:
        crop_top = st.number_input("Top (pt)", min_value=0.0, value=0.0, step=1.0, key="crop_top")
    with col3:
        crop_right = st.number_input("Right (pt)", min_value=0.0, value=0.0, step=1.0, key="crop_right")
    with col4:
        crop_bottom = st.number_input("Bottom (pt)", min_value=0.0, value=0.0, step=1.0, key="crop_bottom")

    crop_pages_text = st.text_input("Pages to crop (blank = all)", value="", key="crop_pages")

    if st.button("Crop pages", type="primary", key="crop_btn"):
        try:
            with st.spinner("Cropping pages..."):
                sel_pages = parse_pages_list(crop_pages_text) if crop_pages_text.strip() else None
                result = crop_pages(
                    base_bytes,
                    left=float(crop_left),
                    top=float(crop_top),
                    right=float(crop_right),
                    bottom=float(crop_bottom),
                    pages=sel_pages,
                    password=pw or None,
                )
            st.success(f"Cropped - {bytes_size(len(result))}")
            st.download_button(
                "Download cropped PDF",
                data=result,
                file_name=f"{base_name}_cropped.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Page Numbers ───────────────────────────────────────────────────────
def render_pagenum() -> None:
    pdf_map, pdf_names = _get_pdfs()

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

    pn_color_hex = st.color_picker("Number color", value="#000000", key="pagenum_color")
    pn_color = tuple(int(pn_color_hex.lstrip("#")[i:i+2], 16) / 255.0 for i in (0, 2, 4))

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
                    color=pn_color,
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


# ── Tool: Thumbnails ─────────────────────────────────────────────────────────
def render_pages() -> None:
    pdf_map, pdf_names = _get_pdfs()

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

        # Paginated thumbnail display (20 per page)
        _THUMBS_PER_PAGE = 20
        total_thumb_pages = max(1, (len(thumbs) + _THUMBS_PER_PAGE - 1) // _THUMBS_PER_PAGE)
        tp_key = f"thumb_page_idx::{base_name}"
        if tp_key not in st.session_state:
            st.session_state[tp_key] = 0
        tp_idx = st.session_state[tp_key]
        tp_idx = max(0, min(tp_idx, total_thumb_pages - 1))

        start = tp_idx * _THUMBS_PER_PAGE
        end = min(start + _THUMBS_PER_PAGE, len(thumbs))
        page_thumbs = thumbs[start:end]

        if total_thumb_pages > 1:
            pc1, pc2, pc3 = st.columns([1, 2, 1])
            with pc1:
                if st.button("← Prev", key="thumb_prev", disabled=(tp_idx == 0)):
                    st.session_state[tp_key] = tp_idx - 1
                    st.rerun()
            with pc2:
                st.caption(f"Page {tp_idx + 1} of {total_thumb_pages} ({len(thumbs)} thumbnails total)")
            with pc3:
                if st.button("Next →", key="thumb_next", disabled=(tp_idx >= total_thumb_pages - 1)):
                    st.session_state[tp_key] = tp_idx + 1
                    st.rerun()

        cols = st.columns(4)
        for idx, (pno, png) in enumerate(page_thumbs):
            with cols[idx % 4]:
                st.image(png, caption=f"Page {pno}", use_container_width=True)
                if st.checkbox(f"Select {pno}", key=f"sel_{base_name}_{pno}"):
                    selected_pages.append(pno)

        # Also check pages on other thumbnail pages that were previously selected
        for pno, _png in thumbs:
            if pno not in [p for p, _ in page_thumbs]:
                if st.session_state.get(f"sel_{base_name}_{pno}", False):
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


# ── Tool: Extract Text ───────────────────────────────────────────────────────
def render_text() -> None:
    pdf_map, pdf_names = _get_pdfs()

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


# ── Tool: OCR ────────────────────────────────────────────────────────────────
def render_ocr() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("OCR: make scanned PDFs searchable")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="ocr_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="ocr_pw")

    # ── Text layer detection ──
    if st.button("Check text layer", key="ocr_check_text"):
        try:
            with st.spinner("Checking text layer..."):
                layer_info = detect_text_layer(base_bytes, password=pw or None)
            pages_with_text = sum(1 for _, has in layer_info if has)
            total = len(layer_info)
            if pages_with_text == 0:
                st.warning("This PDF appears to have no text layer — OCR recommended.")
            elif pages_with_text == total:
                st.info(f"This PDF already has text on all {total} page(s).")
            else:
                st.info(f"Text found on {pages_with_text} of {total} page(s). Pages without text may benefit from OCR.")
            with st.expander("Per-page details"):
                for pno, has in layer_info:
                    status = "Has text" if has else "No text"
                    st.caption(f"Page {pno}: {status}")
        except Exception as e:
            st.error(str(e))

    st.divider()

    lang = st.text_input("Tesseract language(s)", value="eng", key="ocr_lang")
    dpi = st.slider("OCR DPI", 150, 400, 300, 50, key="ocr_dpi")

    # ── Output mode ──
    ocr_mode = st.selectbox(
        "Output mode",
        ["Searchable PDF", "Text only (.txt)", "HOCR (.html)"],
        key="ocr_mode",
    )

    # ── Deskew ──
    deskew = st.checkbox("Deskew before OCR (attempt to correct page rotation)", value=False, key="ocr_deskew")

    if st.button("Run OCR", type="primary", key="ocr_run_btn"):
        try:
            if ocr_mode == "Searchable PDF":
                with st.spinner("Running OCR... this may take a while for large documents."):
                    result = ocr_to_searchable_pdf(base_bytes, password=pw or None, lang=lang, dpi=int(dpi))
                st.success("OCR complete.")
                st.download_button(
                    "Download searchable PDF",
                    data=result,
                    file_name=f"{base_name}_ocr.pdf",
                    mime="application/pdf",
                )
            elif ocr_mode == "Text only (.txt)":
                with st.spinner("Running OCR (text extraction)..."):
                    text = ocr_extract_text(base_bytes, password=pw or None, lang=lang, dpi=int(dpi), deskew=deskew)
                st.success("OCR text extraction complete.")
                st.text_area("Extracted text", value=text, height=300, key="ocr_text_result")
                st.download_button(
                    "Download as .txt",
                    data=text.encode("utf-8"),
                    file_name=f"{base_name}_ocr.txt",
                    mime="text/plain",
                )
            else:  # HOCR
                with st.spinner("Running OCR (HOCR)..."):
                    hocr_bytes = ocr_to_hocr(base_bytes, password=pw or None, lang=lang, dpi=int(dpi), deskew=deskew)
                st.success("OCR HOCR extraction complete.")
                st.download_button(
                    "Download HOCR (.html)",
                    data=hocr_bytes,
                    file_name=f"{base_name}_ocr.html",
                    mime="text/html",
                )
        except Exception as e:
            st.error(str(e))
            st.info("Tip: ensure Tesseract is installed and on PATH (or configured).")


# ── Tool: Redact ─────────────────────────────────────────────────────────────
def render_redact() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Redact Text")
    st.warning("Redaction permanently removes content from the PDF. This cannot be undone.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="redact_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="redact_pw")

    redact_search = st.text_input("Text to redact", value="", key="redact_search")
    redact_pages_text = st.text_input("Pages (blank = all)", value="", key="redact_pages")

    if st.button("Apply redactions", type="primary", key="redact_btn"):
        try:
            if not redact_search.strip():
                raise PDFOpError("Enter text to redact.")
            with st.spinner("Applying redactions..."):
                sel_pages = parse_pages_list(redact_pages_text) if redact_pages_text.strip() else None
                result, count = redact_text(
                    base_bytes,
                    search_text=redact_search,
                    pages=sel_pages,
                    password=pw or None,
                )
            if count == 0:
                st.info("No occurrences found. PDF unchanged.")
            else:
                st.success(f"Redacted {count} occurrence(s).")
                st.download_button(
                    "Download redacted PDF",
                    data=result,
                    file_name=f"{base_name}_redacted.pdf",
                    mime="application/pdf",
                )
        except Exception as e:
            st.error(str(e))


# ── Tool: Forms ──────────────────────────────────────────────────────────────
def render_forms() -> None:
    import csv as _csv

    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Forms: fill + flatten")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="form_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="form_pw")

    form_fields_key = f"form_fields::{base_name}"
    if st.button("Load form fields"):
        try:
            with st.spinner("Reading form fields..."):
                fields = list_form_fields(base_bytes, password=pw or None)
            st.session_state[form_fields_key] = fields
            st.success(f"Found {len(fields)} field(s).")
        except Exception as e:
            st.error(str(e))

    fields = st.session_state.get(form_fields_key, {})
    if fields:
        # ── Field search / filter ──
        field_filter = st.text_input("Filter fields by name", value="", key="form_filter")

        st.caption("Edit values below, then Fill or Fill+Flatten.")
        edited: Dict[str, str] = {}
        for k, v in fields.items():
            if field_filter and field_filter.lower() not in k.lower():
                edited[k] = v  # keep original value for hidden fields
                continue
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

        # ── Batch fill from CSV ──
        st.divider()
        st.markdown("### Batch fill from CSV")
        st.caption("Upload a CSV where each column header matches a form field name. Each row produces one filled PDF.")

        csv_file = st.file_uploader("Upload CSV", type=["csv"], key="form_csv_upload")
        if csv_file is not None:
            try:
                csv_text = csv_file.getvalue().decode("utf-8")
                reader = _csv.DictReader(io.StringIO(csv_text))
                rows = list(reader)
                if not rows:
                    st.warning("CSV is empty.")
                else:
                    st.caption(f"Found {len(rows)} row(s). Preview (first 3):")
                    import json as _json
                    for i, row in enumerate(rows[:3]):
                        st.json(dict(row))

                    if st.button("Fill all rows", type="primary", key="form_csv_fill"):
                        results: list[tuple[str, bytes]] = []
                        progress = st.progress(0, text="Filling forms...")
                        for idx, row in enumerate(rows):
                            progress.progress(idx / len(rows), text=f"Filling row {idx + 1}/{len(rows)}...")
                            values = {k: str(v) for k, v in row.items() if k in fields}
                            filled = fill_form_fields(base_bytes, values, password=pw or None, flatten=flatten)
                            results.append((f"filled_{idx + 1:04d}.pdf", filled))
                        progress.progress(1.0, text="Done!")
                        st.success(f"Filled {len(results)} PDF(s).")
                        z = to_zip_bytes(results)
                        st.download_button(
                            "Download all as ZIP",
                            data=z,
                            file_name=f"{base_name}_batch_filled.zip",
                            mime="application/zip",
                        )
            except Exception as e:
                st.error(f"CSV error: {e}")


# ── Tool: Bookmarks ──────────────────────────────────────────────────────────
def render_bookmarks() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Bookmarks / Table of Contents")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="bm_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="bm_pw")

    bm_key = f"bookmarks::{base_name}"
    if st.button("Load bookmarks", key="bm_load_btn"):
        try:
            with st.spinner("Reading bookmarks..."):
                toc = get_bookmarks(base_bytes, password=pw or None)
            st.session_state[bm_key] = toc
            if toc:
                st.success(f"Found {len(toc)} bookmark(s).")
            else:
                st.info("No bookmarks found in this PDF.")
        except Exception as e:
            st.error(str(e))

    toc = st.session_state.get(bm_key, [])

    if toc or st.session_state.get(bm_key) is not None:
        st.markdown("#### Edit bookmarks")
        st.caption("Level 1 = top-level. Levels can only increase by 1 at a time.")

        edited_toc: list[list] = []
        for idx, entry in enumerate(toc):
            col_l, col_t, col_p, col_d = st.columns([1, 4, 1, 1])
            with col_l:
                level = st.number_input("Lvl", min_value=1, max_value=10, value=int(entry[0]), step=1, key=f"bm_lvl_{idx}")
            with col_t:
                title = st.text_input("Title", value=str(entry[1]), key=f"bm_title_{idx}")
            with col_p:
                page = st.number_input("Page", min_value=1, value=int(entry[2]), step=1, key=f"bm_page_{idx}")
            with col_d:
                delete = st.checkbox("Del", key=f"bm_del_{idx}")
            if not delete:
                edited_toc.append([level, title, page])

        st.markdown("#### Add new bookmark")
        col_nl, col_nt, col_np = st.columns([1, 4, 1])
        with col_nl:
            new_level = st.number_input("Level", min_value=1, max_value=10, value=1, step=1, key="bm_new_lvl")
        with col_nt:
            new_title = st.text_input("Title", value="", key="bm_new_title")
        with col_np:
            new_page = st.number_input("Page", min_value=1, value=1, step=1, key="bm_new_page")

        if st.button("Add entry", key="bm_add_btn"):
            if new_title.strip():
                edited_toc.append([int(new_level), new_title.strip(), int(new_page)])
                st.session_state[bm_key] = edited_toc
                st.rerun()
            else:
                st.warning("Title cannot be empty.")

        if st.button("Save bookmarks", type="primary", key="bm_save_btn"):
            try:
                with st.spinner("Saving bookmarks..."):
                    result = set_bookmarks(base_bytes, edited_toc, password=pw or None)
                st.success(f"Bookmarks saved - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_bookmarked.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))


# ── Tool: Watermark / Stamp ──────────────────────────────────────────────────
def render_watermark() -> None:
    pdf_map, pdf_names = _get_pdfs()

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
        stamp_color_hex = st.color_picker("Text color", value="#000000", key="stamp_color")
        stamp_color = tuple(int(stamp_color_hex.lstrip("#")[i:i+2], 16) / 255.0 for i in (0, 2, 4))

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
                        color=stamp_color,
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


# ── Tool: PDF to Images ──────────────────────────────────────────────────────
def render_pdf2img() -> None:
    pdf_map, pdf_names = _get_pdfs()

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


# ── Tool: Images to PDF ──────────────────────────────────────────────────────
def render_img2pdf() -> None:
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


# ── Tool: Security ───────────────────────────────────────────────────────────
def render_security() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Encrypt / Decrypt")
    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="sec_pdf")
    base_bytes = pdf_map[base_name]

    action = st.radio("Action", ["Encrypt", "Decrypt"], horizontal=True)

    if action == "Encrypt":
        existing_pw = st.text_input("Existing password (if encrypted already)", type="password", key="sec_existing_pw")
        user_pw = st.text_input("New user password", type="password", key="sec_user_pw")
        owner_pw = st.text_input("New owner password (optional)", type="password", key="sec_owner_pw")

        with st.expander("Permissions"):
            perm_print = st.checkbox("Allow printing", value=True, key="perm_print")
            perm_copy = st.checkbox("Allow copying", value=True, key="perm_copy")
            perm_modify = st.checkbox("Allow modifying", value=True, key="perm_modify")
            perm_fill = st.checkbox("Allow form fill", value=True, key="perm_fill")

        if st.button("Encrypt", type="primary"):
            try:
                with st.spinner("Encrypting PDF..."):
                    perms = {
                        "print": perm_print,
                        "copy": perm_copy,
                        "modify": perm_modify,
                        "fill_form": perm_fill,
                    }
                    result = encrypt_pdf(
                        base_bytes,
                        user_password=user_pw,
                        owner_password=owner_pw or None,
                        password=existing_pw or None,
                        permissions=perms,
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


# ── Tool: Sanitize ───────────────────────────────────────────────────────────
def render_sanitize() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Sanitize PDF")
    st.write("Remove potentially sensitive or dangerous content from a PDF.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="sanitize_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="sanitize_pw")

    san_metadata = st.checkbox("Strip metadata (title, author, dates, etc.)", value=True, key="san_meta")
    san_js = st.checkbox("Strip JavaScript and actions", value=True, key="san_js")
    san_embedded = st.checkbox("Strip embedded files and XML metadata", value=True, key="san_embedded")

    if st.button("Sanitize", type="primary", key="sanitize_btn"):
        try:
            with st.spinner("Sanitizing PDF..."):
                result = sanitize_pdf(
                    base_bytes,
                    strip_metadata=san_metadata,
                    strip_js=san_js,
                    strip_embedded=san_embedded,
                    password=pw or None,
                )
            removed = []
            if san_metadata:
                removed.append("metadata")
            if san_js:
                removed.append("JavaScript/actions")
            if san_embedded:
                removed.append("embedded files")
            summary = ", ".join(removed) if removed else "nothing"
            st.success(f"Sanitized ({summary}) - {bytes_size(len(result))}")
            st.download_button(
                "Download sanitized PDF",
                data=result,
                file_name=f"{base_name}_sanitized.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Metadata ───────────────────────────────────────────────────────────
def render_meta() -> None:
    pdf_map, pdf_names = _get_pdfs()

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


# ── Tool: Optimize ───────────────────────────────────────────────────────────
def render_opt() -> None:
    pdf_map, pdf_names = _get_pdfs()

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

            _record_history("Optimize", base_name, result)
            st.download_button(
                "Download optimized PDF",
                data=result,
                file_name=f"{base_name}_optimized.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Batch ──────────────────────────────────────────────────────────────
# ── Tool: Split by Bookmarks ──────────────────────────────────────────────────
def render_split_bookmarks() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Split by Bookmarks")
    st.write("Split a PDF into separate files at each top-level (level-1) bookmark.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="splitbm_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="splitbm_pw")

    # Show bookmark count
    try:
        bm = get_bookmarks(base_bytes, password=pw or None)
        level1_count = sum(1 for entry in bm if entry[0] == 1)
        st.caption(f"Bookmarks: {len(bm)} total, {level1_count} top-level")
    except Exception:
        st.caption("Bookmarks: unable to read")

    if st.button("Split by bookmarks", type="primary", key="splitbm_btn"):
        try:
            with st.spinner("Splitting by bookmarks..."):
                parts = split_by_bookmarks(base_bytes, password=pw or None)
                z = to_zip_bytes(parts)
            st.success(f"Created {len(parts)} part(s) - ZIP {bytes_size(len(z))}")
            for fname, _ in parts:
                st.caption(f"  - {fname}")
            st.download_button(
                "Download ZIP",
                data=z,
                file_name=f"{base_name}_split_bookmarks.zip",
                mime="application/zip",
            )
        except PDFOpError as e:
            st.error(str(e))
        except Exception as e:
            st.error(str(e))


# ── Tool: Header / Footer ────────────────────────────────────────────────────
def render_headfoot() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Header / Footer")
    st.write("Add repeating header and/or footer text to every page.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="headfoot_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="headfoot_pw")

    header_text = st.text_input("Header text (leave blank to skip)", value="", key="headfoot_header")
    footer_text = st.text_input("Footer text (leave blank to skip)", value="", key="headfoot_footer")

    st.info("Available placeholders: `{n}` (page number), `{total}` (total pages), `{date}` (current date)")

    col1, col2 = st.columns(2)
    with col1:
        hf_font_size = st.number_input("Font size", min_value=6, max_value=48, value=9, step=1, key="headfoot_fs")
    with col2:
        hf_margin = st.number_input("Margin (points)", min_value=10.0, max_value=200.0, value=36.0, step=1.0, key="headfoot_margin")

    hf_color_hex = st.color_picker("Text color", value="#000000", key="headfoot_color")
    hf_color = tuple(int(hf_color_hex.lstrip("#")[i:i+2], 16) / 255.0 for i in (0, 2, 4))

    if st.button("Apply", type="primary", key="headfoot_btn"):
        if not header_text.strip() and not footer_text.strip():
            st.error("Please enter at least a header or footer text.")
        else:
            try:
                with st.spinner("Adding header/footer..."):
                    result = add_header_footer(
                        base_bytes,
                        header_text=header_text,
                        footer_text=footer_text,
                        font_size=int(hf_font_size),
                        margin=float(hf_margin),
                        color=hf_color,
                        password=pw or None,
                    )
                st.success(f"Header/footer added - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_headfoot.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))


# ── Tool: Flatten ─────────────────────────────────────────────────────────────
def render_flatten() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Flatten PDF")
    st.write(
        "Flatten a PDF: make form fields static (non-editable) and remove all annotations. "
        "Useful for distributing final versions of filled forms."
    )

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="flatten_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="flatten_pw")

    flatten_mode = st.radio(
        "Flatten mode",
        ["Flatten all (full flatten)", "Selective (rasterize only pages with form fields/annotations)"],
        horizontal=True,
        key="flatten_mode",
    )

    if st.button("Flatten PDF", type="primary", key="flatten_btn"):
        try:
            if "Selective" in flatten_mode:
                with st.spinner("Selectively flattening PDF..."):
                    result = flatten_selective(base_bytes, password=pw or None)
            else:
                with st.spinner("Flattening PDF..."):
                    result = flatten_pdf(base_bytes, password=pw or None)
            st.success(f"Flattened - {bytes_size(len(result))}")
            st.download_button(
                "Download flattened PDF",
                data=result,
                file_name=f"{base_name}_flattened.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Reverse Pages ──────────────────────────────────────────────────────
def render_reverse() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Reverse Page Order")
    st.write("Reverse the order of all pages in a PDF.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="reverse_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="reverse_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
        st.caption(f"Pages: {n_pages}")
    except PDFOpError as e:
        st.error(str(e))
        st.stop()

    if st.button("Reverse page order", type="primary", key="reverse_btn"):
        try:
            with st.spinner("Reversing page order..."):
                result = reverse_pages(base_bytes, password=pw or None)
            st.success(f"Reversed - {bytes_size(len(result))}")
            st.download_button(
                "Download reversed PDF",
                data=result,
                file_name=f"{base_name}_reversed.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))


def render_batch() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Batch Operations")
    st.write("Apply an operation to all uploaded PDFs at once.")

    batch_op = st.selectbox(
        "Operation",
        ["Optimize all", "Add page numbers to all", "Add header/footer to all", "OCR all", "Rotate all", "Watermark all (text stamp)", "Reverse all", "Flatten all"],
        key="batch_op",
    )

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
    elif batch_op == "Add header/footer to all":
        batch_opts["header_text"] = st.text_input("Header text", value="", key="batch_hf_header")
        batch_opts["footer_text"] = st.text_input("Footer text", value="Page {n} of {total}", key="batch_hf_footer")
        batch_opts["font_size"] = st.number_input("Font size", min_value=6, max_value=48, value=9, step=1, key="batch_hf_fs")

    if st.button("Run batch operation", type="primary", key="batch_btn"):
        pdfs = st.session_state.get("pdfs", [])
        results: list[tuple[str, bytes]] = []
        errors: list[str] = []
        progress = st.progress(0, text="Processing...")

        for idx, (name, data) in enumerate(pdfs):
            progress.progress((idx) / len(pdfs), text=f"Processing {name}...")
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
                elif batch_op == "Add header/footer to all":
                    out = add_header_footer(
                        data,
                        header_text=batch_opts["header_text"],
                        footer_text=batch_opts["footer_text"],
                        font_size=int(batch_opts["font_size"]),
                    )
                    results.append((f"{name}_headfoot.pdf", out))
                elif batch_op == "Reverse all":
                    out = reverse_pages(data)
                    results.append((f"{name}_reversed.pdf", out))
                elif batch_op == "Flatten all":
                    out = flatten_pdf(data)
                    results.append((f"{name}_flattened.pdf", out))
            except Exception as e:
                errors.append(f"{name}: {e}")

        progress.progress(1.0, text="Done!")

        if errors:
            st.warning(f"{len(errors)} file(s) had errors:")
            for err in errors:
                st.caption(f"- {err}")

        if results:
            st.success(f"Processed {len(results)} file(s) successfully.")
            for rname, rdata in results:
                _record_history(f"Batch ({batch_op})", rname, rdata)
            z = to_zip_bytes(results)
            st.download_button(
                "Download results as ZIP",
                data=z,
                file_name="batch_results.zip",
                mime="application/zip",
            )
        elif not errors:
            st.info("No files to process.")


# ── Tool: Extract Embedded Images ─────────────────────────────────────────────
def render_extractimg() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Extract Embedded Images")
    st.write("Extract all images embedded in a PDF at their original resolution.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="extractimg_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="extractimg_pw")

    if st.button("Extract images", type="primary", key="extractimg_btn"):
        try:
            with st.spinner("Extracting embedded images..."):
                images = extract_embedded_images(base_bytes, password=pw or None)
            if not images:
                st.info("No embedded images found in this PDF.")
            else:
                st.success(f"Found {len(images)} image(s).")
                # Show preview of first few
                preview_count = min(len(images), 12)
                cols = st.columns(4)
                for idx in range(preview_count):
                    fname, img_data = images[idx]
                    with cols[idx % 4]:
                        st.image(img_data, caption=fname, use_container_width=True)

                if len(images) > preview_count:
                    st.caption(f"+{len(images) - preview_count} more image(s) in ZIP")

                z = to_zip_bytes(images)
                st.download_button(
                    "Download all images as ZIP",
                    data=z,
                    file_name=f"{base_name}_images.zip",
                    mime="application/zip",
                )
        except Exception as e:
            st.error(str(e))


# ── Tool: Resize ─────────────────────────────────────────────────────────────
def render_resize() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Resize Pages")
    st.write("Resize PDF pages to a standard paper size.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="resize_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="resize_pw")

    col1, col2 = st.columns(2)
    with col1:
        target_size = st.selectbox(
            "Target size",
            ["A4", "Letter", "Legal", "A3", "A5"],
            key="resize_target",
        )
    with col2:
        resize_mode = st.selectbox(
            "Mode",
            ["fit", "crop", "expand"],
            format_func=lambda x: {
                "fit": "Fit (scale to fit, preserve aspect ratio)",
                "crop": "Crop (fill target, may clip edges)",
                "expand": "Expand (add whitespace, no upscale)",
            }[x],
            key="resize_mode",
        )

    resize_pages_text = st.text_input("Pages (blank = all)", value="", key="resize_pages")

    if st.button("Resize", type="primary", key="resize_btn"):
        try:
            with st.spinner("Resizing pages..."):
                sel_pages = parse_pages_list(resize_pages_text) if resize_pages_text.strip() else None
                result = resize_pages(
                    base_bytes,
                    target_size=target_size.lower(),
                    mode=resize_mode,
                    pages=sel_pages,
                    password=pw or None,
                )
            st.success(f"Resized to {target_size} - {bytes_size(len(result))}")
            st.download_button(
                "Download resized PDF",
                data=result,
                file_name=f"{base_name}_resized.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: N-up ───────────────────────────────────────────────────────────────
def render_nup() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("N-up (Multiple Pages Per Sheet)")
    st.write("Arrange multiple PDF pages onto a single sheet.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="nup_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="nup_pw")

    n_up = st.selectbox(
        "Pages per sheet",
        [2, 4, 6, 9],
        format_func=lambda x: {
            2: "2-up (1x2, landscape)",
            4: "4-up (2x2)",
            6: "6-up (2x3)",
            9: "9-up (3x3)",
        }[x],
        key="nup_count",
    )

    if st.button("Create N-up PDF", type="primary", key="nup_btn"):
        try:
            with st.spinner("Creating N-up layout..."):
                result = nup_pages(base_bytes, n_up=n_up, password=pw or None)
            st.success(f"N-up layout created - {bytes_size(len(result))}")
            st.download_button(
                "Download N-up PDF",
                data=result,
                file_name=f"{base_name}_{n_up}up.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Booklet ────────────────────────────────────────────────────────────
def render_booklet() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Booklet Imposition")
    st.write("Reorder pages for saddle-stitch booklet printing. Print double-sided, fold in half, and staple.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="booklet_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="booklet_pw")

    try:
        n = page_count(base_bytes, password=pw or None)
        st.caption(f"Pages: {n} (will be padded to {n + (4 - n % 4) % 4} for booklet)")
    except Exception:
        pass

    if st.button("Create booklet", type="primary", key="booklet_btn"):
        try:
            with st.spinner("Creating booklet layout..."):
                result = booklet_impose(base_bytes, password=pw or None)
            st.success(f"Booklet created - {bytes_size(len(result))}")
            st.download_button(
                "Download booklet PDF",
                data=result,
                file_name=f"{base_name}_booklet.pdf",
                mime="application/pdf",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Search ─────────────────────────────────────────────────────────────
def render_search() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Full-text Search")
    st.write("Search for text across all uploaded PDFs.")

    search_query = st.text_input("Search text", value="", key="search_query")

    if st.button("Search", type="primary", key="search_btn"):
        if not search_query.strip():
            st.warning("Enter text to search for.")
            return

        total_matches = 0
        with st.spinner("Searching..."):
            for name in pdf_names:
                try:
                    results = search_text_in_pdf(
                        pdf_map[name],
                        search_text=search_query,
                    )
                    if results:
                        file_matches = sum(r["matches"] for r in results)
                        total_matches += file_matches
                        with st.expander(f"**{name}** — {file_matches} match(es) on {len(results)} page(s)", expanded=True):
                            for r in results:
                                st.markdown(f"**Page {r['page']}** — {r['matches']} match(es)")
                                for snippet in r["snippets"]:
                                    highlighted = snippet.replace(
                                        search_query,
                                        f"**{search_query}**",
                                    )
                                    st.markdown(f"  > {highlighted}")
                except Exception as e:
                    st.error(f"{name}: {e}")

        if total_matches == 0:
            st.info("No matches found.")
        else:
            st.success(f"Found {total_matches} total match(es) across all files.")


# ── Tool: Diff / Compare ─────────────────────────────────────────────────────
def render_diff() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Diff / Compare PDFs")
    st.write("Compare two PDFs and see text differences per page.")

    if len(pdf_names) < 2:
        st.info("Upload at least two PDFs to compare.")
        return

    col1, col2 = st.columns(2)
    with col1:
        pdf_a = st.selectbox("PDF A", options=pdf_names, key="diff_a")
    with col2:
        pdf_b = st.selectbox("PDF B", options=[n for n in pdf_names if n != pdf_a] or pdf_names, key="diff_b")

    col_pa, col_pb = st.columns(2)
    with col_pa:
        pw_a = st.text_input("PDF A password", type="password", key="diff_pw_a")
    with col_pb:
        pw_b = st.text_input("PDF B password", type="password", key="diff_pw_b")

    if st.button("Compare", type="primary", key="diff_btn"):
        try:
            with st.spinner("Comparing PDFs..."):
                result = diff_pdfs(
                    pdf_map[pdf_a],
                    pdf_map[pdf_b],
                    password_a=pw_a or None,
                    password_b=pw_b or None,
                )

            st.markdown(f"**PDF A:** {pdf_a} ({result['pages_a']} pages) | **PDF B:** {pdf_b} ({result['pages_b']} pages)")

            identical = sum(1 for d in result["page_diffs"] if d["status"] == "identical")
            changed = sum(1 for d in result["page_diffs"] if d["status"] == "changed")
            added = sum(1 for d in result["page_diffs"] if d["status"] == "added_in_b")
            removed = sum(1 for d in result["page_diffs"] if d["status"] == "removed_in_b")

            st.markdown(
                f"Identical: **{identical}** | Changed: **{changed}** | "
                f"Only in A: **{removed}** | Only in B: **{added}**"
            )

            for d in result["page_diffs"]:
                if d["status"] == "identical":
                    continue
                icon = {"changed": "🔄", "added_in_b": "➕", "removed_in_b": "➖"}.get(d["status"], "❓")
                with st.expander(f"{icon} Page {d['page']} — {d['changes']}"):
                    if d["status"] == "changed":
                        col_a, col_b = st.columns(2)
                        with col_a:
                            st.markdown("**PDF A text:**")
                            st.text_area("A", value=d["text_a"], height=200, key=f"diff_a_{d['page']}", disabled=True)
                        with col_b:
                            st.markdown("**PDF B text:**")
                            st.text_area("B", value=d["text_b"], height=200, key=f"diff_b_{d['page']}", disabled=True)
                    elif d["status"] == "added_in_b":
                        st.text_area("PDF B text", value=d["text_b"], height=200, key=f"diff_added_{d['page']}", disabled=True)
                    elif d["status"] == "removed_in_b":
                        st.text_area("PDF A text", value=d["text_a"], height=200, key=f"diff_removed_{d['page']}", disabled=True)

        except Exception as e:
            st.error(str(e))


# ── Tool: Audit Report ───────────────────────────────────────────────────────
def render_audit() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Audit Report")
    st.write("Generate a detailed report about a PDF's properties.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="audit_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="audit_pw")

    if st.button("Generate report", type="primary", key="audit_btn"):
        try:
            with st.spinner("Analyzing PDF..."):
                report = audit_pdf(base_bytes, password=pw or None)

            st.markdown(f"### Report for **{base_name}**")

            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Pages", report.get("page_count", "?"))
            with col2:
                file_size = report.get("file_size")
                st.metric("File Size", bytes_size(file_size) if file_size else "?")
            with col3:
                st.metric("Images", report.get("embedded_images", "?"))
            with col4:
                st.metric("Bookmarks", report.get("bookmarks", "?"))

            # Encryption
            enc_status = "Encrypted" if report.get("encrypted") else "Not encrypted"
            st.markdown(f"**Encryption:** {enc_status}")

            # Forms
            if "has_forms" in report:
                if report["has_forms"]:
                    st.markdown(f"**Forms:** Yes ({report.get('form_field_count', '?')} fields)")
                else:
                    st.markdown("**Forms:** No")

            # Page sizes
            page_sizes = report.get("page_sizes_sample", [])
            if page_sizes:
                with st.expander("Page sizes (first 10)", expanded=False):
                    for idx, size in enumerate(page_sizes):
                        st.caption(f"Page {idx + 1}: {size}")

            # Metadata
            meta = report.get("metadata", {})
            if meta:
                with st.expander("Metadata", expanded=True):
                    st.json(meta)
            else:
                st.caption("No metadata found.")

            # Fonts
            fonts = report.get("fonts", [])
            if fonts:
                with st.expander(f"Fonts ({len(fonts)})", expanded=False):
                    for f in fonts:
                        st.caption(f)

            # Note
            note = report.get("note")
            if note:
                st.info(note)

        except Exception as e:
            st.error(str(e))


# ── Tool: Convert Hub ─────────────────────────────────────────────────────────
def render_convert_hub() -> None:
    st.subheader("Convert Hub")
    st.write("Convert between PDF and other formats.")

    direction = st.radio(
        "Conversion direction",
        ["DOCX → PDF", "PPTX → PDF", "PDF → DOCX", "PDF → PPTX",
         "PDF → Images", "Images → PDF", "URL → PDF"],
        horizontal=True,
        key="convert_hub_dir",
    )

    if direction == "DOCX → PDF":
        render_docx2pdf()
    elif direction == "PPTX → PDF":
        render_pptx2pdf()
    elif direction == "PDF → DOCX":
        render_pdf2docx()
    elif direction == "PDF → PPTX":
        render_pdf2pptx()
    elif direction == "PDF → Images":
        render_pdf2img()
    elif direction == "Images → PDF":
        render_img2pdf()
    elif direction == "URL → PDF":
        render_url2pdf()


# ── Tool: DOCX to PDF ────────────────────────────────────────────────────────
def render_docx2pdf() -> None:
    st.subheader("DOCX → PDF")
    st.write("Convert a Word document (.docx) to PDF.")

    docx_file = st.file_uploader(
        "Upload a .docx file",
        type=["docx"],
        key="docx2pdf_upload",
    )

    if docx_file:
        st.caption(f"File: **{docx_file.name}** ({bytes_size(len(docx_file.getvalue()))})")

        if st.button("Convert to PDF", type="primary", key="docx2pdf_btn"):
            try:
                with st.spinner("Converting DOCX to PDF..."):
                    result = docx_to_pdf(docx_file.getvalue())
                base = docx_file.name.rsplit(".", 1)[0]
                st.success(f"Converted - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base}.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))
    else:
        st.info("Upload a .docx file to convert.")


# ── Tool: PPTX to PDF ────────────────────────────────────────────────────────
def render_pptx2pdf() -> None:
    st.subheader("PPTX → PDF")
    st.write("Convert a PowerPoint presentation (.pptx) to PDF.")

    pptx_file = st.file_uploader(
        "Upload a .pptx file",
        type=["pptx"],
        key="pptx2pdf_upload",
    )

    if pptx_file:
        st.caption(f"File: **{pptx_file.name}** ({bytes_size(len(pptx_file.getvalue()))})")
        dpi = st.slider("Render DPI (for images)", 72, 300, 150, 10, key="pptx2pdf_dpi")

        if st.button("Convert to PDF", type="primary", key="pptx2pdf_btn"):
            try:
                with st.spinner("Converting PPTX to PDF..."):
                    result = pptx_to_pdf(pptx_file.getvalue(), dpi=dpi)
                base = pptx_file.name.rsplit(".", 1)[0]
                st.success(f"Converted - {bytes_size(len(result))}")
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base}.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))
    else:
        st.info("Upload a .pptx file to convert.")


# ── Tool: PDF to DOCX ────────────────────────────────────────────────────────
def render_pdf2docx() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("PDF → DOCX")
    st.write("Convert a PDF to a Word document (.docx).")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="pdf2docx_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="pdf2docx_pw")
    extract_imgs = st.checkbox("Include page images in DOCX", value=False, key="pdf2docx_imgs")

    if st.button("Convert to DOCX", type="primary", key="pdf2docx_btn"):
        try:
            with st.spinner("Converting PDF to DOCX..."):
                result = pdf_to_docx(base_bytes, password=pw or None, extract_images=extract_imgs)
            base = base_name.rsplit(".", 1)[0]
            st.success(f"Converted - {bytes_size(len(result))}")
            st.download_button(
                "Download DOCX",
                data=result,
                file_name=f"{base}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: PDF to PPTX ────────────────────────────────────────────────────────
def render_pdf2pptx() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("PDF → PPTX")
    st.write("Convert a PDF to a PowerPoint presentation (.pptx). Each page becomes a slide image.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="pdf2pptx_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="pdf2pptx_pw")
    dpi = st.slider("Render DPI", 72, 300, 150, 10, key="pdf2pptx_dpi")

    if st.button("Convert to PPTX", type="primary", key="pdf2pptx_btn"):
        try:
            with st.spinner("Converting PDF to PPTX..."):
                result = pdf_to_pptx(base_bytes, password=pw or None, dpi=dpi)
            base = base_name.rsplit(".", 1)[0]
            st.success(f"Converted - {bytes_size(len(result))}")
            st.download_button(
                "Download PPTX",
                data=result,
                file_name=f"{base}.pptx",
                mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Pipeline Builder ────────────────────────────────────────────────────
def render_pipeline() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Pipeline Builder")
    st.write("Chain multiple operations and run them sequentially on a PDF.")

    # ── Template management ──
    st.markdown("#### Templates")
    templates = st.session_state["pipeline_templates"]
    template_names = list(templates.keys())

    tc1, tc2, tc3 = st.columns(3)
    with tc1:
        chosen_tpl = st.selectbox("Saved templates", ["(none)"] + template_names, key="pipe_tpl_sel")
    with tc2:
        if st.button("Load template", key="pipe_tpl_load") and chosen_tpl != "(none)":
            import copy
            st.session_state["pipeline_steps"] = copy.deepcopy(templates[chosen_tpl])
            st.rerun()
    with tc3:
        tpl_save_name = st.text_input("Save current as", key="pipe_tpl_save_name")
        if st.button("Save template", key="pipe_tpl_save") and tpl_save_name.strip():
            import copy
            templates[tpl_save_name.strip()] = copy.deepcopy(st.session_state["pipeline_steps"])
            _save_templates_to_disk()
            st.success(f"Saved template '{tpl_save_name.strip()}'")
            st.rerun()

    st.divider()

    # ── Step editor ──
    st.markdown("#### Pipeline Steps")
    steps = st.session_state["pipeline_steps"]
    op_keys = list(PIPELINE_OPS.keys())
    op_labels = [PIPELINE_OPS[k]["label"] for k in op_keys]

    to_delete = None
    swap_pair = None

    for i, step in enumerate(steps):
        with st.expander(f"Step {i + 1}: {PIPELINE_OPS[step['op']]['label']}", expanded=True):
            c1, c2, c3 = st.columns([3, 1, 1])
            with c1:
                cur_idx = op_keys.index(step["op"]) if step["op"] in op_keys else 0
                new_op = st.selectbox("Operation", op_labels, index=cur_idx, key=f"pipe_op_{i}")
                new_key = op_keys[op_labels.index(new_op)]
                if new_key != step["op"]:
                    step["op"] = new_key
                    step["config"] = {}
                _render_pipeline_step_config(i, step)
            with c2:
                if i > 0 and st.button("↑", key=f"pipe_up_{i}"):
                    swap_pair = (i, i - 1)
                if i < len(steps) - 1 and st.button("↓", key=f"pipe_down_{i}"):
                    swap_pair = (i, i + 1)
            with c3:
                if st.button("🗑️ Delete", key=f"pipe_del_{i}"):
                    to_delete = i

    if to_delete is not None:
        steps.pop(to_delete)
        st.rerun()
    if swap_pair is not None:
        a, b = swap_pair
        steps[a], steps[b] = steps[b], steps[a]
        st.rerun()

    if st.button("➕ Add step", key="pipe_add"):
        steps.append({"op": "optimize", "config": {}})
        st.rerun()

    st.divider()

    # ── Execute ──
    st.markdown("#### Execute Pipeline")
    if not steps:
        st.info("Add at least one step to the pipeline.")
        return

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="pipe_pdf")
    base_bytes = pdf_map[base_name]

    if st.button("Run pipeline", type="primary", key="pipe_run"):
        try:
            progress = st.progress(0, text="Starting pipeline...")
            result = _execute_pipeline(base_bytes, steps, progress)
            st.session_state["pipeline_result"] = result
            st.success(f"Pipeline complete! Output: {bytes_size(len(result))}")
            _record_history("Pipeline", base_name, result)
            st.download_button(
                "Download result",
                data=result,
                file_name=f"{base_name}_pipeline.pdf",
                mime="application/pdf",
                key="pipe_dl",
            )
        except Exception as e:
            st.error(f"Pipeline failed: {e}")


# ── Tool: Operation History ──────────────────────────────────────────────────
def render_history() -> None:
    st.subheader("Operation History")
    st.write("View recent operations and re-download results.")

    hist = st.session_state["op_history"]

    if st.button("Clear history", key="hist_clear"):
        st.session_state["op_history"] = []
        st.rerun()

    if not hist:
        st.info("No operations recorded yet. Use tools like Optimize, Pipeline, Batch, or Edit Pages to build history.")
        return

    for i, entry in enumerate(reversed(hist)):
        real_idx = len(hist) - 1 - i
        with st.expander(f"{entry['name']} — {entry['timestamp']}", expanded=(i == 0)):
            st.caption(f"**Type:** {entry['operation_type']}  |  **Input:** {entry['input_filename']}  |  **Size:** {bytes_size(entry['output_size'])}")
            hc1, hc2 = st.columns(2)
            with hc1:
                st.download_button(
                    "Download result",
                    data=entry["output_bytes"],
                    file_name=f"history_{real_idx}_{entry['operation_type']}.pdf",
                    mime="application/pdf",
                    key=f"hist_dl_{real_idx}",
                )
            with hc2:
                if st.button("Use as input", key=f"hist_use_{real_idx}"):
                    fname = f"history_{entry['operation_type']}.pdf"
                    pdfs = st.session_state.get("pdfs", [])
                    pdfs.append((fname, entry["output_bytes"]))
                    st.session_state["pdfs"] = pdfs
                    st.success(f"Added '{fname}' to uploaded files.")
                    st.rerun()


# ── Tool: Folder Import ─────────────────────────────────────────────────────
def render_folder() -> None:
    st.subheader("Local Folder Import")
    st.write("Scan a local folder and import PDF files into the session.")

    folder_path = st.text_input("Folder path", value="", key="folder_path", placeholder="e.g. C:/Users/Documents/PDFs")

    if st.button("Scan folder", key="folder_scan"):
        if not folder_path.strip():
            st.error("Please enter a folder path.")
        elif not os.path.isdir(folder_path.strip()):
            st.error(f"'{folder_path.strip()}' is not a valid directory or cannot be accessed.")
        else:
            try:
                all_files = os.listdir(folder_path.strip())
                pdf_files = sorted([f for f in all_files if f.lower().endswith(".pdf")])
                st.session_state["folder_scan_results"] = pdf_files
                st.session_state["folder_scan_path"] = folder_path.strip()
                if not pdf_files:
                    st.warning("No PDF files found in this folder.")
                else:
                    st.success(f"Found {len(pdf_files)} PDF file(s).")
            except PermissionError:
                st.error("Permission denied. Cannot read this folder.")
            except Exception as e:
                st.error(f"Error scanning folder: {e}")

    scan_results = st.session_state.get("folder_scan_results", [])
    scan_path = st.session_state.get("folder_scan_path", "")

    if scan_results:
        st.markdown(f"**Found in:** `{scan_path}`")
        selected = []
        for f in scan_results:
            if st.checkbox(f, value=True, key=f"folder_sel_{f}"):
                selected.append(f)

        st.caption(f"{len(selected)} of {len(scan_results)} selected")

        if st.button("Import selected", type="primary", key="folder_import") and selected:
            pdfs = st.session_state.get("pdfs", [])
            imported = 0
            for fname in selected:
                fpath = os.path.join(scan_path, fname)
                try:
                    with open(fpath, "rb") as fh:
                        data = fh.read()
                    pdfs.append((fname, data))
                    imported += 1
                except Exception as e:
                    st.error(f"Failed to read {fname}: {e}")
            st.session_state["pdfs"] = pdfs
            st.success(f"Imported {imported} file(s).")
            st.session_state["folder_scan_results"] = []
            st.rerun()


# ── Tool: Download Bundle ────────────────────────────────────────────────────
def render_bundle() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Download Bundle")
    st.write("Package all uploaded PDFs into a single ZIP with a manifest.")

    st.markdown("#### Files in session")
    manifest_files = []
    for name in pdf_names:
        data = pdf_map[name]
        size = len(data)
        try:
            n = page_count(data)
        except Exception:
            n = 0
        st.caption(f"- **{name}** — {bytes_size(size)}, {n} page(s)")
        manifest_files.append({
            "filename": name,
            "size_bytes": size,
            "size_display": bytes_size(size),
            "page_count": n,
            "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        })

    if st.button("Create bundle ZIP", type="primary", key="bundle_create"):
        manifest = {
            "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "file_count": len(pdf_names),
            "files": manifest_files,
        }
        files_for_zip: List[Tuple[str, bytes]] = []
        for name in pdf_names:
            files_for_zip.append((name, pdf_map[name]))
        files_for_zip.append(("manifest.json", json.dumps(manifest, indent=2).encode("utf-8")))
        z = to_zip_bytes(files_for_zip)
        st.success(f"Bundle created: {bytes_size(len(z))} ({len(pdf_names)} file(s))")
        st.download_button(
            "Download bundle ZIP",
            data=z,
            file_name="pdf_bundle.zip",
            mime="application/zip",
            key="bundle_dl",
        )


# ── Tool: URL to PDF ──────────────────────────────────────────────────────────
def render_url2pdf() -> None:
    st.subheader("URL to PDF")
    st.write("Fetch a webpage and convert it to PDF.")

    url = st.text_input("Enter URL", value="", placeholder="https://example.com", key="url2pdf_url")

    if st.button("Convert to PDF", type="primary", key="url2pdf_btn"):
        if not url.strip():
            st.warning("Please enter a URL.")
        else:
            try:
                with st.spinner("Fetching URL and converting to PDF..."):
                    result = url_to_pdf(url.strip())
                st.success(f"Converted - {bytes_size(len(result))}")
                # Derive filename from URL
                from urllib.parse import urlparse
                parsed = urlparse(url.strip())
                safe_name = parsed.netloc.replace(".", "_") or "webpage"
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{safe_name}.pdf",
                    mime="application/pdf",
                )
            except Exception as e:
                st.error(str(e))


# ── Hub render functions (consolidate sidebar) ────────────────────────────────

def render_pagefmt() -> None:
    st.subheader("Page Format")
    mode = st.radio(
        "Choose a page format tool",
        ["Crop", "Resize", "Page Numbers", "Header / Footer"],
        horizontal=True,
        key="pagefmt_mode",
    )
    if mode == "Crop":
        render_crop()
    elif mode == "Resize":
        render_resize()
    elif mode == "Page Numbers":
        render_pagenum()
    elif mode == "Header / Footer":
        render_headfoot()


def render_layout_hub() -> None:
    st.subheader("Layout")
    mode = st.radio(
        "Choose a layout tool",
        ["N-up (Multi-page)", "Booklet"],
        horizontal=True,
        key="layout_hub_mode",
    )
    if mode == "N-up (Multi-page)":
        render_nup()
    elif mode == "Booklet":
        render_booklet()


def render_textocr() -> None:
    st.subheader("Text & OCR")
    mode = st.radio(
        "Choose a text tool",
        ["Extract Text", "OCR"],
        horizontal=True,
        key="textocr_mode",
    )
    if mode == "Extract Text":
        render_text()
    elif mode == "OCR":
        render_ocr()


def render_securityhub() -> None:
    st.subheader("Security Hub")
    mode = st.radio(
        "Choose a security tool",
        ["Encrypt / Decrypt", "Sanitize", "Flatten", "Metadata", "Optimize"],
        horizontal=True,
        key="securityhub_mode",
    )
    if mode == "Encrypt / Decrypt":
        render_security()
    elif mode == "Sanitize":
        render_sanitize()
    elif mode == "Flatten":
        render_flatten()
    elif mode == "Metadata":
        render_meta()
    elif mode == "Optimize":
        render_opt()


def render_fileshub() -> None:
    st.subheader("Files & History")
    mode = st.radio(
        "Choose a tool",
        ["Folder Import", "Download Bundle", "History"],
        horizontal=True,
        key="fileshub_mode",
    )
    if mode == "Folder Import":
        render_folder()
    elif mode == "Download Bundle":
        render_bundle()
    elif mode == "History":
        render_history()


# ── Tool: Link Extractor ──────────────────────────────────────────────────────
def render_link_extractor() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Link Extractor")
    st.write("Extract all hyperlinks from a PDF with page numbers.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="links_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="links_pw")

    if st.button("Extract Links", type="primary", key="links_btn"):
        try:
            with st.spinner("Extracting links..."):
                links = extract_links(base_bytes, password=pw or None)
        except PDFOpError as e:
            st.error(str(e))
            return

        if not links:
            st.info("No links found in this PDF.")
            return

        ext_count = sum(1 for l in links if l["type"] == "external")
        int_count = sum(1 for l in links if l["type"] == "internal")
        st.success(f"Found **{len(links)}** link(s): {ext_count} external, {int_count} internal.")

        import pandas as pd
        df = pd.DataFrame(links)
        df.columns = ["Page", "Bbox", "Type", "URL", "Target Page"]
        display_df = df[["Page", "Type", "URL", "Target Page"]]
        st.dataframe(display_df, use_container_width=True)

        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download as CSV",
            data=csv,
            file_name=f"{base_name}_links.csv",
            mime="text/csv",
            key="links_csv_download",
        )


# ── Tool: Table Extraction ────────────────────────────────────────────────────
def render_tables() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Table Extraction")
    st.write("Extract tables from PDF pages and download as CSV or Excel.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="tables_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="tables_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
    except PDFOpError as e:
        st.error(str(e))
        return

    pages_text = st.text_input(
        f"Pages to scan (blank = all {n_pages} pages, e.g. 1,3-5)",
        value="", key="tables_pages",
    )

    if st.button("Extract Tables", type="primary", key="tables_btn"):
        try:
            sel_pages = parse_pages_list(pages_text) if pages_text.strip() else None
            with st.spinner("Scanning pages for tables..."):
                tables = extract_tables(base_bytes, pages=sel_pages, password=pw or None)
        except PDFOpError as e:
            st.error(str(e))
            return

        if not tables:
            st.info("No tables found on the selected pages.")
            return

        st.success(f"Found **{len(tables)}** table(s).")
        st.session_state["_tables_result"] = tables
        st.session_state["_tables_src_name"] = base_name

    # Display cached results
    tables = st.session_state.get("_tables_result")
    src_name = st.session_state.get("_tables_src_name", "pdf")
    if not tables:
        return

    import pandas as pd

    for i, tbl in enumerate(tables):
        rows = tbl["rows"]
        pg = tbl["page"]
        if not rows:
            continue

        with st.expander(f"Table {i + 1} — Page {pg} ({len(rows)} rows)", expanded=(i == 0)):
            # Use first row as header if it looks like one
            if len(rows) > 1:
                df = pd.DataFrame(rows[1:], columns=rows[0])
            else:
                df = pd.DataFrame(rows)

            st.dataframe(df, use_container_width=True)

            # CSV download
            csv_data = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "Download CSV",
                data=csv_data,
                file_name=f"{src_name}_table{i + 1}_p{pg}.csv",
                mime="text/csv",
                key=f"tables_csv_{i}",
            )

            # Excel download
            try:
                excel_buf = io.BytesIO()
                df.to_excel(excel_buf, index=False, engine="openpyxl")
                excel_buf.seek(0)
                st.download_button(
                    "Download Excel",
                    data=excel_buf.getvalue(),
                    file_name=f"{src_name}_table{i + 1}_p{pg}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"tables_xlsx_{i}",
                )
            except Exception:
                pass  # openpyxl not installed — CSV is always available


# ── Tool: PDF to Markdown ────────────────────────────────────────────────────
def render_pdf2md() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("PDF to Markdown")
    st.write("Convert PDF content to structured Markdown with headings, lists, and paragraphs.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="pdf2md_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="pdf2md_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
    except PDFOpError as e:
        st.error(str(e))
        return

    pages_text = st.text_input(
        f"Pages to convert (blank = all {n_pages} pages)",
        value="", key="pdf2md_pages",
    )

    if st.button("Convert to Markdown", type="primary", key="pdf2md_btn"):
        try:
            sel_pages = parse_pages_list(pages_text) if pages_text.strip() else None
            with st.spinner("Converting to Markdown..."):
                md_text = pdf_to_markdown(base_bytes, pages=sel_pages, password=pw or None)
        except PDFOpError as e:
            st.error(str(e))
            return

        if not md_text.strip():
            st.info("No text content found in the selected pages.")
            return

        st.session_state["_pdf2md_result"] = md_text
        st.session_state["_pdf2md_src_name"] = base_name

    md_text = st.session_state.get("_pdf2md_result")
    src_name = st.session_state.get("_pdf2md_src_name", "pdf")
    if not md_text:
        return

    st.success(f"Converted — {len(md_text):,} characters")

    view_mode = st.radio("View", ["Rendered", "Raw Markdown"], horizontal=True, key="pdf2md_view")
    if view_mode == "Rendered":
        st.markdown(md_text)
    else:
        st.code(md_text, language="markdown")

    st.download_button(
        "Download .md file",
        data=md_text.encode("utf-8"),
        file_name=f"{src_name}.md",
        mime="text/markdown",
        key="pdf2md_dl",
    )


# ── Tool: Barcode / QR Detection ─────────────────────────────────────────────
def render_barcode() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Barcode & QR Code Detection")
    st.write("Scan PDF pages for barcodes and QR codes.")

    # Check for pyzbar availability
    try:
        from pdf_ops import _HAS_PYZBAR
        if not _HAS_PYZBAR:
            st.warning(
                "The **pyzbar** library is not installed. "
                "Install it with `pip install pyzbar` to enable barcode detection. "
                "On Windows you also need the [Visual C++ Redistributable]"
                "(https://aka.ms/vs/17/release/vc_redist.x64.exe)."
            )
            return
    except ImportError:
        pass

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="barcode_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="barcode_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
    except PDFOpError as e:
        st.error(str(e))
        return

    pages_text = st.text_input(
        f"Pages to scan (blank = all {n_pages} pages)",
        value="", key="barcode_pages",
    )

    col1, col2 = st.columns(2)
    with col1:
        dpi = st.slider("Scan DPI (higher = more accurate but slower)", 100, 400, 200, 50, key="barcode_dpi")

    if st.button("Scan for Barcodes", type="primary", key="barcode_btn"):
        try:
            sel_pages = parse_pages_list(pages_text) if pages_text.strip() else None
            with st.spinner("Scanning pages for barcodes..."):
                results = detect_barcodes(base_bytes, pages=sel_pages, dpi=dpi, password=pw or None)
        except PDFOpError as e:
            st.error(str(e))
            return

        if not results:
            st.info("No barcodes or QR codes found on the selected pages.")
            return

        st.session_state["_barcode_result"] = results
        st.session_state["_barcode_src_name"] = base_name

    results = st.session_state.get("_barcode_result")
    src_name = st.session_state.get("_barcode_src_name", "pdf")
    if not results:
        return

    qr_count = sum(1 for r in results if r["type"] == "QRCODE")
    bar_count = len(results) - qr_count
    st.success(f"Found **{len(results)}** code(s): {qr_count} QR, {bar_count} barcode(s).")

    import pandas as pd
    df = pd.DataFrame(results)
    df.columns = ["Page", "Type", "Data", "Bbox"]
    display_df = df[["Page", "Type", "Data"]]
    st.dataframe(display_df, use_container_width=True)

    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download results as CSV",
        data=csv,
        file_name=f"{src_name}_barcodes.csv",
        mime="text/csv",
        key="barcode_csv_dl",
    )


# ── Tool: Page Size Mix Report ────────────────────────────────────────────────
def render_page_size_mix() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Page Size Mix Report")
    st.write("Detect mixed page sizes and orientations across your PDF.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="psmix_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="psmix_pw")

    if st.button("Analyse Page Sizes", type="primary", key="psmix_btn"):
        try:
            with st.spinner("Analysing pages..."):
                report = page_size_report(base_bytes, password=pw or None)
        except PDFOpError as e:
            st.error(str(e))
            return
        st.session_state["_psmix_result"] = report
        st.session_state["_psmix_src"] = base_name

    report = st.session_state.get("_psmix_result")
    src_name = st.session_state.get("_psmix_src", "pdf")
    if not report:
        return

    import pandas as pd

    df = pd.DataFrame(report)
    df.columns = ["Page", "Width (pt)", "Height (pt)", "Width (in)", "Height (in)", "Orientation", "Size"]

    # Summary stats
    sizes = df["Size"].value_counts()
    orientations = df["Orientation"].value_counts()
    is_mixed = len(sizes) > 1 or len(orientations) > 1

    if is_mixed:
        st.warning(f"Mixed page sizes detected across {len(report)} pages.")
    else:
        st.success(f"All {len(report)} pages are uniform: **{sizes.index[0]}** / **{orientations.index[0]}**.")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Size breakdown**")
        for size, count in sizes.items():
            st.write(f"- {size}: {count} page(s)")
    with c2:
        st.markdown("**Orientation breakdown**")
        for orient, count in orientations.items():
            st.write(f"- {orient}: {count} page(s)")

    st.dataframe(df, use_container_width=True)

    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download report as CSV",
        data=csv,
        file_name=f"{src_name}_page_sizes.csv",
        mime="text/csv",
        key="psmix_csv",
    )

    # Offer to normalize if mixed
    if is_mixed:
        st.divider()
        st.markdown("### Normalize pages")
        target = st.selectbox(
            "Resize all pages to",
            ["A4", "Letter", "Legal", "A3", "A5"],
            key="psmix_normalize_target",
        )
        if st.button("Normalize all pages", key="psmix_normalize_btn"):
            try:
                with st.spinner("Resizing pages..."):
                    result = resize_pages(base_bytes, target_size=target.lower(), password=pw or None)
                st.success(f"All pages resized to {target} — {bytes_size(len(result))}")
                _record_history("Normalize page sizes", src_name, result)
                st.download_button(
                    "Download normalized PDF",
                    data=result,
                    file_name=f"{src_name}_normalized.pdf",
                    mime="application/pdf",
                    key="psmix_norm_dl",
                )
            except Exception as e:
                st.error(str(e))


# ── Tool: Split by Orientation ───────────────────────────────────────────────
def render_split_by_orientation() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Split by Page Orientation")
    st.write("Separate landscape and portrait pages into two PDFs.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="splitor_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="splitor_pw")

    if st.button("Split by Orientation", type="primary", key="splitor_btn"):
        try:
            with st.spinner("Splitting pages..."):
                parts = split_by_orientation(base_bytes, password=pw or None)
        except PDFOpError as e:
            st.error(str(e))
            return

        portrait_data = parts["portrait"]
        landscape_data = parts["landscape"]

        if portrait_data is None and landscape_data is None:
            st.info("No pages found.")
            return

        if portrait_data and landscape_data:
            p_count = page_count(portrait_data)
            l_count = page_count(landscape_data)
            st.success(f"Split into **{p_count} portrait** and **{l_count} landscape** page(s).")
        elif portrait_data:
            st.info("All pages are portrait — nothing to split.")
        else:
            st.info("All pages are landscape — nothing to split.")

        c1, c2 = st.columns(2)
        with c1:
            if portrait_data:
                st.markdown("**Portrait pages**")
                _record_history("Split portrait", base_name, portrait_data)
                st.download_button(
                    "Download Portrait PDF",
                    data=portrait_data,
                    file_name=f"{base_name}_portrait.pdf",
                    mime="application/pdf",
                    key="splitor_portrait_dl",
                )
            else:
                st.caption("No portrait pages.")
        with c2:
            if landscape_data:
                st.markdown("**Landscape pages**")
                _record_history("Split landscape", base_name, landscape_data)
                st.download_button(
                    "Download Landscape PDF",
                    data=landscape_data,
                    file_name=f"{base_name}_landscape.pdf",
                    mime="application/pdf",
                    key="splitor_landscape_dl",
                )
            else:
                st.caption("No landscape pages.")


# ── Tool: Duplicate Pages ────────────────────────────────────────────────────
def render_duplicate_pages() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Duplicate Pages")
    st.write("Repeat selected pages multiple times (useful for print multiples, labels, etc.).")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="dup_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="dup_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
        st.caption(f"Pages: {n_pages}")
    except PDFOpError as e:
        st.error(str(e))
        return

    pages_text = st.text_input(
        "Pages to duplicate (e.g. 1,3-5 — blank = all pages)",
        value="", key="dup_pages",
    )
    copies = st.number_input(
        "Number of copies per page",
        min_value=2, max_value=100, value=2, step=1, key="dup_copies",
    )

    if st.button("Duplicate Pages", type="primary", key="dup_btn"):
        try:
            sel_pages = parse_pages_list(pages_text) if pages_text.strip() else list(range(1, n_pages + 1))
            with st.spinner("Duplicating pages..."):
                result = duplicate_pages(base_bytes, sel_pages, copies=int(copies), password=pw or None)
            new_count = page_count(result)
            st.success(f"Done — {n_pages} → {new_count} pages ({bytes_size(len(result))})")
            _record_history("Duplicate pages", base_name, result)
            st.download_button(
                "Download PDF",
                data=result,
                file_name=f"{base_name}_duplicated.pdf",
                mime="application/pdf",
                key="dup_dl",
            )
        except Exception as e:
            st.error(str(e))


# ── Tool: Replace Page ───────────────────────────────────────────────────────
def render_replace_page() -> None:
    pdf_map, pdf_names = _get_pdfs()

    st.subheader("Replace Page")
    st.write("Swap a page with one from another PDF or an image.")

    base_name = st.selectbox("Choose a PDF", options=pdf_names, key="rpl_pdf")
    base_bytes = pdf_map[base_name]
    pw = st.text_input("Password (if encrypted)", type="password", key="rpl_pw")

    try:
        n_pages = page_count(base_bytes, password=pw or None)
    except PDFOpError as e:
        st.error(str(e))
        return

    target_page = st.number_input(
        "Page number to replace",
        min_value=1, max_value=n_pages, value=1, step=1, key="rpl_target",
    )

    replace_mode = st.radio(
        "Replace with",
        ["Page from another PDF", "An image file"],
        horizontal=True, key="rpl_mode",
    )

    if replace_mode == "Page from another PDF":
        src_name = st.selectbox("Source PDF", options=pdf_names, key="rpl_src_pdf")
        src_bytes = pdf_map[src_name]
        src_pw = st.text_input("Source PDF password (if encrypted)", type="password", key="rpl_src_pw")

        try:
            src_n = page_count(src_bytes, password=src_pw or None)
        except PDFOpError as e:
            st.error(str(e))
            return

        src_page = st.number_input(
            "Page number from source",
            min_value=1, max_value=src_n, value=1, step=1, key="rpl_src_page",
        )

        if st.button("Replace Page", type="primary", key="rpl_pdf_btn"):
            try:
                # Extract the chosen page from source first
                with st.spinner("Replacing page..."):
                    src_single = extract_pages(src_bytes, [int(src_page)], password=src_pw or None)
                    result = replace_page(
                        base_bytes,
                        page_num=int(target_page),
                        replacement_pdf_bytes=src_single,
                        password=pw or None,
                    )
                st.success(f"Page {target_page} replaced — {bytes_size(len(result))}")
                _record_history("Replace page (PDF)", base_name, result)
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_replaced_p{target_page}.pdf",
                    mime="application/pdf",
                    key="rpl_pdf_dl",
                )
            except Exception as e:
                st.error(str(e))

    else:  # Image
        img_file = st.file_uploader(
            "Upload replacement image",
            type=["png", "jpg", "jpeg", "bmp", "tiff", "webp"],
            key="rpl_img_upload",
        )

        if img_file and st.button("Replace Page", type="primary", key="rpl_img_btn"):
            try:
                img_bytes = img_file.read()
                with st.spinner("Replacing page with image..."):
                    result = replace_page(
                        base_bytes,
                        page_num=int(target_page),
                        replacement_image_bytes=img_bytes,
                        password=pw or None,
                    )
                st.success(f"Page {target_page} replaced with image — {bytes_size(len(result))}")
                _record_history("Replace page (image)", base_name, result)
                st.download_button(
                    "Download PDF",
                    data=result,
                    file_name=f"{base_name}_replaced_p{target_page}.pdf",
                    mime="application/pdf",
                    key="rpl_img_dl",
                )
            except Exception as e:
                st.error(str(e))


# ── Tool: Email Result ────────────────────────────────────────────────────────
def _upload_to_gdrive(pdf_map: Dict[str, bytes], names: List[str]) -> List[Tuple[str, str | None, str | None]]:
    """Upload PDFs to Google Drive. Returns list of (name, link_or_None, error_or_None)."""
    from googleapiclient.discovery import build as _gd_build
    from googleapiclient.http import MediaIoBaseUpload as _MediaUpload
    from google.oauth2.service_account import Credentials as _SACreds

    creds_path = os.environ.get("GOOGLE_DRIVE_CREDENTIALS_JSON", "")
    folder_id = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "")
    creds = _SACreds.from_service_account_file(
        creds_path, scopes=["https://www.googleapis.com/auth/drive.file"]
    )
    service = _gd_build("drive", "v3", credentials=creds)

    results: List[Tuple[str, str | None, str | None]] = []
    for name in names:
        file_metadata: dict = {"name": name.replace(" ", "_")}
        if folder_id.strip():
            file_metadata["parents"] = [folder_id.strip()]
        media = _MediaUpload(io.BytesIO(pdf_map[name]), mimetype="application/pdf")
        try:
            uploaded = service.files().create(
                body=file_metadata, media_body=media, fields="id,webViewLink"
            ).execute()
            link = uploaded.get("webViewLink", f"https://drive.google.com/file/d/{uploaded['id']}/view")
            results.append((name, link, None))
        except Exception as e:
            results.append((name, None, str(e)))
    return results


def _is_gdrive_configured() -> bool:
    """Check if Google Drive service account is configured and libraries are available."""
    try:
        from googleapiclient.discovery import build as _gd_build  # noqa: F401
        from google.oauth2.service_account import Credentials as _SACreds  # noqa: F401
    except ImportError:
        return False
    creds_path = os.environ.get("GOOGLE_DRIVE_CREDENTIALS_JSON", "")
    return bool(creds_path) and os.path.isfile(creds_path)


def render_email_result() -> None:
    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.base import MIMEBase
    from email.mime.text import MIMEText
    from email import encoders

    st.subheader("Email Result")
    st.write("Enter your email address to receive your processed PDFs.")

    smtp_host = os.environ.get("SMTP_HOST", "")
    smtp_port = os.environ.get("SMTP_PORT", "587")
    smtp_user = os.environ.get("SMTP_USER", "")
    smtp_password = os.environ.get("SMTP_PASSWORD", "")
    smtp_from = os.environ.get("SMTP_FROM", "") or smtp_user

    if not smtp_host or not smtp_user or not smtp_password:
        st.info(
            "**Email service is not configured.** To enable this feature, "
            "the administrator must set the following environment variables:\n\n"
            "```\nSMTP_HOST=smtp.gmail.com\nSMTP_PORT=587\n"
            "SMTP_USER=<sender-email>\nSMTP_PASSWORD=<app-password>\n"
            "SMTP_FROM=<sender-email>\n```"
        )
        return

    pdf_map, pdf_names = _get_pdfs()

    selected = st.multiselect("Select PDF(s) to send", options=pdf_names, default=pdf_names[:1], key="email_pdfs")
    recipient = st.text_input("Your email address", key="email_to")

    gdrive_available = _is_gdrive_configured()
    include_drive = False
    if gdrive_available:
        include_drive = st.checkbox(
            "Also upload to Google Drive and include link in email",
            value=True,
            key="email_include_drive",
        )

    if st.button("Send to my Email", type="primary", key="email_send_btn"):
        if not selected:
            st.warning("Select at least one PDF.")
            return
        if not recipient or "@" not in recipient:
            st.warning("Enter a valid email address.")
            return

        # Upload to Drive first if requested
        drive_links: Dict[str, str] = {}
        if include_drive:
            try:
                with st.spinner("Uploading to Google Drive..."):
                    drive_results = _upload_to_gdrive(pdf_map, selected)
                for name, link, err in drive_results:
                    if link:
                        drive_links[name] = link
                    if err:
                        st.warning(f"Drive upload failed for **{name}**: {err}")
            except Exception as e:
                st.warning(f"Google Drive upload failed: {e}")

        # Build email
        msg = MIMEMultipart()
        msg["From"] = smtp_from
        msg["To"] = recipient
        msg["Subject"] = f"Your PDF{'s' if len(selected) > 1 else ''} from GhostPDF"

        body_lines = ["Here are your processed PDF files.\n"]
        if drive_links:
            body_lines.append("Google Drive links:")
            for name, link in drive_links.items():
                body_lines.append(f"  - {name}: {link}")
            body_lines.append("")
        body_lines.append("Files are also attached to this email.")
        msg.attach(MIMEText("\n".join(body_lines), "plain"))

        for name in selected:
            part = MIMEBase("application", "pdf")
            part.set_payload(pdf_map[name])
            encoders.encode_base64(part)
            safe_name = name.replace(" ", "_")
            part.add_header("Content-Disposition", f"attachment; filename=\"{safe_name}\"")
            msg.attach(part)

        try:
            with st.spinner("Sending email..."):
                with smtplib.SMTP(smtp_host, int(smtp_port)) as server:
                    server.starttls()
                    server.login(smtp_user, smtp_password)
                    server.send_message(msg)
            st.success(f"Email sent to **{recipient}** with {len(selected)} attachment(s).")
            if drive_links:
                st.info(f"Google Drive links included for {len(drive_links)} file(s).")
        except Exception as e:
            st.error(f"Failed to send email: {e}")


# ── Tool: Cloud Export (Google Drive) ─────────────────────────────────────────
def render_cloud_export() -> None:
    st.subheader("Cloud Export — Google Drive")
    st.write("Upload processed PDFs to Google Drive via a service account.")

    try:
        from googleapiclient.discovery import build as _gd_build  # noqa: F401
        from google.oauth2.service_account import Credentials as _SACreds  # noqa: F401
        _HAS_GDRIVE = True
    except ImportError:
        _HAS_GDRIVE = False

    if not _HAS_GDRIVE:
        st.info(
            "**Google Drive libraries not installed.** Run:\n\n"
            "```\npip install google-api-python-client google-auth-oauthlib\n```\n\n"
            "Then restart the app."
        )
        return

    creds_path = os.environ.get("GOOGLE_DRIVE_CREDENTIALS_JSON", "")

    if not creds_path or not os.path.isfile(creds_path):
        st.info(
            "**Google Drive is not configured.** Set the following environment "
            "variable to the path of your service-account JSON key:\n\n"
            "```\nGOOGLE_DRIVE_CREDENTIALS_JSON=/path/to/service-account.json\n"
            "GOOGLE_DRIVE_FOLDER_ID=<optional-folder-id>\n```"
        )
        return

    pdf_map, pdf_names = _get_pdfs()

    selected = st.multiselect("Select PDF(s) to upload", options=pdf_names, default=pdf_names[:1], key="gdrive_pdfs")

    if st.button("Upload to Google Drive", type="primary", key="gdrive_upload_btn"):
        if not selected:
            st.warning("Select at least one PDF to upload.")
            return

        try:
            with st.spinner("Uploading to Google Drive..."):
                results = _upload_to_gdrive(pdf_map, selected)
        except Exception as e:
            st.error(f"Failed to authenticate with Google Drive: {e}")
            return

        for name, link, err in results:
            if err:
                st.error(f"**{name}**: {err}")
            else:
                st.success(f"**{name}** — [Open in Drive]({link})")


# ── Route to active tool ─────────────────────────────────────────────────────
_TOOL_RENDERERS = {
    "home": render_home,
    "merge": render_merge,
    "split": render_split,
    "splitbm": render_split_bookmarks,
    "edit": render_edit,
    "crop": render_crop,
    "resize": render_resize,
    "extract": render_extract,
    "pagenum": render_pagenum,
    "headfoot": render_headfoot,
    "reverse": render_reverse,
    "pages": render_pages,
    "nup": render_nup,
    "booklet": render_booklet,
    "text": render_text,
    "ocr": render_ocr,
    "search": render_search,
    "redact": render_redact,
    "forms": render_forms,
    "bookmarks": render_bookmarks,
    "watermark": render_watermark,
    "extractimg": render_extractimg,
    "pdf2img": render_pdf2img,
    "img2pdf": render_img2pdf,
    "url2pdf": render_url2pdf,
    "convert": render_convert_hub,
    "docx2pdf": render_docx2pdf,
    "pptx2pdf": render_pptx2pdf,
    "pdf2docx": render_pdf2docx,
    "pdf2pptx": render_pdf2pptx,
    "diff": render_diff,
    "audit": render_audit,
    "security": render_security,
    "sanitize": render_sanitize,
    "flatten": render_flatten,
    "meta": render_meta,
    "opt": render_opt,
    "batch": render_batch,
    "pipeline": render_pipeline,
    "folder": render_folder,
    "bundle": render_bundle,
    "history": render_history,
    # Hub entries (consolidated sidebar)
    "pagefmt": render_pagefmt,
    "layout": render_layout_hub,
    "textocr": render_textocr,
    "securityhub": render_securityhub,
    "fileshub": render_fileshub,
}

# ── Viewer & Annotate (external module) ──────────────────────────────────────
from viewer import render_viewer, render_annotate, render_side_by_side
_TOOL_RENDERERS["viewer"] = render_viewer
_TOOL_RENDERERS["annotate"] = render_annotate
_TOOL_RENDERERS["sidebyside"] = render_side_by_side
_TOOL_RENDERERS["links"] = render_link_extractor
_TOOL_RENDERERS["tables"] = render_tables
_TOOL_RENDERERS["pdf2md"] = render_pdf2md
_TOOL_RENDERERS["barcode"] = render_barcode
_TOOL_RENDERERS["pagesizes"] = render_page_size_mix
_TOOL_RENDERERS["splitorient"] = render_split_by_orientation
_TOOL_RENDERERS["dupepages"] = render_duplicate_pages
_TOOL_RENDERERS["replacepage"] = render_replace_page
_TOOL_RENDERERS["email"] = render_email_result
_TOOL_RENDERERS["cloudexport"] = render_cloud_export
_TOOL_RENDERERS["admin_analytics"] = render_admin_analytics

from auth import render_inline_login_prompt
from ads import render_tool_top

if active_tool == "login":
    # Dedicated login page (from sidebar sign-in button)
    render_login_page()
elif active_tool not in FREE_TOOLS and not st.session_state.get("authenticated", False):
    render_inline_login_prompt(active_tool, _TOOL_KEY_TO_LABEL.get(active_tool, active_tool))
else:
    # Show ad banner at top of free tools (not home — it has its own banner)
    if active_tool in FREE_TOOLS and active_tool != "home":
        render_tool_top(active_tool)
    renderer = _TOOL_RENDERERS.get(active_tool, render_home)
    renderer()
_end_shell()
