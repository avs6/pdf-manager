# GhostPDF

**Your PDFs. Nobody's business.**

A **privacy-first, anonymous PDF tool** built with **Python + Streamlit**.
All processing happens **entirely on your machine or container** — nothing leaves your browser.

No cloud uploads. No tracking. No data collection. No vendor lock-in.

---

## Features

### Combine & Split
- Merge multiple PDFs (order-aware, drag-to-reorder)
- Interleave two PDFs (A1, B1, A2, B2…)
- Split per-page, by custom ranges, or by bookmarks
- Extract specific pages

### Page Tools
- Edit pages (rotate, delete, reorder with drag-and-drop)
- Crop / trim margins (per page or all pages)
- Resize to paper sizes (A4, Letter) with fit/scale options
- N-up layout (2-up, 4-up) and booklet imposition
- Insert pages from another PDF or blank pages
- Duplicate pages N times for print multiples
- Replace a page with one from another PDF or an image
- Add page numbers, headers, and footers
- Page size mix report with normalization
- Split by orientation (landscape vs portrait)
- Per-page quick actions from thumbnail grid

### Convert
- PDF to images (PNG/JPG) with DPI control + ZIP download
- Images to PDF (multi-image upload, ordering, page size)
- PDF to DOCX / PPTX and back
- DOCX to PDF / PPTX to PDF
- URL / webpage to PDF

### Content & Data
- Extract text (per page + full export as .txt/.md)
- Full-text search across uploaded PDFs (highlight matches)
- Table extraction to CSV/Excel (PyMuPDF find_tables)
- PDF to Markdown (structured conversion with headings/lists)
- Link extractor (all hyperlinks with page numbers)
- Barcode / QR code detection and decoding
- Redaction (true content removal, not just black boxes)

### Forms
- List and inspect AcroForm fields
- Fill form fields (manual or batch from CSV/Excel)
- Batch fill → ZIP of filled PDFs
- Flatten options (rasterize fields, keep vectors)

### View & Annotate
- In-app PDF viewer (render pages inline with zoom/pan)
- Annotation overlay (sticky notes, highlights, freehand drawings)
- Side-by-side view (compare two PDFs visually)

### Search & Review
- Diff / compare two PDFs (visual diff + changed text summary)
- Bookmark / outline viewer and editor
- Audit report (encryption, permissions, metadata, embedded files)

### Security
- Encrypt PDFs (user + owner passwords, permission control)
- Decrypt PDFs
- Sanitize (remove metadata, embedded files, JS actions)
- Watermark / text stamp (position, size, opacity, rotation)

### OCR
- Convert scanned PDFs into searchable PDFs
- Auto-detect missing text layer → suggest OCR
- Deskew / denoise / threshold pre-processing
- Output modes: searchable PDF, text + HOCR, JSON with bounding boxes
- Multi-language support (e.g. `eng`, `eng+hin`)
- DPI control for accuracy

### Automation & Files
- Batch operations on multiple PDFs at once
- Pipeline builder (queue operations: split → OCR → stamp → merge)
- Project workspace with session history
- Templates (saved operation presets)
- Operation history with undo
- Email result (send PDFs via SMTP as attachments)
- Cloud export (upload to Google Drive via service account)

### Optimize
- Best-effort PDF compression (remove garbage, deflate streams)

### Premium / Free Tier
- Core tools (merge, split, edit, extract, convert, search, watermark, viewer) are free
- Advanced tools are premium-gated behind authentication
- Ad-supported free tier with ads hidden for premium users

---

## Running with Docker (Recommended)

```bash
docker run --rm -p 8443:8443 abijith13/pdf-manager:latest
```

Open in browser:

```
http://localhost:8443
```

## Running Locally

### Requirements

- Python 3.11+ (3.13 supported)
- Tesseract OCR (for OCR features)

```bash
pip install -r requirements.txt
streamlit run app.py --server.port 8443
```

### OCR Setup

**Linux / Docker** — Tesseract is installed in the container.

**Windows** — Install Tesseract OCR and ensure `tesseract.exe` is on PATH, or configure its path inside `pdf_ops.py`.

### Environment Variables (Optional)

For email and cloud export features, add to your `.env` file:

```env
# SMTP (Email Result)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=

# Google Drive (Cloud Export)
GOOGLE_DRIVE_CREDENTIALS_JSON=
GOOGLE_DRIVE_FOLDER_ID=
```

---

## Privacy & Security

GhostPDF is built for people who take privacy seriously:

- **Zero server uploads** — all files stay on your machine
- **No accounts required** — use every core tool anonymously
- **No telemetry** — Streamlit usage stats disabled
- **No external APIs** — unless you explicitly configure email/cloud export
- **Memory-only processing** — files are never written to disk
- **Safe for confidential documents** — legal, medical, financial, personal

## Project Structure

```
.
├── app.py             # Streamlit UI + tool renderers
├── pdf_ops.py         # All PDF operations (backend)
├── viewer.py          # PDF viewer, annotate, side-by-side
├── auth.py            # Authentication & login
├── ads.py             # Ad rendering (free tier)
├── requirements.txt
├── Dockerfile
├── Roadmap.md
└── README.md
```

## Tech Stack

- **Streamlit** — UI framework
- **PyMuPDF (fitz)** — rendering, thumbnails, tables, optimization
- **pypdf** — structure edits, forms, encryption, bookmarks
- **Tesseract OCR** — searchable PDFs
- **Pillow** — image handling
- **pyzbar** — barcode / QR detection
- **python-pptx / python-docx** — Office conversions
- **Docker** — portable deployment

## Roadmap

See [Roadmap.md](Roadmap.md) for the full list of planned features including Acrobat-inspired additions like inline text editing, e-signatures, stamp library, Bates numbering, and more.
