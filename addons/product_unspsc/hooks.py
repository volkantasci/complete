# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import csv
import os
import re

SEED_FILE = os.path.join(os.path.dirname(__file__), "data", "unspsc_codes.csv")

UOM_DEFAULT_CODES = {
    "uom.product_uom_unit": "C62",
    "uom.product_uom_pack_6": "PK",
    "uom.product_uom_dozen": "DZN",
    "uom.product_uom_hour": "HUR",
    "uom.product_uom_day": "DAY",
    "uom.product_uom_minute": "MIN",
    "uom.product_uom_millimeter": "MMT",
    "uom.product_uom_cm": "CMT",
    "uom.product_uom_meter": "MTR",
    "uom.product_uom_km": "KMT",
    "uom.product_uom_square_meter": "MTK",
    "uom.product_uom_milliliter": "MLT",
    "uom.product_uom_litre": "LTR",
    "uom.product_uom_cubic_meter": "MTQ",
    "uom.product_uom_gram": "GRM",
    "uom.product_uom_kgm": "KGM",
    "uom.product_uom_ton": "TNE",
    "uom.product_uom_oz": "ONZ",
    "uom.product_uom_lb": "LBR",
    "uom.product_uom_inch": "INH",
    "uom.product_uom_foot": "FOT",
    "uom.product_uom_yard": "YRD",
    "uom.product_uom_mile": "SMI",
    "uom.product_uom_square_foot": "FTK",
    "uom.product_uom_floz": "OZA",
    "uom.product_uom_qt": "QT",
    "uom.product_uom_gal": "GLL",
    "uom.product_uom_cubic_inch": "INQ",
    "uom.product_uom_cubic_foot": "FTQ",
    "uom.product_uom_kwh": "KWH",
}


def _seed_rows():
    with open(SEED_FILE, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            code = (row.get("code") or "").strip()
            name = (row.get("name") or "").strip()
            applies_to = (row.get("applies_to") or "").strip()
            if code and name and applies_to in ("product", "uom"):
                yield code, name, applies_to


def _xmlid_name(code, applies_to):
    safe_code = re.sub(r"[^0-9A-Za-z_]", "_", code)
    return f"unspsc_code_{applies_to}_{safe_code}"


def post_init_hook(env):
    code_model = env["product.unspsc.code"].sudo().with_context(active_test=False)
    model_data = env["ir.model.data"].sudo()
    codes_by_key = {}
    for code, name, applies_to in _seed_rows():
        xmlid_name = _xmlid_name(code, applies_to)
        data = model_data.search(
            [
                ("module", "=", "product_unspsc"),
                ("name", "=", xmlid_name),
            ],
            limit=1,
        )
        record = code_model
        if data and data.model == "product.unspsc.code":
            record = code_model.browse(data.res_id).exists()
        if not record:
            record = code_model.search(
                [("code", "=", code), ("applies_to", "=", applies_to)],
                limit=1,
            )
        if not record:
            record = code_model.create(
                {
                    "code": code,
                    "name": name,
                    "applies_to": applies_to,
                }
            )
        if data:
            if data.model != "product.unspsc.code" or data.res_id != record.id:
                data.write(
                    {
                        "model": "product.unspsc.code",
                        "res_id": record.id,
                        "noupdate": True,
                    }
                )
        else:
            model_data.create(
                {
                    "module": "product_unspsc",
                    "name": xmlid_name,
                    "model": "product.unspsc.code",
                    "res_id": record.id,
                    "noupdate": True,
                }
            )
        codes_by_key[(code, applies_to)] = record
    for xmlid, code in UOM_DEFAULT_CODES.items():
        uom = env.ref(xmlid, raise_if_not_found=False)
        if not uom or uom.unspsc_code_id:
            continue
        record = codes_by_key.get((code, "uom"))
        if not record:
            record = code_model.search(
                [("code", "=", code), ("applies_to", "=", "uom")], limit=1
            )
        if record:
            uom.sudo().write({"unspsc_code_id": record.id})


def uninstall_hook(env):
    if "product.template" in env and "unspsc_code_id" in env["product.template"]._fields:
        products = (
            env["product.template"]
            .sudo()
            .with_context(active_test=False)
            .search([("unspsc_code_id", "!=", False)])
        )
        if products:
            products.write({"unspsc_code_id": False})
    if "uom.uom" in env and "unspsc_code_id" in env["uom.uom"]._fields:
        uoms = (
            env["uom.uom"]
            .sudo()
            .with_context(active_test=False)
            .search([("unspsc_code_id", "!=", False)])
        )
        if uoms:
            uoms.write({"unspsc_code_id": False})
    model_data = env["ir.model.data"].sudo()
    data_rows = model_data.search(
        [("module", "=", "product_unspsc"), ("model", "=", "product.unspsc.code")]
    )
    if data_rows and "product.unspsc.code" in env:
        code_model = env["product.unspsc.code"].sudo().with_context(active_test=False)
        records = code_model.browse([row.res_id for row in data_rows if row.res_id]).exists()
        if records:
            records.unlink()
    remaining = model_data.search(
        [("module", "=", "product_unspsc"), ("model", "=", "product.unspsc.code")]
    )
    if remaining:
        remaining.unlink()
