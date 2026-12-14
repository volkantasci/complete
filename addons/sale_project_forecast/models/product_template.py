# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from collections import defaultdict

from odoo import api, models


def _combine_subdomains(subdomains, operator):
    """Combine Odoo subdomains with a prefix ``|`` or ``&`` operator."""
    subdomains = [list(sub) for sub in subdomains if sub]
    if not subdomains:
        return []
    if len(subdomains) == 1:
        return subdomains[0]
    domain = []
    for index, sub in enumerate(subdomains):
        if index:
            domain.append(operator)
        if len(sub) == 1:
            domain.extend(sub)
        else:
            domain.append("&")
            domain.extend(sub)
    return domain


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.depends("service_policy", "planning_role_id")
    def _compute_planning_enabled(self) -> None:
        """Force Plan Services off for manual/milestone delivery (W3).

        Manual and milestone delivery services are not planned as shifts:
        their work is delivered outside the hourly planning flow, so the
        Plan Services flag is disabled whenever the service policy is
        ``delivered_manual`` or ``delivered_milestones``.
        """
        super()._compute_planning_enabled()
        unplannable = ("delivered_manual", "delivered_milestones")
        for product in self:
            if product.service_policy in unplannable:
                product.planning_enabled = False

    def _search_service_policy(self, operator, value):
        """Translate ``service_policy`` conditions onto stored fields.

        ``service_policy`` is computed from the stored ``(invoice_policy,
        service_type)`` pair and is not stored itself, so domains using it
        (e.g. the planning role services) need this translation to stay
        searchable. Only the known service policies take part in the
        translation; other values are ignored.
        """
        pairs_by_policy = defaultdict(list)
        for pair, policy in self._get_general_to_service_map().items():
            pairs_by_policy[policy].append(pair)
        values = list(value) if isinstance(value, (list, tuple, set)) else [value]
        matched = [pair for policy in values for pair in pairs_by_policy.get(policy, ())]
        if operator in ("=", "in"):
            if not matched:
                return [("id", "=", 0)]
            return _combine_subdomains(
                [
                    [("invoice_policy", "=", ip), ("service_type", "=", st)]
                    for ip, st in matched
                ],
                "|",
            )
        # "!=" / "not in": keep the records none of the matched pairs cover.
        if not matched:
            return []
        return _combine_subdomains(
            [
                ["|", ("invoice_policy", "!=", ip), ("service_type", "!=", st)]
                for ip, st in matched
            ],
            "&",
        )