# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import copy
import logging
import uuid

from lxml import etree
from odoo import _, api, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


def _node_xpath_locator(node, root):
    """Build a stable XPath expression targeting ``node`` within ``root``."""
    tag = node.tag
    if not isinstance(tag, str):
        return None
    name_attr = node.get("name")
    if name_attr:
        matches = root.xpath(f"//{tag}[@name='{name_attr}']")
        if len(matches) == 1 and matches[0] is node:
            return f"//{tag}[@name='{name_attr}']"
    # Walk up to closest uniquely named ancestor or root
    segments = []
    cur = node
    while cur is not None:
        parent = cur.getparent()
        if parent is None:
            segments.append(f"/{cur.tag}")
            break
        cur_name = cur.get("name")
        if cur_name and len(root.xpath(f"//{cur.tag}[@name='{cur_name}']")) == 1:
            segments.append(f"//{cur.tag}[@name='{cur_name}']")
            break
        same_tag_siblings = [c for c in parent if c.tag == cur.tag]
        idx = same_tag_siblings.index(cur) + 1
        if len(same_tag_siblings) > 1:
            segments.append(f"{cur.tag}[{idx}]")
        else:
            segments.append(cur.tag)
        cur = parent
    segments.reverse()
    return "/".join(segments).replace("///", "//").replace("//", "//")


def _lis_indices(seq):
    """Return index set forming a longest increasing subsequence of integer pairs."""
    if not seq:
        return set()
    n = len(seq)
    dp = [1] * n
    prev = [-1] * n
    best_idx = 0
    for i in range(n):
        for j in range(i):
            if seq[j] < seq[i] and dp[j] + 1 > dp[i]:
                dp[i] = dp[j] + 1
                prev[i] = j
        if dp[i] > dp[best_idx]:
            best_idx = i
    kept = set()
    k = best_idx
    while k != -1:
        kept.add(k)
        k = prev[k]
    return kept


def _append_merged_xpath(data_root, xp):
    """Append ``xp`` to ``data_root``, merging same-anchor insertion specs.

    Successive insertions after/before/inside the same anchor must keep their
    insertion order: two ``position="after"`` specs targeting the same node each
    insert right after that node, reversing the visual order.  Merging their
    children into one spec preserves the order (core inserts children of a spec
    sequentially, never reversing them).
    """
    position = xp.get("position")
    if position in ("after", "before", "inside", "attributes"):
        expr = xp.get("expr")
        for existing in data_root:
            if (
                isinstance(existing.tag, str)
                and existing.tag == "xpath"
                and existing.get("expr") == expr
                and existing.get("position") == position
            ):
                for child in list(xp):
                    if position == "attributes" and child.tag == "attribute":
                        # Last write wins for the same attribute name.
                        for same in existing.findall(f"attribute[@name='{child.get('name')}']"):
                            existing.remove(same)
                        existing.append(child)
                    elif etree.tostring(child) not in {etree.tostring(c) for c in existing}:
                        existing.append(child)
                return existing
    data_root.append(xp)
    return xp


def _iter_studio_specs(specs_tree):
    """Yield the individual specs of a Studio extension arch, flattening ``<data>``."""
    queue = [specs_tree]
    while queue:
        spec = queue.pop(0)
        if not isinstance(spec.tag, str):
            continue
        if spec.tag == "data":
            queue = list(spec) + queue
            continue
        yield spec


def _merge_studio_specs(specs_tree):
    """Return a ``<data>`` tree with same-anchor insertion specs merged in order."""
    data_root = etree.Element("data")
    for spec in _iter_studio_specs(specs_tree):
        _append_merged_xpath(data_root, copy.deepcopy(spec))
    return data_root


class IrUiViewStudio(models.Model):
    _name = "ir.ui.view"
    _inherit = ["ir.ui.view", "studio.mixin"]

    def _get_closest_primary_view(self):
        self.ensure_one()
        cur = self
        seen = set()
        while cur and cur.mode != "primary" and cur.inherit_id and cur.id not in seen:
            seen.add(cur.id)
            cur = cur.inherit_id
        return cur

    def _is_studio_extension_view(self):
        self.ensure_one()
        if not self.inherit_id:
            return False
        xmlids = self.sudo().get_external_id()
        ext = xmlids.get(self.id) or ""
        return ext.startswith("studio_customization.") or "web_studio." in (self.key or "")

    def _find_studio_extension_views(self):
        self.ensure_one()
        primary = self._get_closest_primary_view()
        candidates = (
            self.env["ir.ui.view"]
            .sudo()
            .search(
                [
                    ("inherit_id", "=", primary.id),
                    ("mode", "=", "extension"),
                ],
                order="priority desc, id desc",
            )
        )
        return candidates.filtered(lambda v: v._is_studio_extension_view())

    def _get_inheriting_views(self):
        """Allow excluding specific views while combining an arch (used by
        ``normalize`` to compute the parent arch without the Studio view)."""
        views = super()._get_inheriting_views()
        excluded = self.env.context.get("studio_exclude_view_ids")
        if excluded:
            views = views.filtered(lambda v: v.id not in excluded)
        return views

    @api.model
    def create_automatic_views(self, res_model):
        model_rec = self.env["ir.model"].sudo().search([("model", "=", res_model)], limit=1)
        if not model_rec:
            return self.browse()
        created = self.browse()
        for vtype in ("form", "list", "search"):
            if not self.sudo().search([("model", "=", res_model), ("type", "=", vtype)], limit=1):
                arch = model_rec._get_default_view(model_rec, vtype, opts={})
                if arch:
                    created |= self.with_context(studio=True).create(
                        {
                            "name": f"Default {vtype} view for {res_model}",
                            "model": res_model,
                            "type": vtype,
                            "arch": arch,
                        }
                    )
        return created

    def _validate_tag_button(self, node, name_manager, node_info):
        had_approval = "studio_approval" in node.attrib
        saved_val = node.attrib.pop("studio_approval", None) if had_approval else None
        try:
            return super()._validate_tag_button(node, name_manager, node_info)
        finally:
            if had_approval and saved_val is not None:
                node.attrib["studio_approval"] = saved_val

    def _apply_studio_specs(self, source, specs_tree, pre_locate=None):
        """Apply Studio XPath specs one by one; outside Studio, skip broken specs safely."""
        if self.env.context.get("studio"):
            return super().apply_inheritance_specs(
                source, _merge_studio_specs(specs_tree), pre_locate=pre_locate
            )
        result = source
        for spec in specs_tree:
            if not isinstance(spec.tag, str):
                continue
            wrapper = etree.Element("data")
            wrapper.append(copy.deepcopy(spec))
            try:
                result = super().apply_inheritance_specs(result, wrapper, pre_locate=pre_locate)
            except Exception as err:
                _logger.warning(
                    "Skipping invalid Studio XPath spec in view %s: %s",
                    self.id,
                    err,
                )
        return result

    @api.model
    def apply_inheritance_specs(self, source, specs_tree, pre_locate=None):
        if self and len(self) == 1 and self._is_studio_extension_view():
            return self._apply_studio_specs(source, specs_tree, pre_locate=pre_locate)
        return super().apply_inheritance_specs(source, specs_tree, pre_locate=pre_locate)

    def _postprocess_access_rights(self, tree):
        if not self.env.context.get("studio"):
            return super()._postprocess_access_rights(tree)
        # Preserve group-restricted elements in Studio with studio_groups metadata
        saved_groups = []
        for node in tree.xpath("//*[@groups]"):
            grp_val = node.attrib.get("groups")
            if grp_val:
                node.attrib["studio_groups"] = grp_val
                saved_groups.append((node, grp_val))
                del node.attrib["groups"]
        res = super()._postprocess_access_rights(tree)
        for node, grp_val in saved_groups:
            node.attrib["groups"] = grp_val
        return res

    def _compute_normalized_xpath_diff(self, base_tree, target_tree):
        """Compute minimal clean `<xpath>` instructions transforming base_tree -> target_tree."""
        data_root = etree.Element("data")

        def diff_element(b_el, t_el):
            # 1. Attribute updates
            changed_attrs = {}
            for k, v in t_el.attrib.items():
                if k.startswith("data-studio-") or k == "studio_key":
                    continue
                if b_el.attrib.get(k) != v:
                    changed_attrs[k] = v
            removed_attrs = [
                k
                for k in b_el.attrib
                if not k.startswith("data-studio-") and k != "studio_key" and k not in t_el.attrib
            ]
            if changed_attrs or removed_attrs:
                locator = _node_xpath_locator(b_el, base_tree)
                if locator:
                    xp = etree.SubElement(data_root, "xpath", expr=locator, position="attributes")
                    for k, v in changed_attrs.items():
                        attr_el = etree.SubElement(xp, "attribute", name=k)
                        attr_el.text = v
                    for k in removed_attrs:
                        etree.SubElement(xp, "attribute", name=k)

            # 2. Match keyed children using studio_key
            b_children = [c for c in b_el if isinstance(c.tag, str)]
            t_children = [c for c in t_el if isinstance(c.tag, str)]
            b_by_key = {
                c.get("studio_key"): (i, c) for i, c in enumerate(b_children) if c.get("studio_key")
            }
            t_keys = {c.get("studio_key") for c in t_children if c.get("studio_key")}

            # Deletions
            for c in b_children:
                k = c.get("studio_key")
                if k and k not in t_keys:
                    locator = _node_xpath_locator(c, base_tree)
                    if locator:
                        etree.SubElement(data_root, "xpath", expr=locator, position="replace")

            # Common surviving order -> LIS determines unmoved anchors
            common_in_t = []
            for idx_t, tc in enumerate(t_children):
                tk = tc.get("studio_key")
                if tk and tk in b_by_key:
                    common_in_t.append((idx_t, b_by_key[tk][0], tk, b_by_key[tk][1], tc))
            kept_pos = _lis_indices([row[1] for row in common_in_t])
            anchored_t_indices = {common_in_t[p][0] for p in kept_pos}

            # Recurse into surviving matched nodes
            for _idx_t, _idx_b, _tk, bc, tc in common_in_t:
                diff_element(bc, tc)

            # Insert new or moved nodes relative to nearest anchor
            parent_locator = _node_xpath_locator(b_el, base_tree)
            for idx_t, tc in enumerate(t_children):
                if idx_t in anchored_t_indices:
                    continue
                tk = tc.get("studio_key")
                is_moved = bool(tk and tk in b_by_key)
                # Find closest preceding anchor
                anchor_expr = None
                position = "inside"
                for back in range(idx_t - 1, -1, -1):
                    if back in anchored_t_indices:
                        bk = t_children[back].get("studio_key")
                        anchor_expr = _node_xpath_locator(b_by_key[bk][1], base_tree)
                        position = "after"
                        break
                if not anchor_expr:
                    for fwd in range(idx_t + 1, len(t_children)):
                        if fwd in anchored_t_indices:
                            fk = t_children[fwd].get("studio_key")
                            anchor_expr = _node_xpath_locator(b_by_key[fk][1], base_tree)
                            position = "before"
                            break
                if not anchor_expr:
                    anchor_expr = parent_locator
                    position = "inside"
                if not anchor_expr:
                    continue

                xp = _append_merged_xpath(
                    data_root, etree.Element("xpath", expr=anchor_expr, position=position)
                )
                if is_moved:
                    src_expr = _node_xpath_locator(b_by_key[tk][1], base_tree)
                    if src_expr:
                        etree.SubElement(xp, "xpath", expr=src_expr, position="move")
                else:
                    clean_copy = copy.deepcopy(tc)
                    for el in clean_copy.iter():
                        if isinstance(el.tag, str):
                            el.attrib.pop("studio_key", None)
                    xp.append(clean_copy)

        diff_element(base_tree, target_tree)
        return data_root

    def normalize(self):
        """Normalize a Studio extension view into clean minimal XPath specs (R3)."""
        self.ensure_one()
        if not self.inherit_id or not self.arch_db:
            return self.arch_db
        try:
            # Build the parent arch WITHOUT this Studio extension view: the parent's
            # combined arch normally already includes this view, so re-applying our
            # own specs on top would duplicate them (and fail on fields we created).
            base_arch = self.inherit_id.with_context(
                studio_exclude_view_ids=(self.id,)
            ).get_combined_arch()
            base_tree = etree.fromstring(base_arch.encode("utf-8"))
            # Assign synthetic keys on base tree
            keyed_base = copy.deepcopy(base_tree)
            for idx, el in enumerate(keyed_base.iter()):
                if isinstance(el.tag, str):
                    el.set("studio_key", f"k{idx}")
            specs_tree = _merge_studio_specs(etree.fromstring(self.arch_db.encode("utf-8")))
            # Apply specs one by one on top of the clean base: identical repeated
            # specs are collapsed, and stale specs that no longer locate a node in
            # the parent are dropped from the canonical output.
            modified_tree = copy.deepcopy(keyed_base)
            seen_specs = set()
            dropped = False
            for spec in _iter_studio_specs(specs_tree):
                spec_key = etree.tostring(spec, encoding="unicode")
                if spec_key in seen_specs:
                    dropped = True
                    continue
                seen_specs.add(spec_key)
                wrapper = etree.Element("data")
                wrapper.append(copy.deepcopy(spec))
                try:
                    modified_tree = super().apply_inheritance_specs(modified_tree, wrapper)
                except Exception as spec_err:
                    dropped = True
                    _logger.info(
                        "Dropping stale Studio spec during normalize for view %s: %s",
                        self.id,
                        spec_err,
                    )
            diff_data = self._compute_normalized_xpath_diff(keyed_base, modified_tree)
            if len(diff_data) == 0:
                if dropped:
                    # Every spec was stale or duplicate: canonical form is an empty arch.
                    candidate_arch = "<data/>\n"
                    with self.env.cr.savepoint():
                        self.with_context(studio=True).write({"arch_db": candidate_arch})
                    return candidate_arch
                return self.arch_db
            candidate_arch = etree.tostring(diff_data, encoding="unicode", pretty_print=True)
            # Validate candidate before replacing
            with self.env.cr.savepoint():
                self.with_context(studio=True).write({"arch_db": candidate_arch})
            return candidate_arch
        except Exception as err:
            self.invalidate_recordset(["arch_db"])
            _logger.info("Keeping unnormalized Studio arch for view %s: %s", self.id, err)
            return self.arch_db

    def copy_qweb_template(self, new_key=None):
        self.ensure_one()
        suffix = uuid.uuid4().hex[:6]
        target_key = new_key or f"{self.key or 'web_studio.report'}_{suffix}"
        copied = self.with_context(studio=True).copy(
            {
                "name": _("%s (Copy)", self.name),
                "key": target_key,
            }
        )
        return copied

    @api.model
    def _get_qweb_xpath_diff(self, old_arch, new_arch):
        """Produce a clean QWeb `<data>` inheritance diff replacing root body."""
        try:
            old_tree = etree.fromstring(old_arch.encode("utf-8"))
            new_tree = etree.fromstring(new_arch.encode("utf-8"))
        except etree.XMLSyntaxError as err:
            raise ValidationError(_("Invalid QWeb template XML: %s", err)) from err
        data_el = etree.Element("data")
        xp = etree.SubElement(data_el, "xpath", expr=f"/{old_tree.tag}", position="replace")
        xp.append(new_tree)
        return etree.tostring(data_el, encoding="unicode", pretty_print=True)
