# 📄 PDF Manager 

A **local-first, privacy-friendly PDF management tool** built with **Python + Streamlit**.  
It runs in your browser but processes files **entirely on your machine or container**.

No cloud uploads. No tracking. No vendor lock-in.

---

## ✨ Features

### 📁 Core PDF Operations
- Merge multiple PDFs (order-aware)
- Split PDFs (per-page or custom ranges)
- Extract specific pages
- Delete pages
- Reorder pages
- Rotate pages

### 🖼️ Visual Page Tools
- Page **thumbnails** (PyMuPDF)
- Checkbox-based **page selection**
- Extract / delete / reorder based on visual selection

### 🔍 OCR (Searchable PDFs)
- Convert scanned PDFs into **searchable PDFs**
- Powered by **Tesseract OCR**
- Multi-language support (e.g. `eng`, `eng+hin`)
- DPI control for accuracy

### 🧾 Forms
- List AcroForm fields
- Fill form fields programmatically
- Optional **flattening** (finalize documents)

### 🔐 Security
- Encrypt PDFs (user + owner passwords)
- Decrypt PDFs
- Preserve or remove permissions

### 🧾 Metadata
- View metadata
- Edit common fields (Title, Author, Subject, Keywords)

### 🖊️ Watermark & Stamps
- Overlay another PDF as watermark
- Add text stamps (position, size, opacity)

### 🧹 Optimize
- Best-effort PDF cleanup & compression
- Removes garbage objects and deflates streams
- (Linearization/Fast Web View not supported by PyMuPDF)

---

## 🚀 Running with Docker (Recommended)

```bash
docker run --rm -p 8443:8443 abijith13/pdf-manager:latest
```

#### Open in browser:

```text
http://localhost:8443
```

### Running Locally (Dev)
### Requirements

* Python 3.11+ (3.13 supported)
* Tesseract OCR (for OCR features)

```bash 
pip install -r requirements.txt
streamlit run app.py --server.port 8443
```


### 🔎 OCR Setup Notes

#### Linux / Docker
Tesseract is installed in the container.

#### Windows

Install Tesseract OCR and ensure tesseract.exe is on PATH,
or configure its path inside pdf_ops.py.

### 🔒 Privacy & Security

* Files are processed in-memory

* No external APIs

* No telemetry (Streamlit usage stats disabled)

* Safe for confidential documents

### 📦 Project Structure

```sh
.
├── app.py        # Streamlit UI
├── pdf_ops.py    # All PDF operations (backend)
├── requirements.txt
├── Dockerfile
└── README.md
```

### 🧠 Tech Stack

* Streamlit – UI
* PyMuPDF (fitz) – rendering, optimize, thumbnails
* pypdf – structure edits, forms, encryption
* Tesseract OCR – searchable PDFs
* Pillow – image handling
* Docker – portable deployment

### 🛠️ Roadmap Ideas

* Redaction (true content removal)
* PDF → Images / Images → PDF
* Batch operations & pipelines
* CSV-driven form filling
* Full-text search across PDFs
* Drag-and-drop page reordering

For Detailed Roadmap, refer to Roadmap.md file. 