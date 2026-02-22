"""PDF Viewer and Annotation tools for GhostPDF."""
from __future__ import annotations

import base64
import datetime
import io
from typing import Dict, List, Tuple

import streamlit as st
import streamlit.components.v1 as components

from analytics import record_event

# Monkey-patch streamlit-drawable-canvas to fix background_image on newer Streamlit.
# The library calls the removed st_image.image_to_url. We replace st_canvas with a
# version that registers images via Streamlit's runtime MediaFileManager, returning
# a proper /media/… URL that the React component can resolve.
def _patch_drawable_canvas():
    import numpy as np
    from hashlib import md5
    import streamlit_drawable_canvas as _sdc
    _orig_component = _sdc._component_func

    def _image_to_media_url(img, width, key):
        """Save a PIL image through Streamlit's media file manager, return URL path."""
        from streamlit.runtime import get_instance
        runtime = get_instance()
        mgr = runtime.media_file_mgr
        resized = _sdc._resize_img(img, img.height, width)
        buf = io.BytesIO()
        resized.save(buf, format="PNG")
        img_bytes = buf.getvalue()
        image_id = f"drawable-canvas-bg-{md5(img_bytes).hexdigest()}-{key}"
        url = mgr.add(img_bytes, "image/png", image_id)
        return url

    def _patched_st_canvas(
        fill_color="#eee", stroke_width=20, stroke_color="black",
        background_color="", background_image=None, update_streamlit=True,
        height=400, width=600, drawing_mode="freedraw", initial_drawing=None,
        display_toolbar=True, point_display_radius=3, key=None,
    ):
        background_image_url = None
        if background_image is not None:
            background_image = _sdc._resize_img(background_image, height, width)
            buf = io.BytesIO()
            background_image.save(buf, format="PNG")
            img_bytes = buf.getvalue()
            image_id = f"drawable-canvas-bg-{md5(img_bytes).hexdigest()}-{key}"
            try:
                from streamlit.runtime import get_instance
                runtime = get_instance()
                mgr = runtime.media_file_mgr
                background_image_url = mgr.add(img_bytes, "image/png", image_id)
            except Exception:
                # Fallback: inline data URL (may not work if Streamlit prepends origin)
                b64 = base64.b64encode(img_bytes).decode()
                background_image_url = f"data:image/png;base64,{b64}"
            background_color = ""

        initial_drawing = (
            {"version": "4.4.0"} if initial_drawing is None else initial_drawing
        )
        initial_drawing["background"] = background_color

        component_value = _orig_component(
            fillColor=fill_color, strokeWidth=stroke_width,
            strokeColor=stroke_color, backgroundColor=background_color,
            backgroundImageURL=background_image_url,
            realtimeUpdateStreamlit=update_streamlit and (drawing_mode != "polygon"),
            canvasHeight=height, canvasWidth=width, drawingMode=drawing_mode,
            initialDrawing=initial_drawing, displayToolbar=display_toolbar,
            displayRadius=point_display_radius, key=key, default=None,
        )
        if component_value is None:
            return _sdc.CanvasResult
        return _sdc.CanvasResult(
            np.asarray(_sdc._data_url_to_image(component_value["data"])),
            component_value["raw"],
        )

    _sdc.st_canvas = _patched_st_canvas

try:
    _patch_drawable_canvas()
except ImportError:
    pass

from pdf_ops import (
    PDFOpError,
    add_measurement,
    add_stamp_annotation,
    add_sticky_note,
    apply_canvas_annotations,
    apply_text_markup,
    extract_text_blocks,
    page_count,
    render_page_image,
    replace_text_in_pdf,
)


# ── Helpers (duplicated from app.py to avoid circular imports) ────────────────

def _get_pdfs() -> Tuple[Dict[str, bytes], List[str]]:
    pdfs = st.session_state.get("pdfs", [])
    if not pdfs:
        st.warning("No PDFs uploaded. Go to **Home** to upload files first.")
        st.stop()
    pdf_map: Dict[str, bytes] = {}
    pdf_names: List[str] = []
    for name, data in pdfs:
        pdf_map[name] = data
        pdf_names.append(name)
    return pdf_map, pdf_names


def _record_history(operation_type: str, input_filename: str, output_bytes: bytes, display_name: str | None = None) -> None:
    entry = {
        "name": display_name or f"{operation_type} → {input_filename}",
        "input_filename": input_filename,
        "output_bytes": output_bytes,
        "output_size": len(output_bytes),
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "operation_type": operation_type,
    }
    hist = st.session_state.get("op_history", [])
    hist.append(entry)
    if len(hist) > 10:
        hist = hist[-10:]
    st.session_state["op_history"] = hist
    try:
        record_event(operation_type, input_filename, len(output_bytes))
    except Exception:
        pass


# ── PDF Viewer ────────────────────────────────────────────────────────────────

def render_viewer() -> None:
    st.header("PDF Viewer")
    pdf_map, pdf_names = _get_pdfs()
    name = st.selectbox("Select PDF", pdf_names, key="viewer_pdf_select")
    pw = st.text_input("Password (if encrypted)", type="password", key="viewer_pw")
    data = pdf_map[name]

    size_mb = len(data) / (1024 * 1024)
    if size_mb > 5:
        st.warning(f"This PDF is {size_mb:.1f} MB. Large files may be slow to render in the browser.")

    b64 = base64.b64encode(data).decode()

    html = f"""
<!DOCTYPE html>
<html>
<head>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: #1e1e2e; font-family: -apple-system, BlinkMacSystemFont, sans-serif; color: #cdd6f4; }}
#toolbar {{
    position: sticky; top: 0; z-index: 100;
    display: flex; align-items: center; gap: 8px;
    padding: 8px 16px; background: #313244; border-bottom: 1px solid #45475a;
}}
#toolbar button {{
    background: #45475a; color: #cdd6f4; border: none; border-radius: 6px;
    padding: 6px 14px; cursor: pointer; font-size: 14px;
}}
#toolbar button:hover {{ background: #585b70; }}
#toolbar input {{
    background: #45475a; color: #cdd6f4; border: 1px solid #585b70; border-radius: 6px;
    padding: 4px 8px; width: 60px; text-align: center; font-size: 14px;
}}
#toolbar span {{ font-size: 14px; }}
#search-box {{
    margin-left: auto; display: flex; align-items: center; gap: 4px;
}}
#search-box input {{
    width: 160px; background: #45475a; color: #cdd6f4; border: 1px solid #585b70;
    border-radius: 6px; padding: 4px 8px; font-size: 14px;
}}
#pages-container {{
    display: flex; flex-direction: column; align-items: center;
    gap: 12px; padding: 16px; overflow-y: auto;
}}
.page-wrapper {{
    background: white; box-shadow: 0 2px 12px rgba(0,0,0,0.4);
}}
canvas {{ display: block; }}
#loading {{ text-align: center; padding: 40px; font-size: 18px; }}
</style>
</head>
<body>
<div id="toolbar">
    <button id="prevBtn" title="Previous page">&#9664;</button>
    <span>Page </span>
    <input id="pageInput" type="number" min="1" value="1" />
    <span id="pageCount">/ ?</span>
    <button id="nextBtn" title="Next page">&#9654;</button>
    <span style="margin-left:12px">Zoom:</span>
    <button id="zoomOut">−</button>
    <span id="zoomLevel">100%</span>
    <button id="zoomIn">+</button>
    <button id="fitWidth">Fit W</button>
    <div id="search-box">
        <input id="searchInput" placeholder="Search text…" />
        <button id="searchBtn">Find</button>
    </div>
</div>
<div id="pages-container">
    <div id="loading">Loading PDF…</div>
</div>

<script type="module">
const PDFJS_CDN = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.4.168/pdf.min.mjs";
const WORKER_CDN = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.4.168/pdf.worker.min.mjs";

const {{ getDocument, GlobalWorkerOptions }} = await import(PDFJS_CDN);
GlobalWorkerOptions.workerSrc = WORKER_CDN;

const b64 = "{b64}";
const raw = atob(b64);
const arr = new Uint8Array(raw.length);
for (let i = 0; i < raw.length; i++) arr[i] = raw.charCodeAt(i);

let pdfDoc = null;
let currentScale = 1.0;
const renderedPages = {{}};
const container = document.getElementById("pages-container");

async function loadPDF() {{
    const loadingTask = getDocument({{ data: arr.slice() }});
    pdfDoc = await loadingTask.promise;
    document.getElementById("pageCount").textContent = "/ " + pdfDoc.numPages;
    document.getElementById("pageInput").max = pdfDoc.numPages;
    document.getElementById("loading").remove();
    renderAllVisible();
}}

async function renderPage(num) {{
    if (renderedPages[num]) {{
        // re-render at new scale
        const wrapper = renderedPages[num];
        const canvas = wrapper.querySelector("canvas");
        const page = await pdfDoc.getPage(num);
        const vp = page.getViewport({{ scale: currentScale * 1.5 }});
        canvas.width = vp.width;
        canvas.height = vp.height;
        canvas.style.width = (vp.width / 1.5) + "px";
        canvas.style.height = (vp.height / 1.5) + "px";
        await page.render({{ canvasContext: canvas.getContext("2d"), viewport: vp }}).promise;
        return;
    }}
    const page = await pdfDoc.getPage(num);
    const vp = page.getViewport({{ scale: currentScale * 1.5 }});
    const wrapper = document.createElement("div");
    wrapper.className = "page-wrapper";
    wrapper.id = "page-" + num;
    const canvas = document.createElement("canvas");
    canvas.width = vp.width;
    canvas.height = vp.height;
    canvas.style.width = (vp.width / 1.5) + "px";
    canvas.style.height = (vp.height / 1.5) + "px";
    wrapper.appendChild(canvas);
    container.appendChild(wrapper);
    renderedPages[num] = wrapper;
    await page.render({{ canvasContext: canvas.getContext("2d"), viewport: vp }}).promise;
}}

async function renderAllVisible() {{
    if (!pdfDoc) return;
    for (let i = 1; i <= pdfDoc.numPages; i++) {{
        await renderPage(i);
    }}
}}

function goToPage(num) {{
    const el = document.getElementById("page-" + num);
    if (el) el.scrollIntoView({{ behavior: "smooth", block: "start" }});
    document.getElementById("pageInput").value = num;
}}

document.getElementById("prevBtn").addEventListener("click", () => {{
    const cur = parseInt(document.getElementById("pageInput").value) || 1;
    if (cur > 1) {{ document.getElementById("pageInput").value = cur - 1; goToPage(cur - 1); }}
}});
document.getElementById("nextBtn").addEventListener("click", () => {{
    const cur = parseInt(document.getElementById("pageInput").value) || 1;
    if (pdfDoc && cur < pdfDoc.numPages) {{ document.getElementById("pageInput").value = cur + 1; goToPage(cur + 1); }}
}});
document.getElementById("pageInput").addEventListener("change", (e) => {{
    const v = parseInt(e.target.value) || 1;
    goToPage(Math.max(1, Math.min(v, pdfDoc ? pdfDoc.numPages : 1)));
}});

document.getElementById("zoomIn").addEventListener("click", async () => {{
    currentScale = Math.min(currentScale + 0.25, 4.0);
    document.getElementById("zoomLevel").textContent = Math.round(currentScale * 100) + "%";
    await renderAllVisible();
}});
document.getElementById("zoomOut").addEventListener("click", async () => {{
    currentScale = Math.max(currentScale - 0.25, 0.25);
    document.getElementById("zoomLevel").textContent = Math.round(currentScale * 100) + "%";
    await renderAllVisible();
}});
document.getElementById("fitWidth").addEventListener("click", async () => {{
    if (!pdfDoc) return;
    const page = await pdfDoc.getPage(1);
    const vp = page.getViewport({{ scale: 1.0 }});
    const cw = container.clientWidth - 40;
    currentScale = cw / (vp.width / 1.5) ;
    document.getElementById("zoomLevel").textContent = Math.round(currentScale * 100) + "%";
    await renderAllVisible();
}});

document.getElementById("searchBtn").addEventListener("click", () => {{
    const q = document.getElementById("searchInput").value.trim();
    if (!q) return;
    // Simple text search: use browser find as fallback
    if (window.find) window.find(q);
}});
document.getElementById("searchInput").addEventListener("keydown", (e) => {{
    if (e.key === "Enter") document.getElementById("searchBtn").click();
}});

loadPDF();
</script>
</body>
</html>
"""
    components.html(html, height=800, scrolling=True)


# ── Annotate ──────────────────────────────────────────────────────────────────

def render_annotate() -> None:
    st.header("Annotate PDF")
    pdf_map, pdf_names = _get_pdfs()
    name = st.selectbox("Select PDF", pdf_names, key="annot_pdf_select")
    pw = st.text_input("Password (if encrypted)", type="password", key="annot_pw") or None
    data = pdf_map[name]

    try:
        n_pages = page_count(data, password=pw)
    except PDFOpError as e:
        st.error(str(e))
        return

    tab_draw, tab_markup, tab_edit, tab_notes, tab_stamps, tab_measure, tab_export = st.tabs(
        ["Draw & Shapes", "Text Markup", "Edit Text", "Sticky Notes", "Stamps", "Measure", "Export"]
    )

    # ── Tab 1: Draw & Shapes ──────────────────────────────────────────────
    with tab_draw:
        _render_draw_tab(name, data, pw, n_pages)

    # ── Tab 2: Text Markup ────────────────────────────────────────────────
    with tab_markup:
        _render_markup_tab(name, data, pw, n_pages)

    # ── Tab 3: Edit Text ─────────────────────────────────────────────────
    with tab_edit:
        _render_edit_text_tab(name, data, pw, n_pages)

    # ── Tab 4: Sticky Notes + Comment Threads ─────────────────────────────
    with tab_notes:
        _render_notes_tab(name, data, pw, n_pages)

    # ── Tab 5: Stamps ─────────────────────────────────────────────────────
    with tab_stamps:
        _render_stamps_tab(name, data, pw, n_pages)

    # ── Tab 6: Measure ────────────────────────────────────────────────────
    with tab_measure:
        _render_measure_tab(name, data, pw, n_pages)

    # ── Tab 7: Export ─────────────────────────────────────────────────────
    with tab_export:
        _render_export_tab(name, data, pw, n_pages)


def _render_edit_text_tab(name: str, data: bytes, pw: str | None, n_pages: int) -> None:
    page_num = st.number_input("Page", 1, n_pages, 1, key="edit_text_page")

    try:
        spans = extract_text_blocks(data, page_num, password=pw)
    except PDFOpError as e:
        st.error(str(e))
        return

    if not spans:
        st.info("No editable text found on this page.")
        return

    # Show page preview
    try:
        png_bytes, _, _ = render_page_image(data, page_num, dpi=100, password=pw)
        from PIL import Image
        img = Image.open(io.BytesIO(png_bytes))
        st.image(img, caption=f"Page {page_num} preview", use_container_width=True)
    except PDFOpError:
        pass

    st.subheader("Text blocks")
    st.caption("Edit the text fields below and click **Apply Changes** to update the PDF.")

    # Render editable fields grouped by block
    edited_values = {}
    current_block = None
    for i, span in enumerate(spans):
        if span["block_idx"] != current_block:
            current_block = span["block_idx"]
            st.markdown(f"---\n**Block {current_block + 1}**  ·  font: {span['font']}  ·  size: {span['size']:.1f}")
        edited_values[i] = st.text_input(
            f"Span {i + 1}",
            value=span["text"],
            key=f"edit_span_{name}_{page_num}_{i}",
            label_visibility="collapsed",
        )

    if st.button("Apply Changes", key="edit_text_apply", type="primary"):
        replacements = []
        for i, span in enumerate(spans):
            new_text = edited_values[i]
            if new_text != span["text"]:
                replacements.append({
                    "bbox": span["bbox"],
                    "original": span["text"],
                    "new_text": new_text,
                    "font_size": span["size"],
                    "color": span["color"],
                })

        if not replacements:
            st.warning("No changes detected. Edit a text field first.")
            return

        try:
            result_bytes = replace_text_in_pdf(data, page_num, replacements, password=pw)
        except PDFOpError as e:
            st.error(str(e))
            return

        st.success(f"Replaced text in {len(replacements)} span(s) on page {page_num}.")
        st.download_button(
            "Download edited PDF",
            result_bytes,
            file_name=f"edited_{name}",
            mime="application/pdf",
            key="edit_text_download",
        )
        _record_history("Edit text", name, result_bytes)


def _render_draw_tab(name: str, data: bytes, pw: str | None, n_pages: int) -> None:
    try:
        import streamlit_drawable_canvas
        st_canvas = streamlit_drawable_canvas.st_canvas
    except ImportError:
        st.error("Install `streamlit-drawable-canvas` to use the drawing tools:\n\n`pip install streamlit-drawable-canvas>=0.9.3`")
        return

    page_num = st.number_input("Page", 1, n_pages, 1, key="draw_page")
    try:
        png_bytes, w_pts, h_pts = render_page_image(data, page_num, dpi=150, password=pw)
    except PDFOpError as e:
        st.error(str(e))
        return

    from PIL import Image
    bg_img = Image.open(io.BytesIO(png_bytes))
    img_w, img_h = bg_img.size

    canvas_w = 700
    scale = canvas_w / img_w
    canvas_h = int(img_h * scale)

    col1, col2 = st.columns([3, 1])
    with col2:
        drawing_mode = st.selectbox(
            "Tool",
            ["freedraw", "rect", "circle", "line", "transform"],
            key="draw_mode",
        )
        stroke_color = st.color_picker("Stroke", "#FF0000", key="draw_stroke")
        fill_color = st.color_picker("Fill", "#000000", key="draw_fill")
        no_fill = st.checkbox("Transparent fill", value=True, key="draw_no_fill")
        stroke_width = st.slider("Stroke width", 1, 20, 3, key="draw_width")

    with col1:
        canvas_key = f"annot_canvas_{name}_{page_num}"
        effective_fill = "rgba(0,0,0,0)" if no_fill else fill_color
        canvas_result = st_canvas(
            fill_color=effective_fill,
            stroke_width=stroke_width,
            stroke_color=stroke_color,
            background_image=bg_img,
            height=canvas_h,
            width=canvas_w,
            drawing_mode=drawing_mode,
            key=canvas_key,
        )

    if canvas_result and canvas_result.json_data:
        objects = canvas_result.json_data.get("objects", [])
        if objects:
            skey = f"annot_objects_{name}_{page_num}"
            st.session_state[skey] = {
                "objects": objects,
                "canvas_w": canvas_w,
                "canvas_h": canvas_h,
            }
            st.info(f"{len(objects)} drawing object(s) on page {page_num}. Go to **Export** tab to burn into PDF.")


def _render_markup_tab(name: str, data: bytes, pw: str | None, n_pages: int) -> None:
    search_text = st.text_input("Text to mark up", key="markup_search")
    markup_type = st.selectbox("Markup type", ["highlight", "underline", "strikethrough"], key="markup_type")
    default_hex = {"highlight": "#FFFF00", "underline": "#0000FF", "strikethrough": "#FF0000"}
    color_hex = st.color_picker("Color", default_hex.get(markup_type, "#FFFF00"), key="markup_color")
    page_range = st.text_input("Pages (e.g. 1,3-5 — blank = all)", key="markup_pages")

    # Parse color
    ch = color_hex.lstrip("#")
    color_rgb = (int(ch[0:2], 16) / 255.0, int(ch[2:4], 16) / 255.0, int(ch[4:6], 16) / 255.0)

    # Parse page range
    pages_list = None
    if page_range.strip():
        pages_list = []
        for part in page_range.split(","):
            part = part.strip()
            if "-" in part:
                lo, hi = part.split("-", 1)
                pages_list.extend(range(int(lo), int(hi) + 1))
            else:
                pages_list.append(int(part))

    if st.button("Apply Markup", key="markup_apply", type="primary"):
        if not search_text.strip():
            st.warning("Enter text to search for.")
            return
        try:
            result_bytes, count = apply_text_markup(data, search_text, markup_type, pages=pages_list, color=color_rgb, password=pw)
        except PDFOpError as e:
            st.error(str(e))
            return

        if count == 0:
            st.warning(f"No matches found for \"{search_text}\".")
        else:
            st.success(f"Applied {markup_type} to {count} match(es).")
            st.download_button(
                f"Download {markup_type}ed PDF",
                result_bytes,
                file_name=f"{markup_type}_{name}",
                mime="application/pdf",
                key="markup_download",
            )
            _record_history(f"Text {markup_type}", name, result_bytes)


def _render_notes_tab(name: str, data: bytes, pw: str | None, n_pages: int) -> None:
    page_num = st.number_input("Page", 1, n_pages, 1, key="note_page")

    col1, col2 = st.columns(2)
    with col1:
        x_pct = st.slider("X position (%)", 0, 100, 10, key="note_x")
    with col2:
        y_pct = st.slider("Y position (%)", 0, 100, 10, key="note_y")

    note_text = st.text_area("Note text", key="note_text")
    icon = st.selectbox("Icon", ["Note", "Comment", "Help", "Key", "Insert", "Paragraph"], key="note_icon")
    color_hex = st.color_picker("Note color", "#FFFF00", key="note_color")
    ch = color_hex.lstrip("#")
    color_rgb = (int(ch[0:2], 16) / 255.0, int(ch[2:4], 16) / 255.0, int(ch[4:6], 16) / 255.0)

    if st.button("Add Note", key="note_apply", type="primary"):
        if not note_text.strip():
            st.warning("Enter note text.")
            return
        try:
            # Get page dimensions for percentage → point conversion
            _, w_pts, h_pts = render_page_image(data, page_num, dpi=72, password=pw)
            x_pt = w_pts * x_pct / 100.0
            y_pt = h_pts * y_pct / 100.0
            result_bytes = add_sticky_note(data, page_num, x_pt, y_pt, note_text, icon=icon, color=color_rgb, password=pw)
        except PDFOpError as e:
            st.error(str(e))
            return

        st.success(f"Added sticky note on page {page_num}.")
        st.download_button(
            "Download PDF with note",
            result_bytes,
            file_name=f"noted_{name}",
            mime="application/pdf",
            key="note_download",
        )
        _record_history("Sticky note", name, result_bytes)

    # ── Comment Threads ──────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("Comment Threads")
    st.caption("Add notes with reply chains. Export burns all threads as sticky notes into the PDF.")

    thread_key = f"comments_{name}_{page_num}"
    if thread_key not in st.session_state:
        st.session_state[thread_key] = []

    threads: list = st.session_state[thread_key]

    # Add new thread
    new_comment = st.text_input("New comment", key=f"new_thread_{name}_{page_num}")
    if st.button("Add Comment", key=f"add_thread_{name}_{page_num}"):
        if new_comment.strip():
            threads.append({
                "text": new_comment.strip(),
                "x_pct": x_pct,
                "y_pct": y_pct,
                "replies": [],
            })
            st.session_state[thread_key] = threads
            st.rerun()

    # Display existing threads with reply capability
    for t_idx, thread in enumerate(threads):
        with st.expander(f"Comment {t_idx + 1}: {thread['text'][:50]}{'...' if len(thread['text']) > 50 else ''}", expanded=False):
            st.write(thread["text"])
            for r_idx, reply in enumerate(thread["replies"]):
                st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;**Reply {r_idx + 1}:** {reply}")
            reply_text = st.text_input("Reply", key=f"reply_{name}_{page_num}_{t_idx}")
            if st.button("Add Reply", key=f"add_reply_{name}_{page_num}_{t_idx}"):
                if reply_text.strip():
                    thread["replies"].append(reply_text.strip())
                    st.session_state[thread_key] = threads
                    st.rerun()

    # Export threads as sticky notes
    if threads:
        if st.button("Export All Threads to PDF", key=f"export_threads_{name}_{page_num}"):
            try:
                current = data
                _, w_pts, h_pts = render_page_image(data, page_num, dpi=72, password=pw)
                for thread in threads:
                    combined = thread["text"]
                    for r_idx, reply in enumerate(thread["replies"]):
                        combined += f"\n  Reply {r_idx + 1}: {reply}"
                    tx = w_pts * thread["x_pct"] / 100.0
                    ty = h_pts * thread["y_pct"] / 100.0
                    current = add_sticky_note(current, page_num, tx, ty, combined, password=pw)
                st.success(f"Exported {len(threads)} comment thread(s) as sticky notes.")
                st.download_button(
                    "Download PDF with threads",
                    current,
                    file_name=f"threads_{name}",
                    mime="application/pdf",
                    key=f"threads_download_{name}_{page_num}",
                )
                _record_history("Comment threads", name, current)
            except PDFOpError as e:
                st.error(str(e))


def _render_stamps_tab(name: str, data: bytes, pw: str | None, n_pages: int) -> None:
    st.subheader("Stamp Library")
    stamp_options = ["APPROVED", "DRAFT", "CONFIDENTIAL", "REVIEWED", "FINAL", "VOID"]
    stamp_colors_display = {
        "APPROVED": "Green", "DRAFT": "Orange", "CONFIDENTIAL": "Red",
        "REVIEWED": "Blue", "FINAL": "Purple", "VOID": "Dark Red",
    }

    stamp_text = st.selectbox(
        "Stamp type",
        stamp_options,
        format_func=lambda s: f"{s} ({stamp_colors_display[s]})",
        key="stamp_type",
    )

    col1, col2 = st.columns(2)
    with col1:
        scope = st.radio("Apply to", ["All pages", "Specific pages"], key="stamp_scope")
    with col2:
        if scope == "Specific pages":
            stamp_pages_str = st.text_input("Pages (e.g. 1,3-5)", key="stamp_pages_input")
        else:
            stamp_pages_str = ""

    col3, col4 = st.columns(2)
    with col3:
        x_pct = st.slider("X position (%)", 0, 100, 50, key="stamp_x")
        y_pct = st.slider("Y position (%)", 0, 100, 30, key="stamp_y")
    with col4:
        font_size = st.slider("Font size", 12, 72, 36, key="stamp_font_size")
        opacity = st.slider("Opacity", 0.1, 1.0, 0.7, step=0.1, key="stamp_opacity")

    if st.button("Apply Stamp", key="stamp_apply", type="primary"):
        page_nums = None
        if scope == "Specific pages" and stamp_pages_str.strip():
            page_nums = []
            for part in stamp_pages_str.split(","):
                part = part.strip()
                if "-" in part:
                    lo, hi = part.split("-", 1)
                    page_nums.extend(range(int(lo), int(hi) + 1))
                else:
                    page_nums.append(int(part))

        try:
            result_bytes = add_stamp_annotation(
                data, stamp_text, page_nums=page_nums,
                x=x_pct, y=y_pct, font_size=font_size,
                opacity=opacity, password=pw,
            )
        except PDFOpError as e:
            st.error(str(e))
            return

        st.success(f"Applied '{stamp_text}' stamp.")
        st.download_button(
            "Download stamped PDF",
            result_bytes,
            file_name=f"stamped_{name}",
            mime="application/pdf",
            key="stamp_download",
        )
        _record_history("Stamp", name, result_bytes)


def _render_measure_tab(name: str, data: bytes, pw: str | None, n_pages: int) -> None:
    st.subheader("Measure Tool")
    st.caption("Draw lines on the canvas to measure distances. Results are calculated and can be burned into the PDF.")

    try:
        import streamlit_drawable_canvas
        st_canvas = streamlit_drawable_canvas.st_canvas
    except ImportError:
        st.error("Install `streamlit-drawable-canvas` to use the measure tool:\n\n`pip install streamlit-drawable-canvas>=0.9.3`")
        return

    page_num = st.number_input("Page", 1, n_pages, 1, key="measure_page")
    try:
        png_bytes, w_pts, h_pts = render_page_image(data, page_num, dpi=150, password=pw)
    except PDFOpError as e:
        st.error(str(e))
        return

    from PIL import Image
    bg_img = Image.open(io.BytesIO(png_bytes))
    img_w, img_h = bg_img.size

    canvas_w = 700
    scale = canvas_w / img_w
    canvas_h = int(img_h * scale)

    col1, col2 = st.columns([3, 1])
    with col2:
        scale_factor = st.number_input("Scale: 1 inch on page =", min_value=0.01, value=1.0, step=0.1, key="measure_scale")
        unit = st.selectbox("Unit", ["in", "cm", "mm", "ft", "m"], key="measure_unit")

    with col1:
        canvas_result = st_canvas(
            fill_color="rgba(0,0,0,0)",
            stroke_width=2,
            stroke_color="#CC0000",
            background_image=bg_img,
            height=canvas_h,
            width=canvas_w,
            drawing_mode="line",
            key=f"measure_canvas_{name}_{page_num}",
        )

    # Extract line endpoints and calculate distances
    import math
    measurements = []
    if canvas_result and canvas_result.json_data:
        objects = canvas_result.json_data.get("objects", [])
        # Scale factors from canvas pixels to PDF points
        sx = w_pts / canvas_w
        sy = h_pts / canvas_h

        for obj in objects:
            if obj.get("type") == "line":
                x1_c = obj.get("left", 0) + obj.get("x1", 0)
                y1_c = obj.get("top", 0) + obj.get("y1", 0)
                x2_c = obj.get("left", 0) + obj.get("x2", 0)
                y2_c = obj.get("top", 0) + obj.get("y2", 0)

                # Convert to PDF points
                x1_pt, y1_pt = x1_c * sx, y1_c * sy
                x2_pt, y2_pt = x2_c * sx, y2_c * sy

                pts_per_unit = 72.0 / scale_factor
                dist_pts = math.hypot(x2_pt - x1_pt, y2_pt - y1_pt)
                dist_real = dist_pts / pts_per_unit

                measurements.append({
                    "p1": (x1_pt, y1_pt),
                    "p2": (x2_pt, y2_pt),
                    "distance": dist_real,
                })

    if measurements:
        st.markdown("### Measurements")
        for i, m in enumerate(measurements, 1):
            st.write(f"**Line {i}:** {m['distance']:.2f} {unit}")
        total = sum(m["distance"] for m in measurements)
        st.write(f"**Total:** {total:.2f} {unit}")

        if st.button("Burn Measurements into PDF", key="measure_burn", type="primary"):
            try:
                all_points = []
                for m in measurements:
                    all_points.append(m["p1"])
                    all_points.append(m["p2"])
                # Burn each line separately
                current = data
                for m in measurements:
                    current = add_measurement(
                        current, page_num,
                        [m["p1"], m["p2"]],
                        scale_factor=scale_factor,
                        unit=unit, password=pw,
                    )
                st.success("Measurements burned into PDF.")
                st.download_button(
                    "Download measured PDF",
                    current,
                    file_name=f"measured_{name}",
                    mime="application/pdf",
                    key="measure_download",
                )
                _record_history("Measure", name, current)
            except PDFOpError as e:
                st.error(str(e))
    else:
        st.info("Draw lines on the canvas above to measure distances.")


def _render_export_tab(name: str, data: bytes, pw: str | None, n_pages: int) -> None:
    st.subheader("Export Annotated PDF")

    # Find pages with canvas annotations
    annotated_pages = []
    for pg in range(1, n_pages + 1):
        skey = f"annot_objects_{name}_{pg}"
        if skey in st.session_state and st.session_state[skey].get("objects"):
            annotated_pages.append(pg)

    if not annotated_pages:
        st.info("No drawing annotations to export. Use the **Draw & Shapes** tab to annotate pages first.")
        return

    st.write(f"Pages with drawings: **{', '.join(str(p) for p in annotated_pages)}**")

    if st.button("Apply All & Download", key="export_apply", type="primary"):
        current = data
        for pg in annotated_pages:
            skey = f"annot_objects_{name}_{pg}"
            info = st.session_state[skey]
            try:
                current = apply_canvas_annotations(
                    current, pg, info["objects"],
                    info["canvas_w"], info["canvas_h"],
                    password=pw,
                )
            except PDFOpError as e:
                st.error(f"Page {pg}: {e}")
                return

        st.success(f"Burned annotations on {len(annotated_pages)} page(s).")
        st.download_button(
            "Download annotated PDF",
            current,
            file_name=f"annotated_{name}",
            mime="application/pdf",
            key="export_download",
        )
        _record_history("Canvas annotations", name, current)


# ── Side-by-Side Viewer ───────────────────────────────────────────────────────

def render_side_by_side() -> None:
    st.header("Side-by-Side PDF View")
    pdf_map, pdf_names = _get_pdfs()

    if len(pdf_names) < 2:
        st.warning("Upload at least **2 PDFs** to use the side-by-side viewer.")
        st.stop()

    col_l, col_r = st.columns(2)
    with col_l:
        name_a = st.selectbox("Left PDF", pdf_names, index=0, key="sbs_left_pdf")
        pw_a = st.text_input("Password (left)", type="password", key="sbs_pw_left")
    with col_r:
        default_b = 1 if len(pdf_names) > 1 else 0
        name_b = st.selectbox("Right PDF", pdf_names, index=default_b, key="sbs_right_pdf")
        pw_b = st.text_input("Password (right)", type="password", key="sbs_pw_right")

    sync_scroll = st.checkbox("Sync scroll", value=True, key="sbs_sync")

    data_a = pdf_map[name_a]
    data_b = pdf_map[name_b]

    b64_a = base64.b64encode(data_a).decode()
    b64_b = base64.b64encode(data_b).decode()

    sync_js = "true" if sync_scroll else "false"

    html = f"""
<!DOCTYPE html>
<html>
<head>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: #1e1e2e; font-family: -apple-system, BlinkMacSystemFont, sans-serif; color: #cdd6f4; }}
#sbs-container {{
    display: flex; gap: 4px; height: 100vh;
}}
.viewer-panel {{
    flex: 1; display: flex; flex-direction: column; min-width: 0;
    border: 1px solid #45475a; border-radius: 6px; overflow: hidden;
}}
.panel-toolbar {{
    display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
    padding: 6px 10px; background: #313244; border-bottom: 1px solid #45475a;
    font-size: 13px;
}}
.panel-toolbar button {{
    background: #45475a; color: #cdd6f4; border: none; border-radius: 5px;
    padding: 4px 10px; cursor: pointer; font-size: 13px;
}}
.panel-toolbar button:hover {{ background: #585b70; }}
.panel-toolbar input {{
    background: #45475a; color: #cdd6f4; border: 1px solid #585b70; border-radius: 5px;
    padding: 3px 6px; width: 50px; text-align: center; font-size: 13px;
}}
.panel-toolbar span {{ font-size: 13px; }}
.panel-label {{
    font-weight: 600; font-size: 12px; color: #89b4fa;
    max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    margin-right: 6px;
}}
.pages-container {{
    flex: 1; display: flex; flex-direction: column; align-items: center;
    gap: 10px; padding: 12px; overflow-y: auto;
}}
.page-wrapper {{
    background: white; box-shadow: 0 2px 10px rgba(0,0,0,0.4);
}}
canvas {{ display: block; }}
.loading {{ text-align: center; padding: 30px; font-size: 16px; }}
</style>
</head>
<body>
<div id="sbs-container">
    <!-- LEFT PANEL -->
    <div class="viewer-panel">
        <div class="panel-toolbar">
            <span class="panel-label" title="{name_a}">{name_a}</span>
            <button id="prevL">&#9664;</button>
            <span>Pg </span><input id="pageL" type="number" min="1" value="1"/>
            <span id="countL">/ ?</span>
            <button id="nextL">&#9654;</button>
            <button id="zoomOutL">&minus;</button>
            <span id="zoomL">100%</span>
            <button id="zoomInL">+</button>
        </div>
        <div class="pages-container" id="containerL">
            <div class="loading">Loading…</div>
        </div>
    </div>
    <!-- RIGHT PANEL -->
    <div class="viewer-panel">
        <div class="panel-toolbar">
            <span class="panel-label" title="{name_b}">{name_b}</span>
            <button id="prevR">&#9664;</button>
            <span>Pg </span><input id="pageR" type="number" min="1" value="1"/>
            <span id="countR">/ ?</span>
            <button id="nextR">&#9654;</button>
            <button id="zoomOutR">&minus;</button>
            <span id="zoomR">100%</span>
            <button id="zoomInR">+</button>
        </div>
        <div class="pages-container" id="containerR">
            <div class="loading">Loading…</div>
        </div>
    </div>
</div>

<script type="module">
const PDFJS_CDN = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.4.168/pdf.min.mjs";
const WORKER_CDN = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.4.168/pdf.worker.min.mjs";
const {{ getDocument, GlobalWorkerOptions }} = await import(PDFJS_CDN);
GlobalWorkerOptions.workerSrc = WORKER_CDN;

const syncEnabled = {sync_js};

function decodeB64(b64) {{
    const raw = atob(b64);
    const arr = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) arr[i] = raw.charCodeAt(i);
    return arr;
}}

class PanelViewer {{
    constructor(side, b64) {{
        this.side = side;
        this.data = decodeB64(b64);
        this.pdf = null;
        this.scale = 1.0;
        this.rendered = {{}};
        this.container = document.getElementById("container" + side);
        this.pageInput = document.getElementById("page" + side);
        this.countEl = document.getElementById("count" + side);
        this.zoomEl = document.getElementById("zoom" + side);

        document.getElementById("prev" + side).addEventListener("click", () => this.goPrev());
        document.getElementById("next" + side).addEventListener("click", () => this.goNext());
        this.pageInput.addEventListener("change", () => {{
            const v = parseInt(this.pageInput.value) || 1;
            this.goToPage(Math.max(1, Math.min(v, this.pdf ? this.pdf.numPages : 1)));
        }});
        document.getElementById("zoomIn" + side).addEventListener("click", () => this.zoom(0.25));
        document.getElementById("zoomOut" + side).addEventListener("click", () => this.zoom(-0.25));
    }}

    async load() {{
        this.pdf = await getDocument({{ data: this.data.slice() }}).promise;
        this.countEl.textContent = "/ " + this.pdf.numPages;
        this.pageInput.max = this.pdf.numPages;
        this.container.querySelector(".loading")?.remove();
        await this.renderAll();
    }}

    async renderPage(num) {{
        const page = await this.pdf.getPage(num);
        const vp = page.getViewport({{ scale: this.scale * 1.5 }});
        if (this.rendered[num]) {{
            const canvas = this.rendered[num].querySelector("canvas");
            canvas.width = vp.width; canvas.height = vp.height;
            canvas.style.width = (vp.width / 1.5) + "px";
            canvas.style.height = (vp.height / 1.5) + "px";
            await page.render({{ canvasContext: canvas.getContext("2d"), viewport: vp }}).promise;
            return;
        }}
        const wrapper = document.createElement("div");
        wrapper.className = "page-wrapper";
        wrapper.id = "page-" + this.side + "-" + num;
        const canvas = document.createElement("canvas");
        canvas.width = vp.width; canvas.height = vp.height;
        canvas.style.width = (vp.width / 1.5) + "px";
        canvas.style.height = (vp.height / 1.5) + "px";
        wrapper.appendChild(canvas);
        this.container.appendChild(wrapper);
        this.rendered[num] = wrapper;
        await page.render({{ canvasContext: canvas.getContext("2d"), viewport: vp }}).promise;
    }}

    async renderAll() {{
        if (!this.pdf) return;
        for (let i = 1; i <= this.pdf.numPages; i++) await this.renderPage(i);
    }}

    goToPage(num) {{
        const el = document.getElementById("page-" + this.side + "-" + num);
        if (el) el.scrollIntoView({{ behavior: "smooth", block: "start" }});
        this.pageInput.value = num;
    }}

    goPrev() {{
        const cur = parseInt(this.pageInput.value) || 1;
        if (cur > 1) {{ this.pageInput.value = cur - 1; this.goToPage(cur - 1); }}
    }}

    goNext() {{
        const cur = parseInt(this.pageInput.value) || 1;
        if (this.pdf && cur < this.pdf.numPages) {{ this.pageInput.value = cur + 1; this.goToPage(cur + 1); }}
    }}

    async zoom(delta) {{
        this.scale = Math.max(0.25, Math.min(4.0, this.scale + delta));
        this.zoomEl.textContent = Math.round(this.scale * 100) + "%";
        await this.renderAll();
    }}
}}

const left = new PanelViewer("L", "{b64_a}");
const right = new PanelViewer("R", "{b64_b}");

await Promise.all([left.load(), right.load()]);

// Sync scroll
if (syncEnabled) {{
    let syncing = false;
    function syncScroll(source, target) {{
        if (syncing) return;
        syncing = true;
        const srcEl = source.container;
        const tgtEl = target.container;
        const ratio = srcEl.scrollTop / (srcEl.scrollHeight - srcEl.clientHeight || 1);
        tgtEl.scrollTop = ratio * (tgtEl.scrollHeight - tgtEl.clientHeight || 1);
        syncing = false;
    }}
    left.container.addEventListener("scroll", () => syncScroll(left, right));
    right.container.addEventListener("scroll", () => syncScroll(right, left));
}}
</script>
</body>
</html>
"""
    components.html(html, height=800, scrolling=False)
