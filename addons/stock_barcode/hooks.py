# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only


def post_init_barcode_defaults(env):
    """Initialize barcode defaults for existing outgoing/pick operation types."""
    pick_types = env["stock.picking.type"].search([])
    for ptype in pick_types:
        is_pick = ptype.code == "internal" and ptype.sequence_code == "PICK"
        if ptype.code == "outgoing" or is_pick:
            ptype.write({
                "restrict_scan_source_location": "mandatory",
                "restrict_scan_dest_location": "no",
            })
        elif ptype.code == "incoming":
            ptype.write({
                "restrict_scan_source_location": "no",
                "restrict_scan_dest_location": "optional",
            })
    # Assign subtle default palette colors to standard warehouse types when unset
    color_defaults = {"incoming": 4, "internal": 3, "outgoing": 10}
    for ptype in pick_types.filtered(lambda t: not t.color and t.code in color_defaults):
        ptype.color = color_defaults[ptype.code]
