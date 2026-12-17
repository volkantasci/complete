# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class MpsMrpBom(models.Model):
    _inherit = 'mrp.bom'

    def _collect_descendant_boms(self):
        """Collect this BoM plus every recursively nested sub-assembly BoM."""
        self.ensure_one()
        seen = self.browse()
        pending = [self]
        while pending:
            current = pending.pop(0)
            if current in seen:
                continue
            seen |= current
            component_products = current.bom_line_ids.product_id
            if not component_products:
                continue
            child_boms = self.search([
                ('id', 'not in', seen.ids),
                ('active', '=', True),
                '|',
                ('product_id', 'in', component_products.ids),
                '&',
                ('product_id', '=', False),
                ('product_tmpl_id', 'in', component_products.product_tmpl_id.ids),
            ])
            pending.extend(child_boms)
        return seen

    def action_open_mps_view(self):
        self.ensure_one()
        boms = self._collect_descendant_boms()
        product_ids = set()
        for bom in boms:
            if bom.product_id:
                product_ids.add(bom.product_id.id)
            else:
                product_ids.update(bom.product_tmpl_id.product_variant_ids.ids)
            product_ids.update(bom.bom_line_ids.product_id.ids)
        action = self.env['ir.actions.actions']._for_xml_id('mrp_mps.action_mrp_mps')
        sorted_ids = sorted(product_ids) or False
        action['context'] = {'search_default_product_id': sorted_ids}
        return action