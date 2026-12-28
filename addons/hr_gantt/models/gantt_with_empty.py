# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.orm.domains import DomainAnd, DomainBool, DomainCondition, DomainNot, DomainOr

# operators that compare a many2one with a name rather than with ids
_NAME_OPERATORS = frozenset((
    'like', 'not like', 'ilike', 'not ilike', '=like', '=ilike', 'not =like', 'not =ilike',
))
_RELATION_TYPES = ('many2one', 'one2many', 'many2many')


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def _hrg_relation_leaf(self, condition, field_name):
        """The leaf of ``condition`` on the related model, or ``None`` when it is not about it."""
        head, _dot, rest = condition.field_expr.partition('.')
        operator, value = condition.operator, condition.value
        if head == field_name:
            if rest:
                return Domain(rest, operator, value)
            if operator in ('any', 'not any'):
                inner = Domain(value)
                return inner if operator == 'any' else ~inner
            if operator in _NAME_OPERATORS:
                return Domain('display_name', operator, value)
            return Domain('id', operator, value)
        field = self._fields.get(head)
        related = getattr(field, 'related', None)
        if isinstance(related, str) and related.startswith(field_name + '.'):
            path = related[len(field_name) + 1:]
            return Domain(f'{path}.{rest}' if rest else path, operator, value)
        return None

    @api.model
    def _hrg_walk(self, node, field_name, negate=False):
        """``(domain on the related model or None, whether a condition was dropped)``.

        Negations are moved down to the single conditions (a negated "and" is an "or" of
        negated parts and the other way round). A condition that cannot be converted is
        dropped: that leaves its enclosing operator unchanged (true inside an "and",
        false inside an "or"), so a dropped part is simply left out of its operator. An
        operator none of whose conditions can be converted says nothing about the
        related record and is dropped as a whole (``None``), for its own parent. This is
        needed by the browser's own period condition (A54, M68): an "or" of two attendance
        conditions would otherwise be false inside an "and" and empty every row of a period
        with no open-attendance branch, such as the future week of 13 to 19 December.
        """
        if isinstance(node, DomainBool):
            return (~node if negate else node), False
        if isinstance(node, DomainCondition):
            leaf = self._hrg_relation_leaf(node, field_name)
            if leaf is None:
                return None, True
            return (~leaf if negate else leaf), False
        if isinstance(node, DomainNot):
            return self._hrg_walk(node.child, field_name, not negate)
        if isinstance(node, (DomainAnd, DomainOr)):
            parts = [self._hrg_walk(child, field_name, negate) for child in node.children]
            kept = [part for part, _dropped in parts if part is not None]
            dropped = any(dropped for _part, dropped in parts)
            if not kept:
                return None, True
            as_and = isinstance(node, DomainAnd) != negate
            return (Domain.AND(kept) if as_and else Domain.OR(kept)), dropped
        return None, True

    @api.model
    def _hrg_related_domain(self, domain, field_name):
        """``domain`` turned into a domain of the model that ``field_name`` points to."""
        converted, _dropped = self._hrg_walk(Domain(domain or []), field_name)
        return list(Domain.TRUE if converted is None else converted)

    @api.model
    def _hrg_concerns_only(self, domain, field_name):
        """Whether every leaf of ``domain`` is about the related record of ``field_name``."""
        return not self._hrg_walk(Domain(domain or []), field_name)[1]

    @api.model
    def _hrg_parent_path(self, field_name, parent_field, related_model):
        """The path of ``parent_field`` read on ``related_model`` (R3), or ``None``.

        Follow the related chain of ``parent_field`` on the view's model: when a hop reaches
        the displayed field ``field_name``, what follows it is kept (for example a manager
        field defined as a related to the employee's parent); a field that is not related keeps
        the field itself. The related model must carry the resulting (stored) field; otherwise
        the helper falls back to the plain data call.
        """
        field = self._fields.get(parent_field)
        if field is None:
            return None
        candidate = None
        parts = [parent_field]
        for _hop in range(12):
            head = parts[0]
            if head == field_name:
                candidate = '.'.join(parts[1:])
                break
            current = self._fields.get(head)
            if current is None or current.type not in _RELATION_TYPES:
                return None
            related = getattr(current, 'related', None)
            if not isinstance(related, str) or not related:
                # a plain relation: the field itself is read on the related model
                candidate = '.'.join(parts) if head == parent_field else None
                break
            chain = related.split('.')
            if len(chain) > 1 and chain[0] == field_name:
                candidate = '.'.join(chain[1:] + parts[1:])
                break
            parts = chain + parts[1:]
        if not candidate:
            return None
        # the parent may be a non-stored related or computed field on the related model (the
        # employee's department is such a field): it is read and searched through its own
        # implementation; the ordering skips it when it is not stored (see _hrg_parent_order)
        if related_model._fields.get(candidate.split('.')[0]) is None:
            return None
        return candidate

    @api.model
    def _hrg_parent_paths(self, groupby, related_model):
        """``{parent field: path}`` on ``related_model``, or ``None`` for the fallback (R3)."""
        field_name = groupby[-1]
        paths = {}
        for parent_field in groupby[:-1]:
            path = self._hrg_parent_path(field_name, parent_field, related_model)
            if not path:
                return None
            paths[parent_field] = path
        return paths

    @api.model
    def _hrg_parent_values(self, related_record, parent_fields, parent_paths):
        """The value of each parent field of ``related_record``, as the engine expects it."""
        values = {}
        for parent_field in parent_fields:
            path = parent_paths.get(parent_field)
            if not path:
                continue
            target = related_record
            for hop in path.split('.'):
                target = target[hop] if target else False
            if target and getattr(target, '_name', None):
                values[parent_field] = (target.id, target.display_name)
            else:
                values[parent_field] = target or False
        return values

    @api.model
    def _hrg_parent_order(self, related_model, parent_fields, parent_paths):
        """The search order: parent group values first, tie-broken by identity (R3)."""
        order = []
        for parent_field in parent_fields:
            path = parent_paths.get(parent_field)
            if not path:
                continue
            field = related_model._fields.get(path.split('.')[0])
            if field is None or not field.store:
                # a non-stored parent (a related or computed field) has no SQL column to order by
                continue
            order.append(path)
            if field.type == 'many2one':
                order.append(f'{path}.id')
        default = related_model._order
        if default:
            order.append(default)
        return ', '.join(order) if order else None

    @api.model
    def _get_gantt_data_with_empty(
        self, domain, groupby, read_specification, limit=None, offset=0,
        unavailability_fields=None, progress_bar_fields=None,
        start_date=None, stop_date=None, scale=None,
    ):
        """Like ``get_gantt_data``, with a group for every matching related record (R3)."""
        groupby = list(groupby or [])
        if not groupby:
            raise UserError(_("The helper needs a grouping field."))
        field_name = groupby[-1]
        field = self._fields.get(field_name)
        if field is None or field.type not in _RELATION_TYPES:
            raise UserError(_("The grouping field must be a relation to another model."))
        if not start_date or not stop_date:
            raise UserError(_("The data call needs the period it is made for."))
        self.check_access('read')

        related_model = self.env[field.comodel_name]
        parent_fields = groupby[:-1]
        parent_paths = self._hrg_parent_paths(groupby, related_model)
        if parent_paths is None:
            # a parent field the related model does not carry: the plain data call keeps only
            # the related records that have records of the period
            return super().get_gantt_data(
                domain, groupby, read_specification, limit=limit, offset=offset,
                unavailability_fields=unavailability_fields,
                progress_bar_fields=progress_bar_fields,
                start_date=start_date, stop_date=stop_date, scale=scale)

        # the user's search, the period and the read rule are joined first, then turned into
        # conditions on the related records (R9 point 1); the related records are searched
        # with the user's own rights: their rules (multi-company among them) apply
        wanted = Domain(domain or []) & self._access_domain('read')
        converted, _dropped = self._hrg_walk(wanted, field_name)
        converted = Domain.TRUE if converted is None else converted
        if any(c.field_expr.split('.')[0] == 'active' for c in converted.iter_conditions()):
            related = related_model.with_context(active_test=False)
        else:
            related = related_model.with_context(active_test=True)
        order = self._hrg_parent_order(related_model, parent_fields, parent_paths)
        page = related.search(converted, offset=offset or 0, limit=limit, order=order)
        length = related.search_count(converted)

        records = self.search(Domain(domain or []) & Domain(field_name, 'in', page.ids))
        # one group per related record of the page, in the page's order; all records of a
        # displayed value (merged across groups that share it) belong to its group
        by_value = {}
        for record in records:
            for related_item in record[field_name]:
                related_id = related_item.id
                by_value.setdefault(related_id, [])
                if record.id not in by_value[related_id]:
                    by_value[related_id].append(record.id)
        groups = []
        seen = set()
        for item in page:
            if item.id in seen:
                continue
            seen.add(item.id)
            group = {field_name: (item.id, item.display_name)}
            group.update(self._hrg_parent_values(item, parent_fields, parent_paths))
            group['__record_ids'] = by_value.get(item.id, [])
            groups.append(group)

        start = fields.Datetime.to_datetime(start_date)
        stop = fields.Datetime.to_datetime(stop_date)
        return {
            'groups': groups,
            'records': records.with_context(active_test=False).web_read(read_specification),
            'length': length,
            'unavailabilities': {
                name: self._gantt_unavailability(
                    name, self._tl_group_value_ids(groups, name), start, stop, scale)
                for name in unavailability_fields or ()
            },
            'progress_bars': {
                name: self._gantt_progress_bar(
                    name, self._tl_group_value_ids(groups, name), start, stop)
                for name in progress_bar_fields or ()
            },
        }
