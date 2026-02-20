## PDF Manager Roadmap
Here are high-value additions (grouped by “users actually want this”):

### Editing & layout

* Crop / trim margins (per page / all pages)

* Resize to paper sizes (A4/Letter) + fit/scale options

* N-up / booklet (2-up, 4-up, booklet imposition)

* Insert pages (from another PDF or blank pages)

* Duplicate pages / interleave two PDFs (A1,B1,A2,B2…)

* Add page numbers / headers / footers (templates, position, font)

* Redaction (true redact: remove content, not just black box)

### Images & conversion

* PDF → images (PNG/JPG) with DPI control + ZIP

* Images → PDF (multi-image upload, order, page size)

* Extract embedded images (original resolution)

* Extract text (per page + full text export .txt/.md)

### Search & review

* Full-text search across uploaded PDFs (highlight matches, jump to page)

* Diff/compare two PDFs (visual diff + changed text summary)

* Bookmark/outline viewer & editor (add/edit/remove bookmarks)

### Security & compliance

* Remove passwords / permissions cleanly (if owner password)

* Set permissions (print/copy/annotate allowed)

* Sanitize (remove metadata, embedded files, JS actions)

* Digital signatures (view signature validity; optionally sign)

* Audit report (encryption status, permissions, metadata, page count, embedded files)

### Forms (next level)

* Field mapping UI (search fields, group by page)

* Batch fill from CSV/Excel → generate a ZIP of filled PDFs

* Flatten options: rasterize only pages with fields; keep others vector

### OCR upgrades

* Auto-detect “needs OCR” (no text layer → suggest OCR)

* Deskew / denoise / threshold before OCR (better accuracy)

* Region OCR (select box on a page and OCR only that region)

* OCR output modes: searchable PDF / text+HOCR / JSON with bbox

### Document management

* Project workspace: save sessions, recent files, history of operations

* Pipeline builder: queue ops (e.g., split → OCR → stamp → merge)

* Batch operations on many PDFs at once

* Templates: “company stamp”, “page numbers”, “metadata policy”, etc.

### Reliability & UX

* Operation history + undo (store intermediates in session)

* Progress bars + cancellation for OCR / heavy ops

* Drag-and-drop page reordering (grid + move handles)

* Large-PDF mode (lazy thumbnail generation, paginate thumbnails)

###Integrations

* Provide a webpage or URL, then convert that into PDF. 

* Watch folder (drop PDFs into a directory → auto process)

* S3 / MinIO / NAS import/export

* Share link / download bundle (single ZIP with outputs + manifest)