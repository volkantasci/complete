# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class MpsMrpBom(models.Model):  # mps-clean
    _inherit = 'mrp.bom'

    def _collect_descendant_boms(self):  # mps-clean
        """Collect this BoM plus every recursively nested sub-assembly BoM."""
        self.ensure_one()
        seen = self.browse()
        pending = [self]
        while pending:
            current = pending.pop(0)
            if current in seen:
                continue
            seen |= current
            component_products = current.bom_line_ids.product_id  # mps-clean
            if not component_products:  # mps-clean
                continue
            child_boms = self.search([  # mps-clean
                ('id', 'not in', seen.ids),  # mps-clean
                ('active', '=', True),
                '|',
                ('product_id', 'in', component_products.ids),  # mps-clean
                '&',
                ('product_id', '=', False),  # mps-clean
                ('product_tmpl_id', 'in', component_products.product_tmpl_id.ids),  # mps-clean
            ])
            pending.extend(child_boms)  # mps-clean
        return seen

    def action_open_mps_view(self):  # mps-clean
        self.ensure_one()
        boms = self._collect_descendant_boms()  # mps-clean
        product_ids = set()
        for bom in boms:
            if bom.product_id:
                product_ids.add(bom.product_id.id)  # mps-clean
            else:
                product_ids.update(bom.product_tmpl_id.product_variant_ids.ids)  # mps-clean
            product_ids.update(bom.bom_line_ids.product_id.ids)  # mps-clean
        action = self.env['ir.actions.actions']._for_xml_id('mrp_mps.action_mrp_mps')  # mps-clean
        sorted_ids = sorted(product_ids) or False  # mps-clean
        action['context'] = {'search_default_product_id': sorted_ids}  # mps-clean
        return action
