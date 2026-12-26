# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import json
import logging
import re
from datetime import UTC
from urllib.parse import quote
from zoneinfo import ZoneInfo

from lxml import etree
from odoo import api, fields, models, modules
from odoo.addons.account_edi_ubl_cii.models.account_edi_xml_ubl_20 import UBL_NAMESPACES
from odoo.addons.l10n_tr_nilvera.lib.nilvera_client import _get_nilvera_client as open_nilvera
from odoo.exceptions import UserError
from odoo.tools import float_compare

from .quality_extensions import TR_ISO_CODE, UNIT_COUNT_CODE

_logger = logging.getLogger(__name__)
ISTANBUL_ZONE = ZoneInfo("Europe/Istanbul")
SERIE_PATTERN = re.compile(r"^[A-Za-z]{3}$")

RESPONSE_STATE_CHOICES = [
    ("not_sent", "Not sent"),
    ("sent", "Response Sent"),
    ("unknown", "Response Unknown"),
    ("waiting", "Response Waiting"),
    ("error", "Response Error"),
    ("accepted", "Response Accepted"),
    ("accepted_automatically", "Response Accepted Automatically"),
    ("rejected", "Response Rejected"),
]
RESEND_STATES = frozenset({"not_sent", "unknown", "error", "waiting"})
SETTLED_STATES = frozenset({"accepted", "accepted_automatically", "rejected"})
POLL_INCOMING_STATES = ("sent", "waiting", "unknown", "error")
ANSWER_CODE_MAP = {
    "unknown": "unknown",
    "waitingForApproval": "waiting",
    "acceptAll": "accepted",
    "documentAnsweredAutomatically": "accepted_automatically",
    "rejectAll": "rejected",
}
FORMAT_META = {
    "json": (
        "l10n_tr_nilvera_response_json_file",
        "l10n_tr_nilvera_response_json_id",
        "application/json",
    ),
    "xml": (
        "l10n_tr_nilvera_response_xml_file",
        "l10n_tr_nilvera_response_xml_id",
        "application/xml",
    ),
    "pdf": (
        "l10n_tr_nilvera_response_pdf_file",
        "l10n_tr_nilvera_response_pdf_id",
        "application/pdf",
    ),
}
SEND_ANSWER_PATH = "/edespatch/Purchase/SendAnswer"
ANSWER_SERIES_PATH = "/edespatch/AnswerSeries"
MISSING_SERIES_CODE = "3009"


def _to_istanbul_dt(naive_or_aware):
    aware = (
        naive_or_aware.replace(tzinfo=UTC)
        if naive_or_aware.tzinfo is None
        else naive_or_aware.astimezone(UTC)
    )
    return aware.astimezone(ISTANBUL_ZONE)


def _decode_document_bytes(doc_format, raw_response):
    if isinstance(raw_response, (bytes, bytearray)):
        return bytes(raw_response)
    if isinstance(raw_response, str):
        return (
            base64.b64decode(raw_response)
            if doc_format == "pdf"
            else raw_response.encode("utf-8")
        )
    return None


def _extract_answer_code(status_payload):
    if not isinstance(status_payload, dict):
        return None
    if "Answer" in status_payload:
        answer_obj = status_payload.get("Answer")
        if not isinstance(answer_obj, dict) or not answer_obj:
            return None
        return answer_obj.get("AnswerCode") or answer_obj.get("Code")
    return status_payload.get("AnswerCode")


def _safe_filename_stem(raw_name):
    return (raw_name or "picking").replace("/", "_")


def _parse_xml_document(raw_document):
    if raw_document is None:
        return None
    if isinstance(raw_document, (bytes, bytearray)):
        payload = bytes(raw_document)
    elif isinstance(raw_document, str):
        payload = raw_document.encode("utf-8")
    else:
        try:
            payload = bytes(raw_document)
        except (TypeError, ValueError):
            return None
    if not payload.strip():
        return None
    try:
        return etree.fromstring(payload)
    except etree.XMLSyntaxError:
        _logger.warning("Could not parse Nilvera e-Dispatch XML document.")
        return None


def _xml_number(node, path):
    found = node.find(path, namespaces=UBL_NAMESPACES)
    if found is None or found.text is None:
        return None
    try:
        return float(found.text.strip())
    except ValueError:
        return None


def _xml_text(node, path):
    found = node.find(path, namespaces=UBL_NAMESPACES)
    return (found.text or "").strip() if found is not None else ""


def _xml_unit_code(node, path):
    found = node.find(path, namespaces=UBL_NAMESPACES)
    return (found.get("unitCode") or "").strip() if found is not None else ""


class TrEdispatchResponsePicking(models.Model):
    _inherit = "stock.picking"

    l10n_tr_nilvera_response_status = fields.Selection(RESPONSE_STATE_CHOICES,
        "Nilvera Response Status", copy=False, default="not_sent", readonly=True,
    )
    l10n_tr_nilvera_response_json_file = fields.Binary("e-Dispatch Response JSON File",
        attachment=True, copy=False,
    )
    l10n_tr_nilvera_response_json_id = fields.Many2one("ir.attachment",
        "e-Dispatch Response JSON", compute="_compute_tr_resp_json_id", store=True,
    )
    l10n_tr_nilvera_response_xml_file = fields.Binary("e-Dispatch Response XML File",
        attachment=True, copy=False,
    )
    l10n_tr_nilvera_response_xml_id = fields.Many2one("ir.attachment",
        "e-Dispatch Response XML", compute="_compute_tr_resp_xml_id", store=True,
    )
    l10n_tr_nilvera_response_pdf_file = fields.Binary("e-Dispatch Response PDF File",
        attachment=True, copy=False,
    )
    l10n_tr_nilvera_response_pdf_id = fields.Many2one("ir.attachment",
        "e-Dispatch Response PDF", compute="_compute_tr_resp_pdf_id", store=True,
    )
    l10n_tr_nilvera_response_serial = fields.Char("e-Response Number", copy=False, readonly=True)
    l10n_tr_nilvera_response_ready = fields.Boolean(
        "Dispatch Response Ready", compute="_compute_l10n_tr_nilvera_response_ready"
    )

    @api.depends("l10n_tr_nilvera_response_json_file")
    def _compute_tr_resp_json_id(self):
        self._compute_linked_attachment_id(
            "l10n_tr_nilvera_response_json_id", "l10n_tr_nilvera_response_json_file"
        )

    @api.depends("l10n_tr_nilvera_response_xml_file")
    def _compute_tr_resp_xml_id(self):
        self._compute_linked_attachment_id(
            "l10n_tr_nilvera_response_xml_id", "l10n_tr_nilvera_response_xml_file"
        )

    @api.depends("l10n_tr_nilvera_response_pdf_file")
    def _compute_tr_resp_pdf_id(self):
        self._compute_linked_attachment_id(
            "l10n_tr_nilvera_response_pdf_id", "l10n_tr_nilvera_response_pdf_file"
        )

    @api.depends(
        "country_code",
        "picking_type_code",
        "l10n_tr_nilvera_uuid",
        "l10n_tr_nilvera_edispatch_xml_id",
        "l10n_tr_nilvera_response_status",
        "quality_check_ids.quality_state",
        "quality_check_ids.test_type",
    )
    def _compute_l10n_tr_nilvera_response_ready(self) -> None:
        for pick in self:
            unit_checks = pick.quality_check_ids.filtered(lambda c: c.test_type == UNIT_COUNT_CODE)
            pick.l10n_tr_nilvera_response_ready = bool(
                pick.country_code == TR_ISO_CODE
                and pick.picking_type_code == "incoming"
                and pick.l10n_tr_nilvera_uuid
                and pick.l10n_tr_nilvera_edispatch_xml_id
                and pick.l10n_tr_nilvera_response_status in RESEND_STATES
                and unit_checks
                and all(c.quality_state in ("pass", "fail") for c in unit_checks)
            )

    def _l10n_tr_get_response_check(self) -> models.Model:
        pick = self.ensure_one() or self
        matches = pick.quality_check_ids.filtered(lambda c: c.test_type == UNIT_COUNT_CODE)
        return matches[-1] if matches else matches

    def _l10n_tr_get_response_serial_number(self, check=None):
        pick = self.ensure_one() or self
        if pick.l10n_tr_nilvera_response_serial:
            return pick.l10n_tr_nilvera_response_serial
        seq = (
            pick.env["ir.sequence"]
            .sudo()
            .search(
                [
                    ("code", "=", "quality.point"),
                    "|",
                    ("company_id", "=", pick.company_id.id),
                    ("company_id", "=", False),
                ],
                order="company_id, id",
                limit=1,
            )
        )
        prefix = (seq.prefix or "").strip() if seq else ""
        if not SERIE_PATTERN.match(prefix):
            raise UserError(
                pick.env._(
                    "Set a strictly 3-letter alphabetic prefix on the Quality Control Point "
                    "sequence before generating a GİB e-Dispatch response serial."
                )
            )
        target_check = check or pick._l10n_tr_get_response_check()
        local_dt = _to_istanbul_dt(pick.scheduled_date or fields.Datetime.now())
        extracted = "".join(re.findall(r"\d+", target_check.name or "")) if target_check else ""
        fallback_num = str(target_check.id if target_check else pick.id)
        padded = (extracted or fallback_num)[-9:].zfill(9)
        serial = f"{prefix.upper()}{local_dt.year:04d}{padded}"
        pick.l10n_tr_nilvera_response_serial = serial
        return serial

    def _l10n_tr_get_dispatch_response_values(self) -> dict:
        pick = self.ensure_one() or self
        chk = pick._l10n_tr_get_response_check()
        serial = pick._l10n_tr_get_response_serial_number(chk)
        local_dt = _to_istanbul_dt(pick.scheduled_date or fields.Datetime.now())
        notes = [
            ln.rejection_reason.strip()
            for ln in chk.l10n_tr_response_line_ids
            if (ln.rejection_reason or "").strip()
        ]
        body = {
            "DeliveryDateTime": local_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "DespatchUUID": pick.l10n_tr_nilvera_uuid,
            "Notes": notes,
            "Serie": serial,
        }
        if chk and chk._l10n_tr_is_full_acceptance():
            body["AcceptAll"] = True
        elif chk:
            body["DespatchAnswerLines"] = chk._l10n_tr_get_response_payload()
        return body

    def _l10n_tr_prepare_response_attachment_vals(self, doc_format, raw_bytes):
        pick = self.ensure_one() or self
        bin_field, _id_field, mime = FORMAT_META[doc_format]
        filename = f"{_safe_filename_stem(pick.name)}_e_Dispatch_Response.{doc_format}"
        return {
            "mimetype": mime,
            "name": filename,
            "raw": raw_bytes,
            "res_field": bin_field,
            "res_id": pick.id,
            "res_model": pick._name,
            "type": "binary",
        }

    def _store_tr_response_doc(self, doc_format, raw_bytes):
        pick = self.ensure_one() or self
        bin_field, id_field, _mime = FORMAT_META[doc_format]
        att_env = pick.env["ir.attachment"].sudo()
        att_env.search(
            [
                ("res_model", "=", pick._name),
                ("res_id", "=", pick.id),
                ("res_field", "=", bin_field),
            ]
        ).unlink()
        att = att_env.create(pick._l10n_tr_prepare_response_attachment_vals(doc_format, raw_bytes))
        pick.write({id_field: att.id})
        pick.invalidate_recordset(fnames=[bin_field, id_field])
        return att

    def _l10n_tr_attach_response_payload(self, payload):
        encoded = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        return self._store_tr_response_doc("json", encoded)

    def _l10n_tr_nilvera_get_errors_from_response(self, response):
        try:
            parsed = response.json()
        except ValueError:
            raw_txt = (getattr(response, "text", "") or "").strip()
            return raw_txt, []
        if isinstance(parsed, str):
            return parsed.strip(), []
        if not isinstance(parsed, dict):
            return str(parsed), []
        codes = []
        lines = []
        for item in parsed.get("Errors") or ():
            if not isinstance(item, dict):
                lines.append(str(item))
                continue
            code = item.get("Code")
            if code is not None:
                codes.append(code)
            parts = [str(p) for p in (code, item.get("Description"), item.get("Detail")) if p]
            if parts:
                lines.append(" - ".join(parts))
        if lines:
            return "\n".join(lines), codes
        fallback = (
            parsed.get("Message")
            or parsed.get("message")
            or parsed.get("ErrorMessage")
            or ""
        )
        return str(fallback).strip(), codes

    def _l10n_tr_nilvera_post_response_series(self, client, serie_prefix):
        client.request(
            "POST",
            ANSWER_SERIES_PATH,
            json={"IsActive": True, "IsDefault": False, "Name": serie_prefix.upper()},
        )

    def _l10n_tr_nilvera_submit_dispatch_response(self, post_series: bool = True) -> bool:
        pick = self.ensure_one() or self
        payload = pick._l10n_tr_get_dispatch_response_values()
        with open_nilvera(pick.env._, pick.company_id) as client:
            resp = client.request("POST", SEND_ANSWER_PATH, json=payload, handle_response=False)
            code = resp.status_code
            if code in (200, 201):
                att = pick._l10n_tr_attach_response_payload(payload)
                pick.l10n_tr_nilvera_response_status = "sent"
                pick.message_post(
                    attachment_ids=att.ids,
                    body=pick.env._(
                        "Submitted GİB e-Dispatch receipt response %s to Nilvera.",
                        payload["Serie"],
                    ),
                )
                return True
            if code == 409:
                pick.l10n_tr_nilvera_response_status = "sent"
                pick.message_post(
                    body=pick.env._(
                        "Nilvera reported this e-Dispatch receipt response was already submitted; "
                        "status has been marked as Response Sent."
                    )
                )
                return True
            if code in (401, 403):
                raise UserError(
                    pick.env._(
                        "Nilvera authorization failed (HTTP %s). Verify that the company's API "
                        "key is active and permitted to submit e-Dispatch responses.",
                        code,
                    )
                )
            if code == 500:
                raise UserError(
                    pick.env._(
                        "Nilvera returned an internal server error (HTTP 500). Wait briefly and "
                        "retry sending the receipt response."
                    )
                )
            err_msg, err_codes = pick._l10n_tr_nilvera_get_errors_from_response(resp)
            if post_series and any(str(item) == MISSING_SERIES_CODE for item in err_codes):
                pick._l10n_tr_nilvera_post_response_series(client, payload["Serie"][:3])
                return pick._l10n_tr_nilvera_submit_dispatch_response(post_series=False)
            raise UserError(
                err_msg
                or pick.env._("Unable to submit e-Dispatch response to Nilvera (HTTP %s).", code)
            )

    def action_l10n_tr_send_dispatch_response(self) -> bool:
        for pick in self:
            if not pick.l10n_tr_nilvera_response_ready:
                raise UserError(
                    pick.env._(
                        "Complete every 'e-Response - Unit Count' quality check on transfer '%s' "
                        "(mark each Passed or Failed) and verify Nilvera XML linkage before "
                        "sending the receipt response.",
                        pick.display_name,
                    )
                )
            pick._l10n_tr_nilvera_submit_dispatch_response(post_series=True)
        return True

    def _l10n_tr_nilvera_response_channel(self) -> str:
        pick = self.ensure_one() or self
        return "Sale" if pick.picking_type_code == "outgoing" else "Purchase"

    def _l10n_tr_nilvera_record_status_failure(self, reason):
        for pick in self:
            _logger.warning(
                "Nilvera e-Dispatch response sync issue for %s: %s", pick.name, reason
            )
            previous = pick.l10n_tr_nilvera_response_status
            pick.l10n_tr_nilvera_response_status = "error"
            if previous != "error":
                pick.message_post(
                    body=pick.env._(
                        "Could not refresh e-Dispatch response status from Nilvera: %s", reason
                    )
                )

    def _l10n_tr_nilvera_request_response_document(self, client, doc_format):
        pick = self.ensure_one() or self
        channel = quote(pick._l10n_tr_nilvera_response_channel())
        doc_uuid = quote(pick.l10n_tr_nilvera_uuid)
        endpoint = f"/edespatch/{channel}/Answer/{doc_uuid}/{doc_format}"
        try:
            raw_resp = client.request("GET", endpoint)
        except UserError as exc:
            _logger.warning(
                "Nilvera %s response document unavailable for %s: %s",
                doc_format.upper(),
                pick.name,
                exc,
            )
            return None
        return _decode_document_bytes(doc_format, raw_resp)

    def _l10n_tr_nilvera_fetch_response_documents(self, client) -> models.Model:
        pick = self.ensure_one() or self
        formats = ("xml", "pdf") if pick.picking_type_code == "incoming" else ("pdf",)
        created = pick.env["ir.attachment"]
        for fmt in formats:
            _bin_field, id_field, _mime = FORMAT_META[fmt]
            if pick[id_field]:
                continue
            raw_bytes = pick._l10n_tr_nilvera_request_response_document(client, fmt)
            if raw_bytes:
                created |= pick._store_tr_response_doc(fmt, raw_bytes)
        if created:
            pick.message_post(
                attachment_ids=created.ids,
                body=pick.env._("Archived signed e-Dispatch response document(s) from Nilvera."),
            )
        return created

    def _l10n_tr_nilvera_get_answer_xml(self, client):
        """Download the answer XML used to settle a document-answered response."""
        pick = self.ensure_one() or self
        raw_bytes = pick._l10n_tr_nilvera_request_response_document(client, "xml")
        return _parse_xml_document(raw_bytes)

    def _l10n_tr_nilvera_get_line_answer_status(self, client=None, answer_tree=None):
        """Compare shipped despatch lines against refused receipt lines.

        Returns 'rejected', 'accepted', or None when the documents needed for the
        comparison are unavailable (so the next poll can retry settlement).
        """
        pick = self.ensure_one() or self
        dispatch_att = pick.l10n_tr_nilvera_edispatch_xml_id.sudo()
        if not dispatch_att:
            return None
        dispatch_bytes = dispatch_att.raw
        dispatch_tree = _parse_xml_document(dispatch_bytes)
        if dispatch_tree is None:
            return None
        if answer_tree is None:
            if client is None:
                with open_nilvera(pick.env._, pick.company_id) as scoped_client:
                    answer_tree = pick._l10n_tr_nilvera_get_answer_xml(scoped_client)
            else:
                answer_tree = pick._l10n_tr_nilvera_get_answer_xml(client)
        if answer_tree is None:
            return None

        shipped = {}
        for line in dispatch_tree.findall(".//cac:DespatchLine", namespaces=UBL_NAMESPACES):
            line_id = _xml_text(line, "./cbc:ID")
            qty = _xml_number(line, "./cbc:DeliveredQuantity")
            unit = _xml_unit_code(line, "./cbc:DeliveredQuantity")
            if line_id and qty is not None:
                shipped[line_id] = {"qty": qty, "unit": unit}
        if not shipped:
            return "accepted"

        refused = {}
        for line in answer_tree.findall(".//cac:ReceiptLine", namespaces=UBL_NAMESPACES):
            reference = _xml_text(line, "./cac:DespatchLineReference/cbc:LineID")
            if not reference or reference not in shipped:
                return "accepted"
            rejected_qty = _xml_number(line, "./cbc:RejectedQuantity") or 0.0
            short_qty = _xml_number(line, "./cbc:ShortQuantity") or 0.0
            rejected_unit = _xml_unit_code(line, "./cbc:RejectedQuantity")
            short_unit = _xml_unit_code(line, "./cbc:ShortQuantity")
            shipped_unit = shipped[reference]["unit"]
            if (rejected_qty and rejected_unit != shipped_unit) or (
                short_qty and short_unit != shipped_unit
            ):
                return "accepted"
            entry = refused.setdefault(reference, {"qty": 0.0, "unit": shipped_unit})
            entry["qty"] += rejected_qty + short_qty

        if set(refused) != set(shipped):
            return "accepted"
        precision = pick.env["decimal.precision"].precision_get("Product Unit")
        for line_id, info in shipped.items():
            if float_compare(refused[line_id]["qty"], info["qty"], precision_digits=precision) < 0:
                return "accepted"
        return "rejected"

    def _l10n_tr_nilvera_sync_response_status(self, client=None, raise_on_failure=True):
        for company, batch in self.grouped("company_id").items():
            if client is not None:
                batch._sync_response_group(client, raise_on_failure)
            else:
                with open_nilvera(self.env._, company) as scoped_client:
                    batch._sync_response_group(scoped_client, raise_on_failure)

    def _sync_response_group(self, client, raise_on_failure):
        for pick in self:
            if not pick.l10n_tr_nilvera_uuid:
                continue
            channel = quote(pick._l10n_tr_nilvera_response_channel())
            endpoint = f"/edespatch/{channel}/{quote(pick.l10n_tr_nilvera_uuid)}/Status"
            try:
                data = client.request("GET", endpoint)
            except UserError as exc:
                if raise_on_failure:
                    raise
                pick._l10n_tr_nilvera_record_status_failure(str(exc))
                continue
            raw_code = _extract_answer_code(data)
            if not raw_code:
                pick.l10n_tr_nilvera_response_status = "waiting"
                continue
            if raw_code == "documentAnswered":
                decision = pick._l10n_tr_nilvera_get_line_answer_status(client)
                if not decision:
                    continue
                pick.l10n_tr_nilvera_response_status = decision
                pick._l10n_tr_nilvera_fetch_response_documents(client)
                continue
            mapped = ANSWER_CODE_MAP.get(raw_code)
            if not mapped:
                msg = pick.env._("Unrecognized Nilvera response status code '%s'.", raw_code)
                if raise_on_failure:
                    raise UserError(msg)
                pick._l10n_tr_nilvera_record_status_failure(msg)
                continue
            pick.l10n_tr_nilvera_response_status = mapped
            if mapped in SETTLED_STATES:
                pick._l10n_tr_nilvera_fetch_response_documents(client)

    def action_l10n_tr_nilvera_get_response_status(self) -> bool:
        self._l10n_tr_nilvera_sync_response_status(raise_on_failure=True)
        return True

    def _get_mail_thread_data_attachments(self):
        bundle = super()._get_mail_thread_data_attachments()
        for _bin_col, att_col, _mime in FORMAT_META.values():
            bundle = bundle + self[att_col]
        return bundle

    @api.model
    def _tr_configured_company_ids(self):
        return (
            self.env["res.company"]
            .sudo()
            .search(
                [
                    ("partner_id.country_id.code", "=", TR_ISO_CODE),
                    ("l10n_tr_nilvera_api_key", "not in", (False, "")),
                ]
            )
            .ids
        )

    @api.model
    def _l10n_tr_nilvera_purchase_response_domain(self, company_ids=None):
        cids = self._tr_configured_company_ids() if company_ids is None else list(company_ids)
        return [
            ("company_id", "in", cids),
            ("picking_type_code", "=", "incoming"),
            ("l10n_tr_nilvera_uuid", "!=", False),
            "|",
            ("l10n_tr_nilvera_response_status", "in", POLL_INCOMING_STATES),
            "&",
            ("l10n_tr_nilvera_response_status", "in", tuple(SETTLED_STATES)),
            ("l10n_tr_nilvera_response_pdf_id", "=", False),
        ]

    @api.model
    def _l10n_tr_nilvera_sale_response_domain(self, company_ids=None):
        cids = self._tr_configured_company_ids() if company_ids is None else list(company_ids)
        return [
            ("company_id", "in", cids),
            ("picking_type_code", "=", "outgoing"),
            ("l10n_tr_nilvera_uuid", "!=", False),
            ("l10n_tr_nilvera_send_status", "in", ("succeed",)),
            "|",
            ("l10n_tr_nilvera_response_status", "not in", tuple(SETTLED_STATES)),
            ("l10n_tr_nilvera_response_pdf_id", "=", False),
        ]

    @api.model
    def _l10n_tr_nilvera_sync_response_batch(self, domain, batch_size=100, auto_commit=True):
        candidates = self.search(domain, limit=batch_size, order="id asc")
        for pick in candidates:
            comp = pick.company_id.sudo()
            if comp.country_code != TR_ISO_CODE or not comp.l10n_tr_nilvera_api_key:
                continue
            pick._l10n_tr_nilvera_sync_response_status(raise_on_failure=False)
            if auto_commit and not modules.module.current_test:
                self.env["ir.cron"]._commit_progress(1)
        return len(candidates)

    @api.model
    def _cron_tr_sync_purchase_response_status(self, batch_size=100):
        dom = self._l10n_tr_nilvera_purchase_response_domain()
        return self._l10n_tr_nilvera_sync_response_batch(dom, batch_size=batch_size)

    @api.model
    def _cron_tr_sync_sale_response_status(self, batch_size=100):
        dom = self._l10n_tr_nilvera_sale_response_domain()
        return self._l10n_tr_nilvera_sync_response_batch(dom, batch_size=batch_size)
