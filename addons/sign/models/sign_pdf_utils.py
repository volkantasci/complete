# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Clean-room PDF validation, AcroForm locking, ReportLab overlay stamping, and sealing."""

from __future__ import annotations

import base64
import io
import logging
import os
from datetime import UTC, datetime

from odoo.exceptions import ValidationError
from odoo.tools.pdf import NameObject, PdfFileReader, PdfFileWriter
from odoo.tools.pdf.incremental_pdf_merge import IncrementalPdfMerge
from odoo.tools.pdf.signature import PdfSigner
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas

_logger = logging.getLogger(__name__)

_FONT_REGISTERED = False
_UNICODE_FONT_NAME = "Helvetica"


def as_raw_bytes(val) -> bytes:
    """Coerce Odoo 20 BinaryValue / LocalBinaryFile / bytes / str into raw bytes."""
    if not val:
        return b""
    if isinstance(val, (bytes, bytearray)):
        return bytes(val)
    if hasattr(val, "content"):
        return bytes(val.content)
    if hasattr(val, "read"):
        return val.read()
    if isinstance(val, str):
        return val.encode("utf-8")
    return bytes(val)


def as_decoded_binary(val) -> bytes:
    """Decode an Odoo Binary field (base64 bytes/str or BinaryValue) to raw bytes."""
    raw = as_raw_bytes(val)
    if not raw:
        return b""
    if raw.startswith(b"%PDF-"):
        return raw
    try:
        return base64.b64decode(raw)
    except Exception:
        return raw


def _ensure_unicode_font() -> str:
    """Register a Unicode TrueType font if present on the host for multilingual PDF stamping."""
    global _FONT_REGISTERED, _UNICODE_FONT_NAME
    if _FONT_REGISTERED:
        return _UNICODE_FONT_NAME
    _FONT_REGISTERED = True
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                pdfmetrics.registerFont(TTFont("CompleteSignSans", path))
                _UNICODE_FONT_NAME = "CompleteSignSans"
                return _UNICODE_FONT_NAME
            except Exception:
                continue
    return _UNICODE_FONT_NAME


def read_and_validate_pdf(pdf_bytes: bytes) -> PdfFileReader:
    """Parse PDF bytes and reject encrypted or malformed files."""
    if not pdf_bytes:
        raise ValidationError("The uploaded file is empty and cannot be processed as a PDF.")
    try:
        reader = PdfFileReader(io.BytesIO(pdf_bytes), strict=False)
    except Exception as exc:
        raise ValidationError(
            "Unable to read this PDF document. Verify that the file is a valid, uncorrupted PDF."
        ) from exc
    if getattr(reader, "is_encrypted", False):
        raise ValidationError(
            "Encrypted or password-protected PDF files cannot be used for signature templates."
        )
    try:
        if len(reader.pages) < 1:
            raise ValidationError("The uploaded PDF contains zero pages.")
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError("Unable to inspect the pages of this PDF document.") from exc
    return reader


def count_pdf_pages(pdf_bytes: bytes) -> int:
    """Return page count of a PDF, or 0 if invalid."""
    if not pdf_bytes:
        return 0
    try:
        reader = PdfFileReader(io.BytesIO(pdf_bytes), strict=False)
        if getattr(reader, "is_encrypted", False):
            return 0
        return len(reader.pages)
    except Exception:
        return 0


def lock_pdf_acroform(pdf_bytes: bytes) -> bytes:
    """Validate PDF and lock existing non-signature AcroForm widgets read-only (R1).

    Skips rewriting if the PDF already holds a cryptographic ``/Sig`` field so prior
    digital signatures remain intact.
    """
    reader = read_and_validate_pdf(pdf_bytes)
    try:
        signer_probe = PdfSigner(pdf_bytes)
        if signer_probe.pdf_contains_signature():
            return pdf_bytes
    except Exception:
        pass

    fields = reader.get_fields() or {}
    if not fields:
        return pdf_bytes

    try:
        writer = PdfFileWriter()
        writer.clone_document_from_reader(reader)
        # Keep the source AcroForm dictionary (form-level flags such as displaying
        # filled values without an appearance stream) on the output document.
        _copy_root_acroform(reader, writer)
        for page in writer.pages:
            annots = page.get("/Annots")
            if not annots:
                continue
            for annot_ref in annots:
                annot = annot_ref.get_object()
                if annot.get("/Subtype") == "/Widget" and annot.get("/FT") != "/Sig":
                    ff = int(annot.get("/Ff", 0))
                    annot[NameObject("/Ff")] = type(annot.get("/Ff", 0))(ff | 1)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()
    except Exception:
        _logger.debug("AcroForm lock fallback: preserving original PDF bytes.", exc_info=True)
        return pdf_bytes


def _copy_root_acroform(reader, writer) -> None:
    """Clone the source AcroForm form dictionary onto the output document when present."""
    try:
        root = reader.trailer.get("/Root")
        root = root.get_object() if root is not None and hasattr(root, "get_object") else root
        if not root or "/AcroForm" not in root:
            return
        acroform = root["/AcroForm"]
        acroform = acroform.get_object() if hasattr(acroform, "get_object") else acroform
        if acroform is None:
            return
        # Newer pypdf versions write objects from another document by cloning them;
        # clone explicitly when the library exposes a clone helper.
        clone = getattr(acroform, "clone", None)
        if callable(clone):
            try:
                acroform = clone(writer)
            except Exception:
                pass
        writer._root_object["/AcroForm"] = acroform
    except Exception:
        _logger.debug("AcroForm root copy skipped.", exc_info=True)


def _page_geometry(page) -> tuple[float, float, float, float, int]:
    """Return (origin_x, origin_y, width, height, rotation) from CropBox/MediaBox."""
    box = page.cropbox if getattr(page, "cropbox", None) else page.mediabox
    llx = float(box.lower_left[0])
    lly = float(box.lower_left[1])
    urx = float(box.upper_right[0])
    ury = float(box.upper_right[1])
    rot = int(page.get("/Rotate", 0) or 0) % 360
    return llx, lly, max(1.0, urx - llx), max(1.0, ury - lly), rot


def _norm_to_pdf_rect(
    llx: float,
    lly: float,
    pw: float,
    ph: float,
    rot: int,
    pos_x: float,
    pos_y: float,
    width: float,
    height: float,
) -> tuple[float, float, float, float]:
    """Map normalized top-left (0..1) viewer coordinates into PDF page coordinates."""
    if rot in (90, 270):
        vis_w, vis_h = ph, pw
    else:
        vis_w, vis_h = pw, ph
    rx = llx + pos_x * vis_w
    rw = max(4.0, width * vis_w)
    rh = max(4.0, height * vis_h)
    ry = lly + vis_h - (pos_y + height) * vis_h
    return rx, ry, rw, rh


def _decode_image_rgba(data_uri_or_b64: str) -> Image.Image | None:
    """Decode base64/data-URI PNG/JPEG image to RGBA PIL Image."""
    if not data_uri_or_b64:
        return None
    raw = data_uri_or_b64
    if "," in raw and raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        img_bytes = base64.b64decode(raw)
        return Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    except Exception:
        return None


def _wrap_lines(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    """Simple word-wrapping helper for ReportLab text boxes."""
    lines: list[str] = []
    for paragraph in (text or "").splitlines() or [""]:
        words = paragraph.split(" ")
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip() if current else word
            if pdfmetrics.stringWidth(candidate, font_name, font_size) <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def _draw_text_aligned(
    canv: rl_canvas.Canvas,
    text: str,
    x: float,
    y: float,
    w: float,
    h: float,
    alignment: str,
    font_name: str,
    font_size: float,
    multiline: bool = False,
) -> None:
    canv.setFont(font_name, font_size)
    canv.setFillColor(colors.HexColor("#1a1d24"))
    pad = 2.0
    if not multiline:
        clean = " ".join((text or "").splitlines()).strip()
        avail = max(4.0, w - 2 * pad)
        while font_size > 5.5 and pdfmetrics.stringWidth(clean, font_name, font_size) > avail:
            font_size -= 0.5
        canv.setFont(font_name, font_size)
        baseline = y + max(1.0, (h - font_size) / 2.0) + font_size * 0.15
        if alignment == "center":
            canv.drawCentredString(x + w / 2.0, baseline, clean)
        elif alignment == "right":
            canv.drawRightString(x + w - pad, baseline, clean)
        else:
            canv.drawString(x + pad, baseline, clean)
        return

    lines = _wrap_lines(text, font_name, font_size, max(10.0, w - 2 * pad))
    leading = font_size * 1.2
    top_y = y + h - font_size - pad
    for idx, ln in enumerate(lines):
        ly = top_y - idx * leading
        if ly < y - 1.0:
            break
        if alignment == "center":
            canv.drawCentredString(x + w / 2.0, ly, ln)
        elif alignment == "right":
            canv.drawRightString(x + w - pad, ly, ln)
        else:
            canv.drawString(x + pad, ly, ln)


def _draw_signature_image(
    canv: rl_canvas.Canvas,
    b64_val: str,
    x: float,
    y: float,
    w: float,
    h: float,
    frame_hash: str = "",
) -> None:
    img = _decode_image_rgba(b64_val)
    if img is None:
        return
    if frame_hash:
        canv.saveState()
        canv.setStrokeColor(colors.HexColor("#17a2b8"))
        canv.setLineWidth(1.0)
        br = min(6.0, h * 0.2)
        path = canv.beginPath()
        path.moveTo(x + br + 4, y + h - 2)
        path.lineTo(x + 2, y + h - 2)
        path.lineTo(x + 2, y + 2)
        path.lineTo(x + br + 4, y + 2)
        canv.drawPath(path, stroke=1, fill=0)
        canv.setFillColor(colors.HexColor("#17a2b8"))
        canv.setFont("Helvetica", max(5.0, min(7.0, h * 0.14)))
        canv.drawString(x + br + 6, y + h - 6, "Signed electronically")
        canv.drawString(x + br + 6, y + 2, frame_hash[:12])
        canv.restoreState()

    iw, ih = img.size
    if iw <= 0 or ih <= 0:
        return
    pad_y = 6.0 if frame_hash else 1.5
    box_w = max(4.0, w - 6.0)
    box_h = max(4.0, h - 2 * pad_y)
    scale = min(box_w / iw, box_h / ih)
    dw, dh = iw * scale, ih * scale
    dx = x + (w - dw) / 2.0
    dy = y + (h - dh) / 2.0
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    canv.drawImage(ImageReader(buf), dx, dy, width=dw, height=dh, mask="auto")


def build_items_overlay_pdf(
    source_pdf_bytes: bytes,
    stamped_entries: list[dict],
) -> tuple[bytes, dict[int, list[tuple[float, float, float, float]]]]:
    """Build a transparent ReportLab PDF stamping all provided field values (R7).

    Returns ``(overlay_pdf_bytes, overlay_regions_by_page_idx)``.
    """
    reader = read_and_validate_pdf(source_pdf_bytes)
    font_name = _ensure_unicode_font()
    by_page: dict[int, list[dict]] = {}
    for entry in stamped_entries:
        pidx = max(0, int(entry.get("page", 1)) - 1)
        by_page.setdefault(pidx, []).append(entry)

    out_buf = io.BytesIO()
    canv = rl_canvas.Canvas(out_buf)
    regions: dict[int, list[tuple[float, float, float, float]]] = {}

    for pidx, page in enumerate(reader.pages):
        llx, lly, pw, ph, rot = _page_geometry(page)
        canv.setPageSize((llx + pw, lly + ph))
        entries = by_page.get(pidx, [])
        for ent in entries:
            val = ent.get("value")
            if val in (None, "", False):
                continue
            rx, ry, rw, rh = _norm_to_pdf_rect(
                llx,
                lly,
                pw,
                ph,
                rot,
                float(ent.get("posX", 0.0)),
                float(ent.get("posY", 0.0)),
                float(ent.get("width", 0.1)),
                float(ent.get("height", 0.03)),
            )
            itype = ent.get("item_type", "text")
            align = ent.get("alignment", "left")
            regions.setdefault(pidx, []).append((rx - 2, ry - 2, rx + rw + 2, ry + rh + 2))

            if itype in ("signature", "initial"):
                frame_val = ent.get("frame_value") or ""
                frame_hash = ent.get("frame_hash") or "" if ent.get("frame_has_hash") else ""
                _draw_signature_image(canv, frame_val or str(val), rx, ry, rw, rh, frame_hash)
            elif itype == "checkbox":
                if str(val).lower() in ("on", "true", "1", "yes"):
                    canv.saveState()
                    canv.setStrokeColor(colors.HexColor("#1a1d24"))
                    canv.setLineWidth(max(1.2, min(rw, rh) * 0.14))
                    canv.setLineCap(1)
                    canv.setLineJoin(1)
                    p = canv.beginPath()
                    p.moveTo(rx + rw * 0.18, ry + rh * 0.48)
                    p.lineTo(rx + rw * 0.42, ry + rh * 0.22)
                    p.lineTo(rx + rw * 0.84, ry + rh * 0.78)
                    canv.drawPath(p, stroke=1, fill=0)
                    canv.restoreState()
            elif itype == "radio":
                if str(val).lower() in ("on", "true", "1", "yes"):
                    canv.saveState()
                    cx = rx + rw / 2.0
                    cy = ry + rh / 2.0
                    rad = max(2.5, min(rw, rh) * 0.34)
                    canv.setStrokeColor(colors.HexColor("#1a1d24"))
                    canv.setFillColor(colors.HexColor("#1a1d24"))
                    canv.setLineWidth(1.0)
                    canv.circle(cx, cy, rad, stroke=1, fill=0)
                    canv.circle(cx, cy, rad * 0.55, stroke=0, fill=1)
                    canv.restoreState()
            elif itype == "strikethrough":
                if str(val).lower() in ("on", "true", "1", "yes"):
                    canv.saveState()
                    canv.setStrokeColor(colors.HexColor("#1a1d24"))
                    canv.setLineWidth(1.3)
                    mid_y = ry + rh / 2.0
                    canv.line(rx, mid_y, rx + rw, mid_y)
                    canv.restoreState()
            elif itype == "stamp":
                canv.saveState()
                canv.setStrokeColor(colors.HexColor("#1f3a6d"))
                canv.setLineWidth(1.2)
                canv.roundRect(rx, ry, rw, rh, 2.5, stroke=1, fill=0)
                fsize = max(6.0, min(10.0, rh * 0.22))
                _draw_text_aligned(
                    canv, str(val), rx + 3, ry + 2, rw - 6, rh - 4, align, font_name, fsize, True
                )
                canv.restoreState()
            elif itype == "textarea":
                fsize = max(7.0, min(11.0, rh * 0.26))
                _draw_text_aligned(canv, str(val), rx, ry, rw, rh, align, font_name, fsize, True)
            else:
                fsize = max(7.0, min(12.0, rh * 0.65))
                _draw_text_aligned(canv, str(val), rx, ry, rw, rh, align, font_name, fsize, False)
        canv.showPage()
    canv.save()
    return out_buf.getvalue(), regions


def build_hash_overlay_pdf(
    source_pdf_bytes: bytes, log_hash: str
) -> tuple[bytes, dict[int, list[tuple[float, float, float, float]]]]:
    """Render top-margin SHA-256 certificate key overlay on every page (R7)."""
    reader = read_and_validate_pdf(source_pdf_bytes)
    out_buf = io.BytesIO()
    canv = rl_canvas.Canvas(out_buf)
    regions: dict[int, list[tuple[float, float, float, float]]] = {}
    label = f"Document Integrity Key: {log_hash}"
    for pidx, page in enumerate(reader.pages):
        llx, lly, pw, ph, _rot = _page_geometry(page)
        canv.setPageSize((llx + pw, lly + ph))
        canv.setFont("Helvetica", 6.5)
        canv.setFillColor(colors.HexColor("#6c757d"))
        y_top = lly + ph - 11.0
        canv.drawString(llx + 14.0, y_top, label)
        regions[pidx] = [(llx + 10.0, y_top - 4.0, llx + pw - 10.0, lly + ph)]
        canv.showPage()
    canv.save()
    return out_buf.getvalue(), regions


def build_cert_seal_overlay_pdf(company, signing_dt: datetime | None = None) -> bytes:
    """Build a compact visual appearance PDF for Community's PdfSigner cryptographic seal."""
    buf = io.BytesIO()
    w, h = 190.0, 44.0
    canv = rl_canvas.Canvas(buf, pagesize=(w, h))
    canv.setStrokeColor(colors.HexColor("#198754"))
    canv.setFillColor(colors.HexColor("#f4fbf7"))
    canv.setLineWidth(1.0)
    canv.roundRect(1, 1, w - 2, h - 2, 4, stroke=1, fill=1)
    cert = company.signing_certificate_id if company else False
    cn = (cert and cert.subject_common_name) or (company and company.name) or "Digital Seal"
    ts = (signing_dt or datetime.now(UTC)).strftime("%Y-%m-%d %H:%M UTC")
    canv.setFillColor(colors.HexColor("#198754"))
    canv.setFont("Helvetica-Bold", 7.5)
    canv.drawString(8, h - 13, "Digitally Sealed")
    canv.setFillColor(colors.HexColor("#212529"))
    canv.setFont("Helvetica", 6.5)
    canv.drawString(8, h - 24, cn[:36])
    canv.setFillColor(colors.HexColor("#6c757d"))
    canv.drawString(8, 8, ts)
    canv.showPage()
    canv.save()
    return buf.getvalue()


def merge_overlay_incremental(
    base_pdf: bytes,
    overlay_pdf: bytes,
    regions: dict[int, list[tuple[float, float, float, float]]],
    title: str = "Complete Sign",
) -> bytes:
    """Merge ReportLab overlay onto base PDF via Community's IncrementalPdfMerge (R7)."""
    if not regions:
        return base_pdf
    try:
        merger = IncrementalPdfMerge(base_pdf)
        merger.normalize_pages_annotations_to_indirect()
        merger.merge_pdf_regions_as_annotations(
            PdfFileReader(io.BytesIO(overlay_pdf), strict=False),
            regions,
            annotations_title=title,
        )
        return merger.get_output_stream_value()
    except Exception:
        _logger.warning("IncrementalPdfMerge fallback to pypdf page merge.", exc_info=True)
        base_reader = PdfFileReader(io.BytesIO(base_pdf), strict=False)
        ov_reader = PdfFileReader(io.BytesIO(overlay_pdf), strict=False)
        writer = PdfFileWriter()
        for idx, page in enumerate(base_reader.pages):
            if idx in regions and idx < len(ov_reader.pages):
                page.merge_page(ov_reader.pages[idx])
            writer.add_page(page)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()


def apply_company_cryptographic_seal(pdf_bytes: bytes, company) -> bytes:
    """Apply PAdES cryptographic seal with Community's PdfSigner if company certificate is valid."""
    cert = (
        company.signing_certificate_id
        if company and "signing_certificate_id" in company._fields
        else False
    )
    if not (cert and cert.is_valid and cert.pem_certificate and cert.private_key_id):
        return pdf_bytes
    try:
        seal_pdf = build_cert_seal_overlay_pdf(company)
        signer = PdfSigner(pdf_bytes, company=company)
        signed = signer.sign_pdf(
            sig_overlay_pdf=PdfFileReader(io.BytesIO(seal_pdf), strict=False),
        )
        return signed or pdf_bytes
    except Exception:
        _logger.warning("Cryptographic PDF seal skipped due to signer error.", exc_info=True)
        return pdf_bytes


def generate_sample_contract_pdf(title: str = "Service Agreement Sample") -> bytes:
    """Create a clean 1-page sample PDF for onboarding / Try our sample document."""
    buf = io.BytesIO()
    canv = rl_canvas.Canvas(buf, pagesize=letter)
    w, h = letter
    canv.setFont("Helvetica-Bold", 18)
    canv.drawCentredString(w / 2.0, h - 72, title)
    canv.setFont("Helvetica", 11)
    y = h - 125
    paragraphs = [
        "This sample electronic signature agreement demonstrates interactive document signing.",
        "1. Review the terms and complete the highlighted participant fields below.",
        "2. Confirm your name, contact details, and execution date.",
        "3. Apply your electronic signature to finalize the sealed document and audit certificate.",
    ]
    for para in paragraphs:
        canv.drawString(64, y, para)
        y -= 28
    canv.setFont("Helvetica-Bold", 11)
    canv.drawString(64, h - 290, "Participant Name:")
    canv.line(175, h - 292, 370, h - 292)
    canv.drawString(390, h - 290, "Date:")
    canv.line(430, h - 292, 540, h - 292)
    canv.drawString(64, h - 355, "Signature:")
    canv.rect(64, h - 430, 220, 62, stroke=1, fill=0)
    canv.showPage()
    canv.save()
    return buf.getvalue()
