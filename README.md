# GhostPDF

![GhostPDF hero](assets/readme/hero-banner.png)

GhostPDF is a local-first PDF workstation built with Python and Streamlit. It packages page editing, OCR, redaction, review tooling, forms, conversion, and lightweight automation into a single self-hostable app.

The repo name is `pdf-manager`; the product surfaced in the UI is `GhostPDF`.

## Why this project

Most PDF tools are either:

- thin single-purpose utilities
- cloud products that require uploads
- desktop apps that are hard to customize or self-host

GhostPDF takes a different approach: one app, many document workflows, and a codebase you can run locally, containerize, and extend.

## What ships today

![Feature overview](assets/readme/feature-grid.png)

GhostPDF currently exposes `57` Streamlit render views across these areas:

- document operations: merge, interleave, split, extract, reorder, rotate, crop, resize, reverse, duplicate, replace, booklet, and n-up layout
- content workflows: OCR, text extraction, search, redaction, metadata editing, PDF to Markdown, table extraction, barcode detection, image extraction, and link extraction
- review tools: diff/compare, audit reports, bookmarks, viewer, annotations, sticky notes, stamps, markup, measurements, and side-by-side inspection
- forms and security: form inspection/fill, flattening, encryption, decryption, sanitize, watermarking, headers/footers, and page numbering
- automation and delivery: batch operations, pipeline builder, workspace history, email delivery, and Google Drive export

## Product Snapshot

![Dockerized app sidebar](assets/readme/docker-home-sidebar.png)

The UI is organized around a left-hand tool rail and a workspace model. Files are uploaded or converted into the active session, then reused across operations.

## Stack

- `Streamlit` for the application shell and tool UI
- `PyMuPDF` for rendering, OCR prep, search, tables, and many page-level operations
- `pypdf` for structural PDF edits, forms, and encryption
- `Pillow` for image handling
- `pytesseract` for OCR
- `pyzbar` for barcode and QR detection
- `python-docx` and `python-pptx` for Office conversions
- `SQLite` for optional local admin analytics

## Run with Docker

```bash
docker build -t ghostpdf .
docker run --rm -p 8443:8443 ghostpdf
```

Open [http://localhost:8443](http://localhost:8443).

Notes:

- the container includes `tesseract-ocr`, English OCR data, and `libzbar0`
- Streamlit usage stats are disabled in the container
- local analytics are disabled by default in the container

## Run locally

Requirements:

- Python `3.12+`
- Tesseract OCR installed and available on `PATH` if you want OCR outside Docker

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py --server.port 8443
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py --server.port 8443
```

## Configuration

The app works without extra configuration for the core local PDF flows. The environment variables below are only needed for optional features.

### Auth and premium gating

```env
APP_URL=http://localhost:8443
FIREBASE_API_KEY=
FIREBASE_AUTH_DOMAIN=
FIREBASE_PROJECT_ID=
ADMIN_USERNAME=
ADMIN_PASSWORD=
```

### Email delivery

```env
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
```

### Google Drive export

```env
GOOGLE_DRIVE_CREDENTIALS_JSON=
GOOGLE_DRIVE_FOLDER_ID=
```

### Ads

```env
ADSENSE_PUBLISHER_ID=
AD_SLOT_HOME_BANNER=
AD_SLOT_TOOL_TOP=
AD_SLOT_SIDEBAR=
AD_SLOT_RESULT=
```

### Optional local analytics

Analytics are now opt-in.

```env
GHOSTPDF_ENABLE_ANALYTICS=1
```

When enabled, GhostPDF stores usage events in a local SQLite database and exposes an admin dashboard inside the app.

## Privacy and deployment model

GhostPDF is best understood as a self-hosted, local-first app rather than a pure offline binary.

By default:

- Streamlit usage telemetry is disabled
- app analytics are disabled unless `GHOSTPDF_ENABLE_ANALYTICS=1`
- document processing happens inside your running app session or container

Optional features can introduce network calls if you configure them:

- Firebase authentication
- SMTP delivery
- Google Drive export
- ads
- IP geolocation inside the analytics module, but only when analytics are explicitly enabled

## Project layout

```text
app.py          Streamlit application shell and tool routing
pdf_ops.py      Core PDF operations
viewer.py       Viewer, annotations, markup, notes, and compare surfaces
auth.py         Firebase and admin authentication flows
analytics.py    Optional local analytics and dashboard
ads.py          Ad rendering hooks for the free tier
assets/         UI CSS, JS, and README images
tests/          Feature-focused tests for review tooling
```

## Development notes

- the current UI branding is `GhostPDF`
- the package metadata version is aligned to `0.6.0`
- the repo is now licensed under `Apache-2.0`

## License

This project is licensed under [Apache-2.0](LICENSE).
