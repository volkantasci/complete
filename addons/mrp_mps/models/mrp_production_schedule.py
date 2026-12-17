# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Master Production Schedule header model and period evaluation engine."""
import math
from collections import defaultdict
from datetime import datetime, time

from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare, float_round

from .res_company import (
    DISPLAY_PREFIX,
    PERIOD_SELECTION,
    ROW_DISPLAY_FLAGS,
)

MONTH_NAMES = [
    'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
]


def format_period_label(start, stop, scale):
    """Human readable column header for a period span."""
    if scale == 'year':
        return str(start.year)
    if scale == 'month':
        month = MONTH_NAMES[start.month - 1]
        return f'{month} {start.year}'
    if scale == 'week':
        iso = start.isocalendar()
        end_month = MONTH_NAMES[stop.month - 1]
        return f'Week {iso[1]} ({start.day}-{stop.day}/{end_month})'
    return f'{start.day} {MONTH_NAMES[start.month - 1]}'


class MpsProductionSchedule(models.Model):
    _name = 'mrp.production.schedule'
    _inherit = ['stock.replenish.mixin']
    _description = 'Master Production Schedule Entry'
    _order = 'warehouse_id, mps_sequence, product_id'

    forecast_ids = fields.One2many(
        comodel_name='mrp.product.forecast',
        inverse_name='production_schedule_id',
        string='Cell Overrides',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product',
        required=True,
        index=True,
        ondelete='cascade',
    )
    product_tmpl_id = fields.Many2one(
        related='product_id.product_tmpl_id',
        string='Product Template',
        store=True,
        readonly=True,
    )
    product_category_id = fields.Many2one(
        related='product_tmpl_id.categ_id',
        string='Product Category',
        store=True,
        readonly=True,
    )
    uom_id = fields.Many2one(
        related='product_id.uom_id',
        string='Unit of Measure',
        readonly=True,
    )
    warehouse_id = fields.Many2one(
        comodel_name='stock.warehouse',
        string='Production Warehouse',
        required=True,
        default=lambda self: self._default_warehouse_id(),
        check_company=True,
        index=True,
    )
    route_id = fields.Many2one(
        comodel_name='stock.route',
        string='Route',
        compute='_compute_route_and_supplier',
        store=True,
        readonly=True,
        check_company=True,
    )
    route_id_placeholder = fields.Char(
        string='Default Route',
        compute='_compute_route_id_placeholder',
    )
    specified_route_id = fields.Many2one(
        comodel_name='stock.route',
        string='Specific Route',
        check_company=True,
        help='Route forced by the planner instead of the product default.',
    )
    is_manufacture_route = fields.Boolean(
        string='Manufacture Route',
        compute='_compute_is_manufacture_route',
    )
    supplier_id = fields.Many2one(
        comodel_name='product.supplierinfo',
        string='Vendor',
        compute='_compute_route_and_supplier',
        store=True,
        readonly=False,
    )
    forecast_target_qty = fields.Float(
        string='Safety Stock Target',
        digits='Product Unit',
        default=0.0,
        help='Minimum stock target to hold at the end of each period.',
    )
    min_to_replenish_qty = fields.Float(
        string='Minimum to Replenish',
        digits='Product Unit',
        default=0.0,
        help='Floor applied when a replenishment is required.',
    )
    replenish_trigger = fields.Selection(
        selection=[
            ('manual', 'Manual'),
            ('automated', 'Automated'),
            ('never', 'Never'),
        ],
        string='Replenishment Trigger',
        required=True,
        default='manual',
    )
    replenish_state = fields.Selection(
        selection=[
            ('to_replenish', 'To Replenish'),
            ('under_replenishment', 'Replenishment Too Low'),
            ('excessive_replenishment', 'Replenishment Too High'),
            ('low_forecast', 'Forecast Too Low'),
        ],
        string='Replenishment State',
        compute='_compute_replenish_state',
        search='_search_replenish_state',
    )
    mps_sequence = fields.Integer(
        string='Sequence',
        default=10,
        index=True,
        help='BoM hierarchy depth so finished goods display above components.',
    )
    is_indirect = fields.Boolean(
        string='Indirect Demand',
        default=False,
        help='Schedule driven by demand of a parent product BoM.',
    )

    _warehouse_product_ref_uniq = models.Constraint(
        'unique (warehouse_id, product_id)',
        'A production schedule already exists for this product in this warehouse.',
    )

    def _uom_rounding_digits(self):
        return self.env['decimal.precision'].precision_get('Product Unit')

    @api.model
    def _default_warehouse_id(self):
        warehouses = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)],
            limit=1,
        )
        if not warehouses:
            raise UserError(
                _('You need to create a warehouse for company %s first.')
                % self.env.company.display_name
            )
        return warehouses

    @api.depends('specified_route_id', 'product_id', 'allowed_route_ids', 'company_id')
    def _compute_route_and_supplier(self):
        for schedule in self:
            product = schedule.product_id
            route = schedule.specified_route_id
            if not route:
                candidates = schedule.allowed_route_ids & product.route_ids
                route = candidates[:1]
            if not route:
                route = product.route_ids[:1]
            schedule.route_id = route
            if not schedule.supplier_id:
                schedule.supplier_id = product.seller_ids[:1]

    @api.depends('route_id', 'product_id', 'warehouse_id', 'company_id')
    def _compute_route_id_placeholder(self):
        for schedule in self:
            fallback = schedule._get_default_route()
            schedule.route_id_placeholder = fallback.display_name or ''

    @api.depends('route_id.rule_ids.action')
    def _compute_is_manufacture_route(self):
        for schedule in self:
            schedule.is_manufacture_route = any(
                rule.action == 'manufacture'
                for rule in schedule.route_id.rule_ids
            )

    def _get_default_route(self):
        """Pick the most natural fallback route for replenishment."""
        self.ensure_one()
        routes = (
            self.allowed_route_ids | self.product_id.route_ids
        ) & self.warehouse_id.route_ids
        if self.bom_id and self.bom_id.type != 'phantom':
            manufacture = routes.filtered(
                lambda r: any(
                    rule.action == 'manufacture' for rule in r.rule_ids
                )
            )
            if manufacture:
                return manufacture[:1]
        if self.product_id.seller_ids:
            buy = routes.filtered(
                lambda r: any(rule.action == 'buy' for rule in r.rule_ids)
            )
            if buy:
                return buy[:1]
        pull = routes.filtered(
            lambda r: any(
                rule.action in ('pull', 'pull_push') for rule in r.rule_ids
            )
        )
        return pull[:1] or routes[:1]

    @api.depends('forecast_target_qty')
    def _compute_replenish_state(self):
        for schedule in self:
            schedule.replenish_state = False

    @api.model
    def _search_replenish_state(self, operator, value):
        values = [value] if isinstance(value, str) else list(value or [])
        if operator not in ('=', 'in'):
            return [('id', '=', 0)]
        schedules = self.search([])
        matches = set()
        for schedule in schedules:
            state = schedule._get_virtual_replenish_state()
            if state in values:
                matches.add(schedule.id)
        return [('id', 'in', list(matches))]

    def _get_virtual_replenish_state(self):
        self.ensure_one()
        state = self.get_production_schedule_view_state()
        rows = (state.get(self.id) or {}).get('rows', [])
        if any(row.get('to_correct') for row in rows):
            return 'excessive_replenishment'
        if any(row.get('to_relaunch') for row in rows):
            return 'under_replenishment'
        if any(
            row.get('to_replenish') or row.get('forced_replenish')
            for row in rows
        ):
            return 'to_replenish'
        if any(row.get('forecast_low') for row in rows):
            return 'low_forecast'
        return False

    # ------------------------------------------------------------------
    # BoM hierarchy helpers
    # ------------------------------------------------------------------
    def _bom_depth(self, cache=None):
        cache = {} if cache is None else cache
        result = {}
        for schedule in self:
            product = schedule.product_id
            if product.id in cache:
                result[schedule.id] = cache[product.id]
                continue
            depth = 0
            parent_boms = self.env['mrp.bom'].search([
                ('bom_line_ids.product_id', '=', product.id),
                ('active', '=', True),
                ('company_id', 'in', [False, schedule.company_id.id]),
            ])
            for parent_bom in parent_boms:
                parent_product = (
                    parent_bom.product_id
                    or parent_bom.product_tmpl_id.product_variant_ids[:1]
                )
                if parent_product and parent_product.id != product.id:
                    depth = max(depth, 1)
            cache[product.id] = depth
            result[schedule.id] = depth
        return result

    def _assign_mps_sequence(self):
        """Order schedules by their BoM nesting level."""
        if not self:
            return True
        all_schedules = self.search([])
        products = all_schedules.product_id
        boms = self.env['mrp.bom'].search([
            ('active', '=', True),
            '|',
            ('product_id', 'in', products.ids),
            '&',
            ('product_id', '=', False),
            ('product_tmpl_id', 'in', products.product_tmpl_id.ids),
        ])
        parent_of = {}
        for bom in boms:
            comp_ids = bom.bom_line_ids.product_id.ids
            for comp_id in comp_ids:
                if comp_id:
                    parent_of.setdefault(comp_id, set())
                    parent_of[comp_id].add(bom.id)
        bom_by_id = {bom.id: bom for bom in boms}
        depth_cache = {}

        def depth_of(product, guard):
            if product.id in depth_cache:
                return depth_cache[product.id]
            if product.id in guard:
                return 0
            guard.add(product.id)
            depth = 0
            for bom_id in parent_of.get(product.id, ()):
                bom = bom_by_id[bom_id]
                parent_product = (
                    bom.product_id
                    or bom.product_tmpl_id.product_variant_ids[:1]
                )
                if parent_product and parent_product.id != product.id:
                    depth = max(depth, 1 + depth_of(parent_product, guard))
            guard.discard(product.id)
            depth_cache[product.id] = depth
            return depth

        for schedule in self:
            schedule.mps_sequence = 10 + depth_of(schedule.product_id, set())
        return True

    def _find_child_schedule(self, product, warehouse, company):
        return self.search([
            ('product_id', '=', product.id),
            ('warehouse_id', '=', warehouse.id),
            ('company_id', '=', company.id),
        ], limit=1)

    def _explode_bom_schedules(self):
        """Create missing indirect schedules for storable BoM components."""
        created = self.browse()
        parents = self.filtered(
            lambda s: s.bom_id and s.bom_id.type != 'phantom'
        )
        for schedule in parents:
            queue = [schedule.bom_id]
            seen_boms = set()
            while queue:
                current_bom = queue.pop(0)
                if current_bom.id in seen_boms:
                    continue
                seen_boms.add(current_bom.id)
                for line in current_bom.bom_line_ids:
                    component = line.product_id
                    if not component.is_storable:
                        continue
                    child = schedule._find_child_schedule(
                        component,
                        schedule.warehouse_id,
                        schedule.company_id,
                    )
                    child_bom = self.env['mrp.bom']._bom_find(
                        component,
                        company_id=schedule.company_id.id,
                    ).get(component)
                    if not child:
                        vals = {
                            'product_id': component.id,
                            'warehouse_id': schedule.warehouse_id.id,
                            'company_id': schedule.company_id.id,
                            'is_indirect': True,
                            'replenish_trigger': 'manual',
                        }
                        if child_bom:
                            vals['bom_id'] = child_bom.id
                        child = self.with_context(
                            mps_no_explode=True
                        ).create(vals)
                        created |= child
                    elif child_bom and not child.bom_id:
                        child.write({'bom_id': child_bom.id})
                    if child_bom and child_bom.type == 'normal':
                        queue.append(child_bom)
            (created | schedule)._assign_mps_sequence()
        return created

    @api.model_create_multi
    def create(self, vals_list):
        normalized = []
        reused = self.browse()
        for vals in vals_list:
            vals = dict(vals)
            product_id = vals.get('product_id')
            warehouse_id = vals.get('warehouse_id')
            company_id = vals.get('company_id') or self.env.company.id
            vals['company_id'] = company_id
            if (
                vals.get('bom_id')
                and product_id
                and warehouse_id
                and isinstance(product_id, int)
            ):
                existing = self.search([
                    ('product_id', '=', product_id),
                    ('warehouse_id', '=', warehouse_id),
                    ('company_id', '=', company_id),
                ], limit=1)
                if existing:
                    existing.write({'bom_id': vals['bom_id']})
                    reused |= existing
                    continue
            normalized.append(vals)
        records = (
            super().create(normalized) if normalized else self.browse()
        )
        all_records = records | reused
        if records:
            records._assign_mps_sequence()
        if all_records and not self.env.context.get('mps_no_explode'):
            all_records._explode_bom_schedules()
        return all_records

    def _lead_time_days(self):
        self.ensure_one()
        bom = self.bom_id
        if not bom:
            bom = self.env['mrp.bom']._bom_find(
                self.product_id, company_id=self.company_id.id
            ).get(self.product_id)
        if bom and self.is_manufacture_route:
            return int(bom.produce_delay or 0)
        seller = self.supplier_id or self.product_id.seller_ids[:1]
        if seller:
            return int(seller.delay or 0)
        if bom:
            return int(bom.produce_delay or 0)
        return 0

    def _get_inventory_at_start(self, first_start):
        """Reconstruct the stock on hand at the first period start."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        stock_location = self.warehouse_id.lot_stock_id
        product = self.product_id.with_context(location=stock_location.id)
        qty_now = product.qty_available
        if first_start >= today:
            return qty_now
        moves = self.env['stock.move'].search([
            ('product_id', '=', self.product_id.id),
            ('state', '=', 'done'),
            '|',
            ('location_id', 'child_of', stock_location.id),
            ('location_dest_id', 'child_of', stock_location.id),
        ])
        delta = 0.0
        for move in moves:
            done_day = self._move_effective_date(move)
            if not done_day or done_day < first_start or done_day > today:
                continue
            qty = move.uom_id._compute_quantity(move.quantity, self.uom_id)
            if move.location_dest_id._child_of(stock_location):
                delta += qty
            if move.location_id._child_of(stock_location):
                delta -= qty
        return qty_now - delta

    @api.model
    def _move_effective_date(self, move):
        if move.state == 'done':
            if move.picking_id and move.picking_id.date_done:
                return fields.Date.to_date(move.picking_id.date_done)
            if move.date:
                return fields.Date.to_date(move.date)
        if move.date:
            return fields.Date.to_date(move.date)
        return False

    def _fetch_schedule_moves(self, horizon_start, horizon_stop):
        """Fetch stock moves and draft RFQ lines over a horizon."""
        self.ensure_one()
        start_dt = datetime.combine(horizon_start, time.min)
        stop_day = horizon_stop + relativedelta(days=1)
        stop_dt = datetime.combine(stop_day, time.min)
        wh_view = self.warehouse_id.view_location_id
        move_domain = [
            ('product_id', '=', self.product_id.id),
            (
                'state',
                'in',
                [
                    'confirmed',
                    'waiting',
                    'assigned',
                    'partially_available',
                    'done',
                ],
            ),
            ('date', '>=', start_dt),
            ('date', '<', stop_dt),
            '|',
            ('location_id', 'child_of', wh_view.id),
            ('location_dest_id', 'child_of', wh_view.id),
        ]
        moves = self.env['stock.move'].search(move_domain)
        rfq_lines = self.env['purchase.order.line'].search([
            ('product_id', '=', self.product_id.id),
            ('order_id.state', 'in', ['draft', 'sent', 'to approve']),
            ('order_id.company_id', '=', self.company_id.id),
            ('date_planned', '>=', start_dt),
            ('date_planned', '<', stop_dt),
        ])
        return moves, rfq_lines

    def _bucket_quantities(self, spans, moves, rfq_lines):
        """Distribute fetched moves into period buckets for incoming and outgoing."""
        self.ensure_one()
        wh_view = self.warehouse_id.view_location_id
        incoming = [0.0] * len(spans)
        outgoing = [0.0] * len(spans)
        for move in moves:
            day = self._move_effective_date(move)
            idx = self._bucket_index(spans, day)
            if idx is None:
                continue
            qty = move.uom_id._compute_quantity(
                move.product_uom_qty, self.uom_id
            )
            src_internal = (
                move.location_id.usage == 'internal'
                and move.location_id._child_of(wh_view)
            )
            dest_internal = (
                move.location_dest_id.usage == 'internal'
                and move.location_dest_id._child_of(wh_view)
            )
            dest_demand = move.location_dest_id.usage in (
                'customer',
                'production',
            )
            src_demand = move.location_id.usage in (
                'supplier',
                'production',
                'transit',
            )
            if dest_internal and not src_internal and src_demand:
                incoming[idx] += qty
            if src_internal and dest_demand:
                outgoing[idx] += qty
        for line in rfq_lines:
            day = fields.Date.to_date(line.date_planned)
            idx = self._bucket_index(spans, day)
            if idx is None:
                continue
            line_qty = line.uom_id._compute_quantity(
                line.product_uom_qty, self.uom_id
            )
            incoming[idx] += line_qty
        return incoming, outgoing

    @api.model
    def _bucket_index(self, spans, day):
        if not day:
            return None
        for index, (start, stop) in enumerate(spans):
            if start <= day <= stop:
                return index
        return None

    def _get_incoming_qty(self, start, stop):
        self.ensure_one()
        moves, rfqs = self._fetch_schedule_moves(start, stop)
        incoming, _outgoing = self._bucket_quantities(
            [(start, stop)], moves, rfqs
        )
        return incoming[0]

    def _get_outgoing_qty(self, start, stop, years_ago=0):
        self.ensure_one()
        shifted_start = start - relativedelta(years=years_ago)
        shifted_stop = stop - relativedelta(years=years_ago)
        moves, _rfqs = self._fetch_schedule_moves(shifted_start, shifted_stop)
        _incoming, outgoing = self._bucket_quantities(
            [(shifted_start, shifted_stop)], moves, []
        )
        return outgoing[0]

    def _get_forecast_cells(self, spans):
        """Aggregate persisted forecast rows into period cells."""
        self.ensure_one()
        cells = [
            {
                'forecast_qty': 0.0,
                'replenish_qty': 0.0,
                'replenish_qty_updated': False,
                'procurement_launched': False,
            }
            for _span in spans
        ]
        for row in self.forecast_ids:
            idx = self._bucket_index(spans, row.date)
            if idx is None:
                continue
            cell = cells[idx]
            cell['forecast_qty'] += row.forecast_qty
            if row.replenish_qty_updated:
                cell['replenish_qty'] = row.replenish_qty
                cell['replenish_qty_updated'] = True
            if row.procurement_launched:
                cell['procurement_launched'] = True
        return cells

    def _get_replenish_qty(self, after_forecast_qty):
        """Compute replenishment quantity for remaining stock after forecast."""
        self.ensure_one()
        digits = self._uom_rounding_digits()
        optimal_qty = self.forecast_target_qty - after_forecast_qty
        if float_compare(optimal_qty, 0.0, precision_digits=digits) <= 0:
            return 0.0
        bom = self.bom_id
        if not bom:
            bom = self.env['mrp.bom']._bom_find(
                self.product_id, company_id=self.company_id.id
            ).get(self.product_id)
        if bom and bom.enable_batch_size and bom.batch_size > 0:
            batch = bom.uom_id._compute_quantity(
                bom.batch_size, self.uom_id, round=False
            )
            if batch > 0:
                optimal_qty = math.ceil(optimal_qty / batch - 1e-9) * batch
        if optimal_qty < self.min_to_replenish_qty:
            optimal_qty = self.min_to_replenish_qty
        return float_round(
            optimal_qty, precision_digits=digits, rounding_method='HALF-UP'
        )

    def _get_forecasts_state(
        self, period_start, incoming_qty, replenish_qty, launched, lead_deadline
    ):
        """Classify one forecast cell into action states."""
        self.ensure_one()
        digits = self._uom_rounding_digits()
        needs = (
            float_compare(replenish_qty, incoming_qty, precision_digits=digits)
            > 0
        )
        excess = (
            float_compare(incoming_qty, replenish_qty, precision_digits=digits)
            > 0
            and incoming_qty > 0
        )
        within_lead = period_start <= lead_deadline
        state = {
            'to_launch': False,
            'to_relaunch': False,
            'to_correct': False,
            'launched': False,
            'to_replenish': False,
            'forced_replenish': False,
        }
        if excess:
            state['to_correct'] = True
        elif needs:
            if launched:
                state['to_relaunch'] = True
            elif within_lead:
                state['to_launch'] = True
        elif replenish_qty > 0 and incoming_qty > 0:
            if launched or within_lead:
                state['launched'] = True
        can_order = self.replenish_trigger != 'never'
        state['to_replenish'] = bool(
            can_order and needs and not launched and within_lead
        )
        state['forced_replenish'] = bool(
            can_order and needs and not launched
        )
        return state

    def _get_indirect_demand_order(self):
        """Return schedules ordered parents before children."""
        schedules = self
        links = schedules._get_indirect_demand_tree()
        parents_of = defaultdict(set)
        for parent_id, entries in links.items():
            for entry in entries:
                parents_of[entry['child'].id].add(parent_id)
        ordered = []
        remaining = set(schedules.ids)
        while remaining:
            ready = [
                sid
                for sid in remaining
                if not (parents_of[sid] & remaining)
            ]
            if not ready:
                ready = [min(remaining)]
            ready.sort(
                key=lambda sid: (
                    schedules.browse(sid).mps_sequence,
                    schedules.browse(sid).product_id.id,
                )
            )
            for sid in ready:
                ordered.append(sid)
                remaining.discard(sid)
        return schedules.browse(ordered)

    def _get_indirect_demand_ratio_mps(self, bom, bom_line):
        """Ratio of component quantity per unit of the finished product."""
        self.ensure_one()
        bom_qty = bom.uom_id._compute_quantity(
            bom.product_qty, self.uom_id, round=False
        )
        if not bom_qty:
            return 0.0
        line_qty = bom_line.uom_id._compute_quantity(
            bom_line.product_qty,
            bom_line.product_id.uom_id,
            round=False,
        )
        return line_qty / bom_qty

    def _get_indirect_demand_tree(self):
        """Map each parent schedule id to its BoM-linked child schedules."""
        schedules = self
        by_product = {
            (s.product_id.id, s.warehouse_id.id, s.company_id.id): s
            for s in schedules
        }
        tree = defaultdict(list)
        for parent in schedules:
            bom = parent.bom_id
            if not bom:
                continue
            for line in bom.bom_line_ids:
                component = line.product_id
                if not component.is_storable:
                    continue
                key = (
                    component.id,
                    parent.warehouse_id.id,
                    parent.company_id.id,
                )
                child = by_product.get(key)
                if not child or child.id == parent.id:
                    continue
                shift_days = max(
                    int(bom.produce_delay or 0)
                    - int(bom.days_to_prepare_mo or 0),
                    0,
                )
                ratio = parent._get_indirect_demand_ratio_mps(bom, line)
                tree[parent.id].append({
                    'child': child,
                    'bom': bom,
                    'bom_line': line,
                    'ratio': ratio,
                    'shift_days': shift_days,
                })
        return tree

    def _shift_target_index(self, spans, day, today):
        if day < today:
            day = today
        idx = self._bucket_index(spans, day)
        if idx is None:
            if spans and day < spans[0][0]:
                return 0
            if spans and day > spans[-1][1]:
                return len(spans) - 1
            return 0
        return idx

    def get_production_schedule_view_state(
        self, period_scale=None, use_all_schedules=False
    ):
        """Evaluate schedule rows, indirect demand propagation and cell states."""
        records = self.search([]) if use_all_schedules else self
        if not records:
            return {}
        company = self.env.company
        spans = company._get_date_range(force_period=period_scale)
        today = fields.Date.context_today(self)
        ordered = records._get_indirect_demand_order()
        links = records._get_indirect_demand_tree()
        span_count = len(spans)
        indirect_forecast = {
            sid: [0.0] * span_count for sid in records.ids
        }
        indirect_actual = {sid: [0.0] * span_count for sid in records.ids}
        horizon_start = spans[0][0] - relativedelta(years=2)
        horizon_stop = spans[-1][1]
        result = {}
        for schedule in ordered:
            digits = schedule._uom_rounding_digits()
            cells = schedule._get_forecast_cells(spans)
            moves, rfq_lines = schedule._fetch_schedule_moves(
                horizon_start, horizon_stop
            )
            incoming, outgoing = schedule._bucket_quantities(
                spans, moves, rfq_lines
            )
            year1, year2 = [], []
            for start, stop in spans:
                for target, years in ((year1, 1), (year2, 2)):
                    shifted = (
                        start - relativedelta(years=years),
                        stop - relativedelta(years=years),
                    )
                    _inc, out = schedule._bucket_quantities(
                        [shifted], moves, []
                    )
                    target.append(out[0])
            lead_deadline = today + relativedelta(
                days=schedule._lead_time_days()
            )
            starting0 = schedule._get_inventory_at_start(spans[0][0])
            rows = []
            previous_ending = starting0
            force_applied = False
            for index, (start, stop) in enumerate(spans):
                cell = cells[index]
                starting = starting0 if index == 0 else previous_ending
                forecast_qty = cell['forecast_qty']
                indirect_qty = indirect_forecast[schedule.id][index]
                total_demand = forecast_qty + indirect_qty
                after_forecast = starting - total_demand
                computed_replenish = schedule._get_replenish_qty(
                    after_forecast
                )
                if cell['replenish_qty_updated']:
                    replenish_qty = cell['replenish_qty']
                    replenish_updated = True
                else:
                    replenish_qty = computed_replenish
                    replenish_updated = False
                state = schedule._get_forecasts_state(
                    start,
                    incoming[index],
                    replenish_qty,
                    cell['procurement_launched'],
                    lead_deadline,
                )
                if state['forced_replenish'] and not force_applied:
                    force_applied = True
                elif state['forced_replenish']:
                    state['forced_replenish'] = False
                incoming_for_stock = max(incoming[index], replenish_qty)
                ending_stock = starting + incoming_for_stock - total_demand
                atp = (
                    starting
                    + incoming_for_stock
                    - outgoing[index]
                    - indirect_actual[schedule.id][index]
                )
                previous_ending = float_round(
                    ending_stock, precision_digits=digits
                )
                forecast_low = (
                    total_demand > 0
                    and starting + incoming[index] < forecast_qty
                )
                scale = period_scale or company.manufacturing_period
                rows.append({
                    'date_index': index,
                    'date_start': fields.Date.to_string(start),
                    'date_stop': fields.Date.to_string(stop),
                    'period_label': format_period_label(
                        start, stop, scale
                    ),
                    'starting_inventory_qty': float_round(
                        starting, precision_digits=digits
                    ),
                    'forecast_qty': forecast_qty,
                    'indirect_demand_qty': float_round(
                        indirect_qty, precision_digits=digits
                    ),
                    'incoming_qty': float_round(
                        incoming[index], precision_digits=digits
                    ),
                    'outgoing_qty': float_round(
                        outgoing[index], precision_digits=digits
                    ),
                    'indirect_outgoing_qty': float_round(
                        indirect_actual[schedule.id][index],
                        precision_digits=digits,
                    ),
                    'outgoing_qty_year_minus_1': float_round(
                        year1[index], precision_digits=digits
                    ),
                    'outgoing_qty_year_minus_2': float_round(
                        year2[index], precision_digits=digits
                    ),
                    'replenish_qty': replenish_qty,
                    'computed_replenish_qty': computed_replenish,
                    'replenish_qty_updated': replenish_updated,
                    'safety_stock_qty': previous_ending,
                    'forecasted_stock_qty': previous_ending,
                    'available_to_promise_qty': float_round(
                        atp, precision_digits=digits
                    ),
                    'forecast_low': forecast_low,
                    **state,
                })
            result[schedule.id] = {
                'id': schedule.id,
                'product_id': [
                    schedule.product_id.id,
                    schedule.product_id.display_name,
                ],
                'product_name': schedule.product_id.display_name,
                'product_tmpl_id': schedule.product_tmpl_id.id,
                'product_category_id': schedule.product_category_id.id,
                'uom_id': [schedule.uom_id.id, schedule.uom_id.name],
                'uom_rounding': 10 ** (-schedule._uom_rounding_digits()),
                'warehouse_id': [
                    schedule.warehouse_id.id,
                    schedule.warehouse_id.name,
                ],
                'company_id': [
                    schedule.company_id.id,
                    schedule.company_id.name,
                ],
                'route_id': schedule.route_id.id,
                'route_name': schedule.route_id.display_name or '',
                'route_id_placeholder': schedule.route_id_placeholder,
                'specified_route_id': schedule.specified_route_id.id,
                'bom_id': schedule.bom_id.id,
                'bom_name': schedule.bom_id.display_name or '',
                'is_manufacture_route': schedule.is_manufacture_route,
                'supplier_id': schedule.supplier_id.id,
                'supplier_name': (
                    schedule.supplier_id.partner_id.display_name or ''
                ),
                'forecast_target_qty': schedule.forecast_target_qty,
                'min_to_replenish_qty': schedule.min_to_replenish_qty,
                'replenish_trigger': schedule.replenish_trigger,
                'is_indirect': schedule.is_indirect,
                'mps_sequence': schedule.mps_sequence,
                'rows': rows,
            }
            for entry in links.get(schedule.id, []):
                child = entry['child']
                shift = entry['shift_days']
                ratio = entry['ratio']
                for index, (start, _stop) in enumerate(spans):
                    target_day = start - relativedelta(days=shift)
                    target_index = schedule._shift_target_index(
                        spans, target_day, today
                    )
                    replenish_part = rows[index]['replenish_qty'] * ratio
                    indirect_forecast[child.id][target_index] += (
                        replenish_part
                    )
                    outgoing_part = rows[index]['outgoing_qty'] * ratio
                    indirect_actual[child.id][target_index] += outgoing_part
        return result

    @api.model
    def get_mps_view_state(
        self, domain=None, offset=0, limit=None, period_scale=None
    ):
        """Workspace entry returning grid metadata and schedule ids."""
        company = self.env.company
        domain = list(domain or [])
        domain = [('company_id', 'in', self.env.companies.ids)] + domain
        schedule_model = self.search(domain)
        ordered = self._sort_for_grid(schedule_model)
        total = len(ordered)
        limited = ordered
        if offset:
            limited = limited[int(offset):]
        if limit is not None:
            limited = limited[:int(limit)]
        scale = period_scale or company.manufacturing_period
        spans = company._get_date_range(force_period=scale)
        dates = [
            {
                'date_index': index,
                'date_start': fields.Date.to_string(start),
                'date_stop': fields.Date.to_string(stop),
                'label': format_period_label(start, stop, scale),
                'period': scale,
            }
            for index, (start, stop) in enumerate(spans)
        ]
        groups = {
            flag: bool(getattr(company, DISPLAY_PREFIX + flag))
            for flag, _label, _default in ROW_DISPLAY_FLAGS
        }
        return {
            'dates': dates,
            'production_schedule_ids': limited.ids,
            'manufacturing_period': company.manufacturing_period,
            'default_period': scale,
            'manufacturing_period_types': [
                {'value': key, 'name': label}
                for key, label in PERIOD_SELECTION
            ],
            'company_id': company.id,
            'groups': groups,
            'count': total,
        }

    @api.model
    def _sort_for_grid(self, schedules):
        return schedules.sorted(
            lambda s: (s.warehouse_id.id, s.mps_sequence, s.product_id.id)
        )

    # ------------------------------------------------------------------
    # Inline cell editing
    # ------------------------------------------------------------------
    def _period_row_for_index(self, date_index, period_scale=False):
        self.ensure_one()
        spans = self.company_id._get_date_range(
            force_period=period_scale or None
        )
        if date_index < 0 or date_index >= len(spans):
            return None
        return spans[date_index]

    def _get_or_create_forecast_row(self, target_date, values=None):
        self.ensure_one()
        row = self.forecast_ids.filtered(lambda r: r.date == target_date)[:1]
        if row:
            if values:
                row.write(values)
            return row
        vals = {'production_schedule_id': self.id, 'date': target_date}
        if values:
            vals.update(values)
        return self.env['mrp.product.forecast'].create(vals)

    def set_forecast_qty(self, date_index, quantity, period_scale=False):
        """Set the direct forecast total for one period."""
        self.ensure_one()
        period = self._period_row_for_index(int(date_index), period_scale)
        if not period:
            return False
        start, stop = period
        digits = self._uom_rounding_digits()
        today = fields.Date.context_today(self)
        rows = self.forecast_ids.filtered(lambda r: start <= r.date <= stop)
        current = sum(rows.mapped('forecast_qty'))
        delta = quantity - current
        if float_compare(delta, 0.0, precision_digits=digits) == 0:
            return True
        if delta > 0:
            inside = start <= today <= stop
            target = max(start, today) if inside else start
            existing = rows.filtered(lambda r: r.date == target)
            base = existing[:1].forecast_qty or 0.0
            self._get_or_create_forecast_row(
                target, {'forecast_qty': base + delta}
            )
            return True
        remaining = -delta
        for row in rows.sorted(lambda r: r.date, reverse=True):
            if remaining <= 0:
                break
            take = min(row.forecast_qty, remaining)
            new_qty = row.forecast_qty - take
            remaining -= take
            removable = (
                float_compare(new_qty, 0.0, precision_digits=digits) <= 0
                and not row.replenish_qty_updated
                and not row.procurement_launched
                and row.replenish_qty == 0
            )
            if removable:
                row.unlink()
            else:
                row.write({'forecast_qty': new_qty})
        return True

    def set_replenish_qty(self, date_index, quantity, period_scale=False):
        """Manual replenishment override for a single period."""
        self.ensure_one()
        period = self._period_row_for_index(int(date_index), period_scale)
        if not period:
            return False
        start, stop = period
        today = fields.Date.context_today(self)
        inside = start <= today <= stop
        target = max(start, today) if inside else start
        self._get_or_create_forecast_row(
            target,
            {'replenish_qty': quantity, 'replenish_qty_updated': True},
        )
        return True

    def remove_replenish_qty(self, date_index, period_scale=False):
        """Return a period to automatic replenishment computation."""
        self.ensure_one()
        period = self._period_row_for_index(int(date_index), period_scale)
        if not period:
            return False
        start, stop = period
        rows = self.forecast_ids.filtered(lambda r: start <= r.date <= stop)
        rows.write({'replenish_qty': 0.0, 'replenish_qty_updated': False})
        return True

    # ------------------------------------------------------------------
    # Replenishment execution
    # ------------------------------------------------------------------
    def _get_procurement_location(self):
        self.ensure_one()
        return self.warehouse_id.lot_stock_id

    def _prepare_procurement_values(self, period_start):
        self.ensure_one()
        route = self.route_id or self.specified_route_id
        values = {
            'warehouse_id': self.warehouse_id,
            'date_planned': datetime.combine(period_start, time.min),
            'date_deadline': period_start,
            'route_ids': route,
        }
        if self.bom_id:
            values['bom_id'] = self.bom_id
        if self.supplier_id:
            values['supplierinfo_id'] = self.supplier_id
        return values

    def _kit_component_procurements(self, kit_bom, qty, period_start):
        """Build procurements for kit components not scheduled in MPS."""
        self.ensure_one()
        procurements = []
        explode_qty = self.uom_id._compute_quantity(
            qty, kit_bom.uom_id, round=False
        )
        _boms, lines = kit_bom.explode(self.product_id, explode_qty)
        location = self._get_procurement_location()
        for bom_line, data in lines:
            component = bom_line.product_id
            if not component.is_storable:
                continue
            existing = self.search([
                ('product_id', '=', component.id),
                ('warehouse_id', '=', self.warehouse_id.id),
                ('company_id', '=', self.company_id.id),
            ], limit=1)
            if existing:
                continue
            qty_need = data['qty']
            values = {
                'warehouse_id': self.warehouse_id,
                'date_planned': datetime.combine(period_start, time.min),
                'date_deadline': period_start,
            }
            procurements.append(
                self.env['stock.rule'].Procurement(
                    component,
                    qty_need,
                    component.uom_id,
                    location,
                    component.display_name,
                    'MPS',
                    self.company_id,
                    values,
                )
            )
        return procurements

    def _get_cells_for_replenish(self, based_on_lead_time):
        self.ensure_one()
        state = self.get_production_schedule_view_state()
        rows = (state.get(self.id) or {}).get('rows', [])
        if based_on_lead_time:
            return [
                row
                for row in rows
                if row['to_replenish']
                and row['replenish_qty'] > row['incoming_qty']
            ]
        selected = []
        for row in rows:
            if (
                row['forced_replenish']
                and row['replenish_qty'] > row['incoming_qty']
            ):
                selected.append(row)
                break
        return selected

    def _mark_launched(self, period_start, period_stop):
        self.ensure_one()
        today = fields.Date.context_today(self)
        inside = period_start <= today <= period_stop
        target = max(period_start, today) if inside else period_start
        row = self.forecast_ids.filtered(lambda r: r.date == target)[:1]
        if row:
            row.write({'procurement_launched': True})
        else:
            self.env['mrp.product.forecast'].create({
                'production_schedule_id': self.id,
                'date': target,
                'procurement_launched': True,
            })

    def action_replenish(self, based_on_lead_time=False):
        """Create replenishment documents for the selected schedule rows."""
        today = fields.Date.context_today(self)
        for schedule in self:
            if schedule.replenish_trigger == 'never':
                continue
            rows = schedule._get_cells_for_replenish(based_on_lead_time)
            if not rows:
                continue
            rule_env = self.env['stock.rule'].with_context(
                skip_lead_time=True,
                manual_replenishment=True,
                planned_date=today,
            )
            digits = schedule._uom_rounding_digits()
            for row in rows:
                period_start = fields.Date.to_date(row['date_start'])
                period_stop = fields.Date.to_date(row['date_stop'])
                qty = row['replenish_qty'] - row['incoming_qty']
                if float_compare(qty, 0.0, precision_digits=digits) <= 0:
                    continue
                bom = schedule.bom_id
                if bom and bom.type == 'phantom':
                    procurements = schedule._kit_component_procurements(
                        bom, qty, period_start
                    )
                else:
                    values = schedule._prepare_procurement_values(
                        period_start
                    )
                    procurements = [
                        self.env['stock.rule'].Procurement(
                            schedule.product_id,
                            qty,
                            schedule.uom_id,
                            schedule._get_procurement_location(),
                            schedule.product_id.display_name,
                            'MPS',
                            schedule.company_id,
                            values,
                        )
                    ]
                if procurements:
                    rule_env.run(procurements)
                schedule._mark_launched(period_start, period_stop)
        return True

    @api.model
    def action_cron_replenish(self):
        schedules = self.search([('replenish_trigger', '=', 'automated')])
        if schedules:
            schedules.action_replenish(based_on_lead_time=True)
        return True

    @api.model
    def get_impacted_schedule(self, domain=False):
        """Return ids of parent and child BoM-linked schedules matching a domain."""
        seed = self.search(domain) if domain else self
        if not seed:
            return []
        all_schedules = self.search([])
        links = all_schedules._get_indirect_demand_tree()
        linked = set(seed.ids)
        changed = True
        while changed:
            changed = False
            for parent_id, entries in links.items():
                if parent_id in linked:
                    for entry in entries:
                        if entry['child'].id not in linked:
                            linked.add(entry['child'].id)
                            changed = True
                elif any(
                    entry['child'].id in linked for entry in entries
                ):
                    linked.add(parent_id)
                    changed = True
        return list(linked)

    # ------------------------------------------------------------------
    # Drill-down actions
    # ------------------------------------------------------------------
    def _outgoing_picking_ids(self, date_start, date_stop):
        self.ensure_one()
        start = fields.Date.to_date(date_start)
        stop = fields.Date.to_date(date_stop)
        wh_view = self.warehouse_id.view_location_id
        moves = self.env['stock.move'].search([
            ('product_id', '=', self.product_id.id),
            ('state', '!=', 'cancel'),
            ('location_id', 'child_of', wh_view.id),
            ('location_dest_id.usage', 'in', ['customer', 'production']),
        ])
        pickings = self.env['stock.picking']
        for move in moves:
            day = self._move_effective_date(move)
            if day and start <= day <= stop and move.picking_id:
                pickings |= move.picking_id
        return pickings

    def action_open_actual_demand_details(
        self, period_display, date_start, date_stop
    ):
        self.ensure_one()
        pickings = self._outgoing_picking_ids(date_start, date_stop)
        name = _('Actual Demand %(period)s (%(start)s - %(stop)s)') % {
            'period': period_display,
            'start': date_start,
            'stop': date_stop,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', pickings.ids)],
            'target': 'current',
        }

    def _incoming_details(self, date_start, date_stop):
        self.ensure_one()
        start = fields.Date.to_date(date_start)
        stop = fields.Date.to_date(date_stop)
        wh_view = self.warehouse_id.view_location_id
        moves = self.env['stock.move'].search([
            ('product_id', '=', self.product_id.id),
            (
                'state',
                'in',
                [
                    'confirmed',
                    'waiting',
                    'assigned',
                    'partially_available',
                    'done',
                ],
            ),
            ('location_dest_id', 'child_of', wh_view.id),
            (
                'location_id.usage',
                'in',
                ['supplier', 'production', 'transit'],
            ),
        ])
        matching_moves = self.env['stock.move']
        for move in moves:
            day = self._move_effective_date(move)
            if day and start <= day <= stop:
                matching_moves |= move
        rfq_lines = self.env['purchase.order.line'].search([
            ('product_id', '=', self.product_id.id),
            ('order_id.state', 'in', ['draft', 'sent', 'to approve']),
            ('order_id.company_id', '=', self.company_id.id),
            (
                'order_id.picking_type_id.warehouse_id',
                '=',
                self.warehouse_id.id,
            ),
        ])
        matching_lines = self.env['purchase.order.line']
        for line in rfq_lines:
            if not line.date_planned:
                continue
            day = fields.Date.to_date(line.date_planned)
            if start <= day <= stop:
                matching_lines |= line
        return matching_moves, matching_lines

    def action_open_actual_replenishment_details(
        self, period_display, date_start, date_stop
    ):
        self.ensure_one()
        moves, rfq_lines = self._incoming_details(date_start, date_stop)
        pattern = _(
            'Actual Replenishment %(product)s %(period)s (%(start)s - %(stop)s)'
        )
        title = pattern % {
            'product': self.product_id.display_name,
            'period': period_display,
            'start': date_start,
            'stop': date_stop,
        }
        wizard = self.env['mrp.mps.forecast.details'].create({
            'move_ids': [(6, 0, moves.ids)],
            'purchase_order_line_ids': [(6, 0, rfq_lines.ids)],
            'name': title,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': 'mrp.mps.forecast.details',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
        }

    @api.model
    def get_import_templates(self):
        return [{
            'label': _('Import Template for Master Production Schedule'),
            'template': '/mrp_mps/static/xls/mps_import_template.xlsx',
        }]