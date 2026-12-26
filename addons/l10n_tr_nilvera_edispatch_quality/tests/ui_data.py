# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Shared headless-browser scene builder for the batch 042 UI scenarios."""
from datetime import timedelta

from lxml import etree
from odoo import Command, fields

DISPATCH_NS = "urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2"
CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
NSMAP = {"cac": CAC, "cbc": CBC}


def despatch_xml(lines):
    root = etree.Element(f"{{{DISPATCH_NS}}}DespatchAdvice", nsmap={**NSMAP, None: DISPATCH_NS})
    for line_id, qty, unit in lines:
        node = etree.SubElement(root, f"{{{CAC}}}DespatchLine", nsmap=NSMAP)
        etree.SubElement(node, f"{{{CBC}}}ID", nsmap=NSMAP).text = str(line_id)
        etree.SubElement(
            node, f"{{{CBC}}}DeliveredQuantity", unitCode=unit, nsmap=NSMAP
        ).text = str(qty)
    return etree.tostring(root)


def prepare_tr_company(env, name="Anadolu Endüstri A.Ş."):
    tr = env.ref("base.tr")
    admin = env.ref("base.user_admin")
    company = env["res.company"].create(
        {
            "name": name,
            "country_id": tr.id,
            "l10n_tr_nilvera_api_key": "demo-tr-key-042",
            "l10n_tr_nilvera_use_test_env": True,
        }
    )
    groups = [
        env.ref("stock.group_stock_user"),
        env.ref("stock.group_stock_manager"),
        env.ref("quality.group_quality_user"),
        env.ref("uom.group_uom"),
        env.ref("base.group_multi_company"),
    ]
    admin.write(
        {
            "company_id": company.id,
            "company_ids": [Command.link(company.id)],
            "group_ids": [Command.link(group.id) for group in groups],
            "lang": "en_US",
        }
    )
    warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
    if warehouse:
        warehouse.write({"code": "ANW"})
        warehouse.in_type_id.sequence_code = "ANW/IN/"
        warehouse.out_type_id.sequence_code = "ANW/OUT/"
    else:
        warehouse = env["stock.warehouse"].create(
            {"name": "Anadolu Warehouse", "code": "ANW", "company_id": company.id}
        )
    return company, warehouse, admin


def make_partner(env, company, name="Marmara Makina Tedarik Ltd."):
    return env["res.partner"].create(
        {"name": name, "country_id": env.ref("base.tr").id, "company_id": company.id}
    )


def make_product(env, name="Hydraulic Valve DN50", code="VLV-050"):
    return env["product.product"].create(
        {"name": name, "default_code": code, "is_storable": True}
    )


def make_picking(
    env,
    company,
    warehouse,
    partner,
    product,
    incoming=True,
    qty=10.0,
    uuid=None,
    response_status="not_sent",
    send_status=None,
    xml_name=None,
    scheduled_date=None,
):
    if incoming:
        loc_src = env.ref("stock.stock_location_suppliers")
        loc_dest = warehouse.lot_stock_id
        ptype = warehouse.in_type_id
    else:
        loc_src = warehouse.lot_stock_id
        loc_dest = env.ref("stock.stock_location_customers")
        ptype = warehouse.out_type_id
    vals = {
        "company_id": company.id,
        "location_id": loc_src.id,
        "location_dest_id": loc_dest.id,
        "picking_type_id": ptype.id,
        "partner_id": partner.id,
        "scheduled_date": scheduled_date or (fields.Datetime.now() - timedelta(hours=3)),
        "l10n_tr_nilvera_uuid": uuid or False,
        "l10n_tr_nilvera_response_status": response_status,
    }
    if send_status:
        vals["l10n_tr_nilvera_send_status"] = send_status
    pick = env["stock.picking"].with_company(company).create(vals)
    if product:
        env["stock.move"].with_company(company).create(
            {
                "company_id": company.id,
                "date": fields.Datetime.now(),
                "location_id": loc_src.id,
                "location_dest_id": loc_dest.id,
                "picking_id": pick.id,
                "product_id": product.id,
                "uom_id": product.uom_id.id,
                "product_uom_qty": qty,
            }
        )
    if xml_name:
        att = env["ir.attachment"].create(
            {
                "mimetype": "application/xml",
                "name": xml_name,
                "raw": despatch_xml([("1", qty, "C62")]),
                "res_field": "l10n_tr_nilvera_edispatch_xml_file",
                "res_id": pick.id,
                "res_model": "stock.picking",
            }
        )
        pick.l10n_tr_nilvera_edispatch_xml_id = att
    return pick


def add_unit_check(env, company, pick, product, passed=True):
    check = (
        env["quality.check"]
        .with_company(company)
        .create(
            {
                "company_id": company.id,
                "measure_on": "operation",
                "name": "QCHK/00042",
                "picking_id": pick.id,
                "team_id": env["quality.alert.team"].with_company(company).create(
                    {"name": "Anadolu Kalite", "company_id": company.id}
                ).id,
                "test_type_id": env.ref(
                    "l10n_tr_nilvera_edispatch_quality.test_type_unit_count"
                ).id,
                "title": "Inbound Unit Count",
            }
        )
    )
    if passed:
        check.l10n_tr_response_line_ids.write({"received_qty": 10.0})
        check.do_pass()
    return check


def build_scene(env):
    """Create the Turkish company scene shared by the A12/A13 browser tests and captures."""
    company, warehouse, admin = prepare_tr_company(env)
    partner = make_partner(env, company)
    product = make_product(env)
    scene = {"company": company, "warehouse": warehouse, "admin": admin,
             "partner": partner, "product": product}

    waiting_ready = make_picking(
        env, company, warehouse, partner, product,
        incoming=True, uuid="uuid-ui-waiting-ready",
        response_status="waiting", xml_name="DES2026000000002.xml",
    )
    add_unit_check(env, company, waiting_ready, product, passed=True)
    waiting_ready.l10n_tr_nilvera_response_serial = "QCP2026000000001"
    scene["waiting_ready"] = waiting_ready

    waiting_not_ready = make_picking(
        env, company, warehouse, partner, product,
        incoming=True, uuid="uuid-ui-waiting",
        response_status="waiting", xml_name="DES2026000000003.xml",
    )
    waiting_not_ready.l10n_tr_nilvera_response_serial = "QCP2026000000002"
    scene["waiting_not_ready"] = waiting_not_ready

    ready_not_sent = make_picking(
        env, company, warehouse, partner, product,
        incoming=True, uuid="uuid-ui-ready",
        response_status="not_sent", xml_name="DES2026000000004.xml",
    )
    add_unit_check(env, company, ready_not_sent, product, passed=True)
    scene["ready_not_sent"] = ready_not_sent

    scene["outgoing_sent"] = make_picking(
        env, company, warehouse, partner, product,
        incoming=False, uuid="uuid-ui-outgoing-sent",
        response_status="accepted", send_status="succeed",
    )
    scene["outgoing_draft"] = make_picking(
        env, company, warehouse, partner, product,
        incoming=False, uuid="uuid-ui-outgoing-draft",
        response_status="not_sent", send_status="not_sent",
    )

    statuses = [
        ("waiting", True),
        ("not_sent", True),
        ("accepted", False),
        ("rejected", True),
        ("error", True),
        ("sent", False),
        ("accepted_automatically", False),
    ]
    rows = []
    for index, (status, incoming) in enumerate(statuses):
        rows.append(
            make_picking(
                env, company, warehouse, partner, None,
                incoming=incoming, qty=1.0,
                uuid=f"uuid-ui-list-{index}",
                response_status=status,
                send_status=None if incoming else "succeed",
                scheduled_date=fields.Datetime.now() - timedelta(days=14 + index * 3),
            )
        )
    scene["list_rows"] = rows
    return scene
