# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from odoo import api, fields, models

_FNC1 = "\x1d"
_PAREN_TOKEN_RE = re.compile(r"\((\d{2,4})\)([^()]+)")


def _decode_yymmdd(digits: str) -> date | None:
    if len(digits) != 6 or not digits.isdigit():
        return None
    year = 2000 + int(digits[0:2])
    month = int(digits[2:4])
    day = int(digits[4:6])
    if not 1 <= month <= 12:
        return None
    last_day = calendar.monthrange(year, month)[1]
    if day == 0:
        day = last_day
    if not 1 <= day <= last_day:
        return None
    return date(year, month, day)


def _date_at_local_noon_utc(day_value: date, tz_name: str | None) -> str:
    zone = ZoneInfo(tz_name or "UTC")
    local_noon = datetime.combine(day_value, time(12, 0, 0), tzinfo=zone)
    utc_naive = local_noon.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    return fields.Datetime.to_string(utc_naive)


def _extract_gs1_segments(raw_code: str) -> dict[str, str]:
    text = (raw_code or "").strip()
    if not text:
        return {}
    if "(" in text and ")" in text:
        pairs = _PAREN_TOKEN_RE.findall(text)
        if pairs:
            return {ai: val.strip() for ai, val in pairs}
    segments: dict[str, str] = {}
    idx = 0
    length = len(text)
    while idx < length:
        if text[idx] == _FNC1:
            idx += 1
            continue
        prefix = text[idx : idx + 2]
        if prefix in ("01", "02") and idx + 16 <= length and text[idx + 2 : idx + 16].isdigit():
            segments[prefix] = text[idx + 2 : idx + 16]
            idx += 16
        elif (
            prefix in ("11", "13", "15", "17")
            and idx + 8 <= length
            and text[idx + 2 : idx + 8].isdigit()
        ):
            segments[prefix] = text[idx + 2 : idx + 8]
            idx += 8
        elif prefix in ("10", "21"):
            end = text.find(_FNC1, idx + 2)
            if end == -1:
                segments[prefix] = text[idx + 2 :]
                break
            segments[prefix] = text[idx + 2 : end]
            idx = end + 1
        elif prefix == "30":
            end = text.find(_FNC1, idx + 2)
            if end == -1:
                segments[prefix] = text[idx + 2 :]
                break
            segments[prefix] = text[idx + 2 : end]
            idx = end + 1
        else:
            break
    return segments


def _expiry_meta(prod: Any, lot: Any, line_dt: Any = False) -> dict[str, Any]:
    effective_dt = (lot.expiration_date if lot else False) or line_dt
    return {
        "expiration_date": fields.Datetime.to_string(effective_dt) if effective_dt else False,
        "expiration_time": int(prod.expiration_time or 0) if prod else 0,
        "is_expired": bool(lot.product_expiry_alert) if lot else False,
        "use_expiration_date": bool(prod.use_expiration_date) if prod else False,
        "use_time": int(prod.use_time or 0) if prod else 0,
    }


def _normalize_expiry_input(raw_val: Any) -> str | bool:
    if not raw_val:
        return False
    cleaned = str(raw_val).strip().replace("T", " ")
    if len(cleaned) == 16:
        cleaned = f"{cleaned}:00"
    if len(cleaned) == 10:
        cleaned = f"{cleaned} 12:00:00"
    return cleaned


class ProductExpiryBarcodeFields(models.Model):
    _inherit = "product.product"

    def _get_fields_stock_barcode(self) -> list[str]:
        cols = list(super()._get_fields_stock_barcode())
        for name in ("use_expiration_date", "use_time"):
            if name not in cols:
                cols.append(name)
        return cols


class LotExpiryBarcodeFields(models.Model):
    _inherit = "stock.lot"

    def _get_fields_stock_barcode(self) -> list[str]:
        cols = list(super()._get_fields_stock_barcode())
        if "expiration_date" not in cols:
            cols.append("expiration_date")
        return cols


class MoveLineExpiryBarcodeFields(models.Model):
    _inherit = "stock.move.line"

    def _get_fields_stock_barcode(self) -> list[str]:
        cols = list(super()._get_fields_stock_barcode())
        for name in ("expiration_date", "use_expiration_date", "is_expired"):
            if name not in cols:
                cols.append(name)
        return cols


class PickingExpiryBarcodeBridge(models.Model):
    _inherit = "stock.picking"

    def _cb_serialize_move_line(self, ml: Any, demand: float) -> dict[str, Any]:
        row = super()._cb_serialize_move_line(ml, demand)
        lot_rec = ml.lot_id if row.get("lot_id") else self.env["stock.lot"]
        row.update(_expiry_meta(ml.product_id, lot_rec, ml.expiration_date))
        return row

    def _cb_serialize_unreserved_move(self, move: Any) -> dict[str, Any]:
        row = super()._cb_serialize_unreserved_move(move)
        row.update(_expiry_meta(move.product_id, self.env["stock.lot"], False))
        return row

    @api.model
    def _cb_serialize_search_product(self, prod: Any) -> dict[str, Any]:
        row = super()._cb_serialize_search_product(prod)
        row["use_expiration_date"] = bool(prod.use_expiration_date)
        row["use_time"] = int(prod.use_time or 0)
        row["expiration_time"] = int(prod.expiration_time or 0)
        return row

    def _cb_extra_line_write_fields(self) -> tuple[str, ...]:
        return (*super()._cb_extra_line_write_fields(), "expiration_date")

    def _cb_prepare_new_lot_vals(
        self, lot_name: str, product_id: int, vals: dict[str, Any]
    ) -> dict[str, Any]:
        lot_vals = super()._cb_prepare_new_lot_vals(lot_name, product_id, vals)
        norm_dt = _normalize_expiry_input(vals.get("expiration_date"))
        if norm_dt:
            lot_vals["expiration_date"] = norm_dt
        return lot_vals

    def cb_save_line(self, vals: dict[str, Any]) -> dict[str, Any]:
        copy_vals = dict(vals)
        if "expiration_date" in copy_vals:
            copy_vals["expiration_date"] = _normalize_expiry_input(copy_vals["expiration_date"])
        return super().cb_save_line(copy_vals)

    @api.model
    def parse_gs1_expiry_barcode(self, raw_barcode: str) -> dict[str, Any]:
        """Decode GS1 AI 01/10/17/15 tokens and normalize expiry timestamps to local noon UTC."""
        tokens = _extract_gs1_segments(raw_barcode)
        if "17" not in tokens and "15" not in tokens:
            return {"matched": False}
        tz_key = self.env.context.get("tz") or self.env.user.tz or "UTC"
        gtin = tokens.get("01") or tokens.get("02") or ""
        prod_env = self.env["product.product"]
        product = prod_env._cb_find_by_barcode(gtin) if gtin else prod_env
        computed_expiry: str | bool = False
        best_before_iso: str | bool = False
        if "17" in tokens:
            exp_day = _decode_yymmdd(tokens["17"])
            if exp_day:
                computed_expiry = _date_at_local_noon_utc(exp_day, tz_key)
        if "15" in tokens:
            use_day = _decode_yymmdd(tokens["15"])
            if use_day:
                best_before_iso = _date_at_local_noon_utc(use_day, tz_key)
                if not computed_expiry and product:
                    offset_days = int(product.use_time or 0)
                    computed_expiry = _date_at_local_noon_utc(
                        use_day + timedelta(days=offset_days), tz_key
                    )
        lot_code = tokens.get("10") or tokens.get("21") or ""
        return {
            "matched": bool(computed_expiry or best_before_iso),
            "gtin": gtin,
            "product_id": product.id if product else False,
            "product_name": product.name if product else "",
            "lot_name": lot_code,
            "expiration_date": computed_expiry,
            "use_date": best_before_iso,
        }


class QuantExpiryBarcodeBridge(models.Model):
    _inherit = "stock.quant"

    def _cb_serialize_single_quant(self, quant: Any) -> dict[str, Any]:
        row = super()._cb_serialize_single_quant(quant)
        row.update(_expiry_meta(quant.product_id, quant.lot_id, False))
        return row
