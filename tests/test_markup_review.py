"""Unit tests for Markup & Review features: stamps, measurements, comment threads,
and strikethrough/underline text markup."""

from __future__ import annotations

import math
import io
import pytest
import fitz  # PyMuPDF

from pdf_ops import (
    PDFOpError,
    add_measurement,
    add_stamp_annotation,
    add_sticky_note,
    apply_text_markup,
    _STAMP_STYLES,
)


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def blank_pdf() -> bytes:
    """Create a minimal single-page PDF (letter size: 612x792 pts)."""
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def two_page_pdf() -> bytes:
    """Create a 2-page PDF."""
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    doc.new_page(width=612, height=792)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def text_pdf() -> bytes:
    """Create a single-page PDF with known text for markup tests."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    shape = page.new_shape()
    shape.insert_text((72, 100), "Hello World", fontsize=14)
    shape.insert_text((72, 140), "Test Document", fontsize=14)
    shape.commit()
    data = doc.tobytes()
    doc.close()
    return data


# ── Stamp annotation tests ──────────────────────────────────────────────────

class TestAddStampAnnotation:
    def test_returns_valid_pdf(self, blank_pdf: bytes):
        result = add_stamp_annotation(blank_pdf, "APPROVED")
        doc = fitz.open(stream=result, filetype="pdf")
        assert len(doc) == 1
        doc.close()

    def test_stamp_text_visible(self, blank_pdf: bytes):
        result = add_stamp_annotation(blank_pdf, "APPROVED")
        doc = fitz.open(stream=result, filetype="pdf")
        text = doc[0].get_text()
        assert "APPROVED" in text
        doc.close()

    def test_all_predefined_stamps(self, blank_pdf: bytes):
        for stamp_text in _STAMP_STYLES:
            result = add_stamp_annotation(blank_pdf, stamp_text)
            doc = fitz.open(stream=result, filetype="pdf")
            assert stamp_text in doc[0].get_text()
            doc.close()

    def test_custom_color(self, blank_pdf: bytes):
        result = add_stamp_annotation(blank_pdf, "CUSTOM", color=(0.1, 0.2, 0.3))
        doc = fitz.open(stream=result, filetype="pdf")
        assert "CUSTOM" in doc[0].get_text()
        doc.close()

    def test_specific_pages(self, two_page_pdf: bytes):
        result = add_stamp_annotation(two_page_pdf, "DRAFT", page_nums=[2])
        doc = fitz.open(stream=result, filetype="pdf")
        assert "DRAFT" not in doc[0].get_text()
        assert "DRAFT" in doc[1].get_text()
        doc.close()

    def test_all_pages_default(self, two_page_pdf: bytes):
        result = add_stamp_annotation(two_page_pdf, "FINAL")
        doc = fitz.open(stream=result, filetype="pdf")
        assert "FINAL" in doc[0].get_text()
        assert "FINAL" in doc[1].get_text()
        doc.close()

    def test_invalid_page_raises(self, blank_pdf: bytes):
        with pytest.raises(PDFOpError, match="out of range"):
            add_stamp_annotation(blank_pdf, "APPROVED", page_nums=[5])

    def test_page_zero_raises(self, blank_pdf: bytes):
        with pytest.raises(PDFOpError, match="out of range"):
            add_stamp_annotation(blank_pdf, "APPROVED", page_nums=[0])

    def test_position_params(self, blank_pdf: bytes):
        # Should not raise with edge positions
        result = add_stamp_annotation(blank_pdf, "APPROVED", x=10.0, y=90.0)
        assert len(result) > 0

    def test_font_size(self, blank_pdf: bytes):
        small = add_stamp_annotation(blank_pdf, "APPROVED", font_size=12)
        large = add_stamp_annotation(blank_pdf, "APPROVED", font_size=72)
        # Both should be valid PDFs; large stamp produces a bigger file
        assert len(small) > 0
        assert len(large) > 0

    def test_opacity_clamped(self, blank_pdf: bytes):
        # Values outside 0-1 should be clamped, not raise
        result = add_stamp_annotation(blank_pdf, "APPROVED", opacity=1.5)
        assert len(result) > 0
        result = add_stamp_annotation(blank_pdf, "APPROVED", opacity=-0.5)
        assert len(result) > 0

    def test_output_differs_from_input(self, blank_pdf: bytes):
        result = add_stamp_annotation(blank_pdf, "APPROVED")
        assert result != blank_pdf


# ── Measurement tests ────────────────────────────────────────────────────────

class TestAddMeasurement:
    def test_returns_valid_pdf(self, blank_pdf: bytes):
        points = [(100, 100), (200, 100)]
        result = add_measurement(blank_pdf, 1, points)
        doc = fitz.open(stream=result, filetype="pdf")
        assert len(doc) == 1
        doc.close()

    def test_horizontal_distance(self, blank_pdf: bytes):
        # 72 pts = 1 inch at scale_factor=1
        points = [(100, 100), (172, 100)]
        result = add_measurement(blank_pdf, 1, points, scale_factor=1.0, unit="in")
        doc = fitz.open(stream=result, filetype="pdf")
        text = doc[0].get_text()
        assert "1.00 in" in text
        doc.close()

    def test_vertical_distance(self, blank_pdf: bytes):
        points = [(100, 100), (100, 244)]  # 144 pts = 2 inches
        result = add_measurement(blank_pdf, 1, points, scale_factor=1.0, unit="in")
        doc = fitz.open(stream=result, filetype="pdf")
        text = doc[0].get_text()
        assert "2.00 in" in text
        doc.close()

    def test_diagonal_distance(self, blank_pdf: bytes):
        # 72pt horizontal, 72pt vertical → sqrt(72^2 + 72^2) ≈ 101.82 pts ≈ 1.41 in
        points = [(100, 100), (172, 172)]
        result = add_measurement(blank_pdf, 1, points, scale_factor=1.0, unit="in")
        doc = fitz.open(stream=result, filetype="pdf")
        text = doc[0].get_text()
        assert "1.41 in" in text
        doc.close()

    def test_scale_factor(self, blank_pdf: bytes):
        # 72 pts, but scale says 1 inch = 2 cm, so result = 2.00 cm
        points = [(100, 100), (172, 100)]
        result = add_measurement(blank_pdf, 1, points, scale_factor=2.0, unit="cm")
        doc = fitz.open(stream=result, filetype="pdf")
        text = doc[0].get_text()
        assert "2.00 cm" in text
        doc.close()

    def test_multipoint_perimeter(self, blank_pdf: bytes):
        # Triangle: 3 segments
        points = [(100, 100), (172, 100), (136, 172)]
        result = add_measurement(blank_pdf, 1, points, scale_factor=1.0, unit="in")
        doc = fitz.open(stream=result, filetype="pdf")
        text = doc[0].get_text()
        # Should have "Total:" and "Area:" labels
        assert "Total:" in text
        assert "Area:" in text
        doc.close()

    def test_area_calculation_square(self, blank_pdf: bytes):
        # 72x72 pt square = 1 sq inch at scale=1
        points = [(100, 100), (172, 100), (172, 172), (100, 172)]
        result = add_measurement(blank_pdf, 1, points, scale_factor=1.0, unit="in")
        doc = fitz.open(stream=result, filetype="pdf")
        text = doc[0].get_text()
        assert "1.00 in\u00b2" in text
        doc.close()

    def test_too_few_points_raises(self, blank_pdf: bytes):
        with pytest.raises(PDFOpError, match="at least 2 points"):
            add_measurement(blank_pdf, 1, [(100, 100)])

    def test_empty_points_raises(self, blank_pdf: bytes):
        with pytest.raises(PDFOpError, match="at least 2 points"):
            add_measurement(blank_pdf, 1, [])

    def test_invalid_page_raises(self, blank_pdf: bytes):
        with pytest.raises((PDFOpError, ValueError)):
            add_measurement(blank_pdf, 5, [(100, 100), (200, 200)])

    def test_page_zero_raises(self, blank_pdf: bytes):
        with pytest.raises((PDFOpError, ValueError)):
            add_measurement(blank_pdf, 0, [(100, 100), (200, 200)])

    def test_different_units(self, blank_pdf: bytes):
        points = [(100, 100), (172, 100)]
        for unit in ("in", "cm", "mm", "ft", "m"):
            result = add_measurement(blank_pdf, 1, points, unit=unit)
            doc = fitz.open(stream=result, filetype="pdf")
            assert unit in doc[0].get_text()
            doc.close()

    def test_output_differs_from_input(self, blank_pdf: bytes):
        result = add_measurement(blank_pdf, 1, [(100, 100), (200, 200)])
        assert result != blank_pdf


# ── Text markup (strikethrough / underline) tests ────────────────────────────

class TestApplyTextMarkup:
    def test_highlight(self, text_pdf: bytes):
        result, count = apply_text_markup(text_pdf, "Hello", "highlight")
        assert count >= 1
        assert len(result) > 0

    def test_underline(self, text_pdf: bytes):
        result, count = apply_text_markup(text_pdf, "Hello", "underline")
        assert count >= 1

    def test_strikethrough(self, text_pdf: bytes):
        result, count = apply_text_markup(text_pdf, "Hello", "strikethrough")
        assert count >= 1

    def test_no_match_returns_zero(self, text_pdf: bytes):
        result, count = apply_text_markup(text_pdf, "NONEXISTENT", "highlight")
        assert count == 0

    def test_custom_color(self, text_pdf: bytes):
        result, count = apply_text_markup(
            text_pdf, "Hello", "underline", color=(0.0, 1.0, 0.0)
        )
        assert count >= 1

    def test_specific_pages(self, text_pdf: bytes):
        result, count = apply_text_markup(text_pdf, "Hello", "highlight", pages=[1])
        assert count >= 1

    def test_invalid_markup_type_raises(self, text_pdf: bytes):
        with pytest.raises(PDFOpError, match="Unknown markup type"):
            apply_text_markup(text_pdf, "Hello", "bold")

    def test_empty_search_raises(self, text_pdf: bytes):
        with pytest.raises(PDFOpError, match="empty"):
            apply_text_markup(text_pdf, "   ", "highlight")

    def test_annotations_added(self, text_pdf: bytes):
        result, count = apply_text_markup(text_pdf, "Hello", "strikethrough")
        doc = fitz.open(stream=result, filetype="pdf")
        annots = list(doc[0].annots())
        assert len(annots) >= 1
        doc.close()

    def test_underline_annotation_type(self, text_pdf: bytes):
        result, _ = apply_text_markup(text_pdf, "Hello", "underline")
        doc = fitz.open(stream=result, filetype="pdf")
        annots = list(doc[0].annots())
        assert len(annots) >= 1
        doc.close()


# ── Sticky note / comment thread tests ───────────────────────────────────────

class TestStickyNoteAndComments:
    def test_add_sticky_note(self, blank_pdf: bytes):
        result = add_sticky_note(blank_pdf, 1, 100.0, 100.0, "Test note")
        doc = fitz.open(stream=result, filetype="pdf")
        annots = list(doc[0].annots())
        assert len(annots) == 1
        doc.close()

    def test_sticky_note_empty_text_raises(self, blank_pdf: bytes):
        with pytest.raises(PDFOpError, match="empty"):
            add_sticky_note(blank_pdf, 1, 100.0, 100.0, "   ")

    def test_sticky_note_invalid_page(self, blank_pdf: bytes):
        with pytest.raises((PDFOpError, ValueError)):
            add_sticky_note(blank_pdf, 5, 100.0, 100.0, "Note")

    def test_sticky_note_icon(self, blank_pdf: bytes):
        for icon in ("Note", "Comment", "Help", "Key"):
            result = add_sticky_note(blank_pdf, 1, 100.0, 100.0, "Test", icon=icon)
            assert len(result) > 0

    def test_sticky_note_color(self, blank_pdf: bytes):
        result = add_sticky_note(
            blank_pdf, 1, 100.0, 100.0, "Colored note",
            color=(1.0, 0.0, 0.0),
        )
        doc = fitz.open(stream=result, filetype="pdf")
        annots = list(doc[0].annots())
        assert len(annots) == 1
        doc.close()

    def test_multiple_notes_for_thread(self, blank_pdf: bytes):
        """Simulate comment thread export: multiple sticky notes on same page."""
        current = blank_pdf
        thread_text = "Main comment"
        reply_1 = "Main comment\n  Reply 1: I agree"
        reply_2 = "Main comment\n  Reply 1: I agree\n  Reply 2: Me too"

        current = add_sticky_note(current, 1, 100.0, 100.0, reply_2)
        doc = fitz.open(stream=current, filetype="pdf")
        annots = list(doc[0].annots())
        assert len(annots) == 1
        content = annots[0].info["content"]
        assert "Reply 1" in content
        assert "Reply 2" in content
        doc.close()

    def test_multiple_threads_on_page(self, blank_pdf: bytes):
        """Multiple comment threads → multiple sticky notes."""
        current = blank_pdf
        current = add_sticky_note(current, 1, 50.0, 50.0, "Thread 1")
        current = add_sticky_note(current, 1, 200.0, 200.0, "Thread 2")
        doc = fitz.open(stream=current, filetype="pdf")
        annots = list(doc[0].annots())
        assert len(annots) == 2
        texts = {a.info["content"] for a in annots}
        assert "Thread 1" in texts
        assert "Thread 2" in texts
        doc.close()


# ── Integration / round-trip tests ───────────────────────────────────────────

class TestIntegration:
    def test_stamp_then_measure(self, blank_pdf: bytes):
        """Apply stamp then measurement on same page."""
        stamped = add_stamp_annotation(blank_pdf, "APPROVED")
        measured = add_measurement(stamped, 1, [(100, 500), (300, 500)])
        doc = fitz.open(stream=measured, filetype="pdf")
        text = doc[0].get_text()
        assert "APPROVED" in text
        assert "Total:" in text
        doc.close()

    def test_stamp_then_sticky_note(self, blank_pdf: bytes):
        """Apply stamp then add a sticky note."""
        stamped = add_stamp_annotation(blank_pdf, "DRAFT")
        noted = add_sticky_note(stamped, 1, 50.0, 700.0, "Review needed")
        doc = fitz.open(stream=noted, filetype="pdf")
        assert "DRAFT" in doc[0].get_text()
        annots = list(doc[0].annots())
        assert any("Review needed" in a.info["content"] for a in annots)
        doc.close()

    def test_markup_then_stamp(self, text_pdf: bytes):
        """Apply text markup then stamp."""
        marked, count = apply_text_markup(text_pdf, "Hello", "underline")
        assert count >= 1
        stamped = add_stamp_annotation(marked, "REVIEWED")
        doc = fitz.open(stream=stamped, filetype="pdf")
        assert "REVIEWED" in doc[0].get_text()
        annots = list(doc[0].annots())
        assert len(annots) >= 1  # underline annotation(s) present
        doc.close()

    def test_all_features_combined(self, text_pdf: bytes):
        """Chain all markup & review features on one PDF."""
        # 1. Underline
        result, _ = apply_text_markup(text_pdf, "Hello", "underline")
        # 2. Stamp
        result = add_stamp_annotation(result, "CONFIDENTIAL")
        # 3. Measurement
        result = add_measurement(result, 1, [(50, 600), (200, 600)])
        # 4. Comment (sticky note)
        result = add_sticky_note(result, 1, 300.0, 300.0, "Check this section")

        doc = fitz.open(stream=result, filetype="pdf")
        text = doc[0].get_text()
        assert "CONFIDENTIAL" in text
        assert "Total:" in text
        annots = list(doc[0].annots())
        # Should have at least 2 annotations: underline + sticky note
        assert len(annots) >= 2
        doc.close()
