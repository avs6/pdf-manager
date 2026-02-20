## PDF Manager Roadmap
Here are high-value additions (grouped by "users actually want this"):

### Editing & layout

- [x] Crop / trim margins (per page / all pages)
- [x] Resize to paper sizes (A4/Letter) + fit/scale options
- [x] N-up / booklet (2-up, 4-up, booklet imposition)
- [x] Insert pages (from another PDF or blank pages)
- [x] Duplicate pages / interleave two PDFs (A1,B1,A2,B2…)
- [x] Add page numbers / headers / footers (templates, position, font)
- [x] Redaction (true redact: remove content, not just black box)

### Images & conversion

- [x] PDF → images (PNG/JPG) with DPI control + ZIP
- [x] Images → PDF (multi-image upload, order, page size)
- [x] Extract embedded images (original resolution)
- [x] Extract text (per page + full text export .txt/.md)

### Search & review

- [x] Full-text search across uploaded PDFs (highlight matches, jump to page)
- [x] Diff/compare two PDFs (visual diff + changed text summary)
- [x] Bookmark/outline viewer & editor (add/edit/remove bookmarks)

### Security & compliance

- [x] Remove passwords / permissions cleanly (if owner password)
- [x] Set permissions (print/copy/annotate allowed)
- [x] Sanitize (remove metadata, embedded files, JS actions)
- [ ] ~~Digital signatures (view signature validity; optionally sign)~~ — Skipped: requires external signing infrastructure (certificates, HSM)
- [x] Audit report (encryption status, permissions, metadata, page count, embedded files)

### Forms (next level)

- [x] Field mapping UI (search fields, group by page)
- [x] Batch fill from CSV/Excel → generate a ZIP of filled PDFs
- [x] Flatten options: rasterize only pages with fields; keep others vector

### OCR upgrades

- [x] Auto-detect "needs OCR" (no text layer → suggest OCR)
- [x] Deskew / denoise / threshold before OCR (better accuracy)
- [ ] Region OCR (select box on a page and OCR only that region) — Deferred: requires interactive canvas widget
- [x] OCR output modes: searchable PDF / text+HOCR / JSON with bbox

### Document management

- [x] Project workspace: save sessions, recent files, history of operations
- [x] Pipeline builder: queue ops (e.g., split → OCR → stamp → merge)
- [x] Batch operations on many PDFs at once
- [x] Templates: "company stamp", "page numbers", "metadata policy", etc.

### Reliability & UX

- [x] Operation history + undo (store intermediates in session)
- [x] Progress bars + cancellation for OCR / heavy ops
- [x] Drag-and-drop page reordering (grid + move handles)
- [x] Large-PDF mode (lazy thumbnail generation, paginate thumbnails)

### Integrations

- [x] Provide a webpage or URL, then convert that into PDF
- [ ] ~~Watch folder (drop PDFs into a directory → auto process)~~ — Skipped: requires background threads, not Streamlit-friendly
- [ ] ~~S3 / MinIO / NAS import/export~~ — Skipped: requires cloud SDK dependencies
- [x] Share link / download bundle (single ZIP with outputs + manifest)
