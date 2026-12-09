# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ReportMrpBomStructurePlm(models.AbstractModel):
    _inherit = "report.mrp.report_bom_structure"

    def _is_plm_viewer(self):
        return self.env.user.has_group("mrp_plm.group_plm_user")

    def _count_open_ecos_for_template(self, product_tmpl_id):
        if not product_tmpl_id or not self._is_plm_viewer():
            return 0
        return self.env["mrp.eco"].search_count(
            [
                ("product_tmpl_id", "=", product_tmpl_id),
                ("state", "!=", "done"),
            ]
        )

    def _tree_contains_ecos(self, node):
        if not node:
            return False
        if node.get("ecos"):
            return True
        return any(self._tree_contains_ecos(comp) for comp in node.get("components", ()))

    @api.model
    def get_html(self, bom_id=False, searchQty=1, searchVariant=False):
        result = super().get_html(
            bom_id=bom_id,
            searchQty=searchQty,
            searchVariant=searchVariant,
        )
        result["has_ecos"] = (
            self._is_plm_viewer() and self._tree_contains_ecos(result.get("lines"))
        )
        return result

    @api.model
    def _get_bom_data(
        self,
        bom,
        warehouse,
        product=False,
        line_qty=False,
        bom_line=False,
        level=0,
        parent_bom=False,
        parent_product=False,
        index=0,
        product_info=False,
        ignore_stock=False,
        simulated_leaves_per_workcenter=False,
    ):
        line_data = super()._get_bom_data(
            bom,
            warehouse,
            product=product,
            line_qty=line_qty,
            bom_line=bom_line,
            level=level,
            parent_bom=parent_bom,
            parent_product=parent_product,
            index=index,
            product_info=product_info,
            ignore_stock=ignore_stock,
            simulated_leaves_per_workcenter=simulated_leaves_per_workcenter,
        )
        if not self.env.context.get("minimized", False) and self._is_plm_viewer():
            tmpl_id = line_data.get("product_template_id") or (
                bom.product_tmpl_id.id if bom else False
            )
            line_data["version"] = bom.version if bom else False
            line_data["ecos"] = self._count_open_ecos_for_template(tmpl_id)
        return line_data

    @api.model
    def _get_component_data(
        self,
        parent_bom,
        parent_product,
        warehouse,
        bom_line,
        line_quantity,
        level,
        index,
        product_info,
        ignore_stock=False,
    ):
        comp_data = super()._get_component_data(
            parent_bom,
            parent_product,
            warehouse,
            bom_line,
            line_quantity,
            level,
            index,
            product_info,
            ignore_stock=ignore_stock,
        )
        if not self.env.context.get("minimized", False) and self._is_plm_viewer():
            tmpl_id = comp_data.get("product_template_id") or bom_line.product_tmpl_id.id
            comp_data["version"] = False
            comp_data["ecos"] = self._count_open_ecos_for_template(tmpl_id)
        return comp_data

    @api.model
    def _get_pdf_line(self, bom_id, product_id=False, qty=1, unfolded_ids=None, unfolded=False):
        data = super()._get_pdf_line(
            bom_id,
            product_id=product_id,
            qty=qty,
            unfolded_ids=unfolded_ids,
            unfolded=unfolded,
        )
        data["has_ecos"] = self._is_plm_viewer() and (
            bool(data.get("ecos"))
            or any(bool(item.get("ecos")) for item in data.get("lines", ()))
        )
        return data

    @api.model
    def _get_bom_array_lines(self, data, level, unfolded_ids, unfolded, parent_unfolded=True):
        lines = super()._get_bom_array_lines(
            data, level, unfolded_ids, unfolded, parent_unfolded=parent_unfolded
        )
        if not self._is_plm_viewer():
            return lines
        meta_by_key = {}

        def _index_tree(node):
            for comp in node.get("components", ()):
                meta_by_key[(comp.get("type"), comp.get("name"), comp.get("level"))] = (
                    comp.get("version"),
                    comp.get("ecos", 0),
                )
                if comp.get("components"):
                    _index_tree(comp)

        _index_tree(data)
        for item in lines:
            key = (item.get("type"), item.get("name"), item.get("level"))
            if key in meta_by_key:
                version, eco_cnt = meta_by_key[key]
                item["version"] = version
                item["ecos"] = eco_cnt
        return lines
