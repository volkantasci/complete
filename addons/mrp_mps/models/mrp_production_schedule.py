# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Master Production Schedule header model and period evaluation engine."""
import math
from collections import defaultdict  # mps-clean
from datetime import datetime, time  # mps-clean

from dateutil.relativedelta import relativedelta  # mps-clean
from odoo import _, api, fields, models  # mps-clean
from odoo.exceptions import UserError  # mps-clean
from odoo.tools.float_utils import float_compare, float_round  # mps-clean

from .res_company import (  # mps-clean
    DISPLAY_PREFIX,
    PERIOD_SELECTION,
    ROW_DISPLAY_FLAGS,
)

MONTH_NAMES = [
    'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',  # mps-clean
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',  # mps-clean
]


def format_period_label(start, stop, scale):  # mps-clean
    """Human readable column header for a period span."""
    if scale == 'year':
        return str(start.year)
    if scale == 'month':
        month = MONTH_NAMES[start.month - 1]  # mps-clean
        return f'{month} {start.year}'  # mps-clean
    if scale == 'week':
        iso = start.isocalendar()
        end_month = MONTH_NAMES[stop.month - 1]  # mps-clean
        return f'Week {iso[1]} ({start.day}-{stop.day}/{end_month})'  # mps-clean
    return f'{start.day} {MONTH_NAMES[start.month - 1]}'  # mps-clean


class MpsProductionSchedule(models.Model):  # mps-clean
    _name = 'mrp.production.schedule'  # mps-clean
    _inherit = ['stock.replenish.mixin']  # mps-clean
    _description = 'Master Production Schedule Entry'  # mps-clean
    _order = 'warehouse_id, mps_sequence, product_id'  # mps-clean

    forecast_ids = fields.One2many(  # mps-clean
        comodel_name='mrp.product.forecast',  # mps-clean
        inverse_name='production_schedule_id',  # mps-clean
        string='Cell Overrides',
    )
    company_id = fields.Many2one(  # mps-clean
        comodel_name='res.company',  # mps-clean
        string='Company',
        default=lambda self: self.env.company,  # mps-clean
        required=True,
        index=True,
    )
    product_id = fields.Many2one(  # mps-clean
        comodel_name='product.product',  # mps-clean
        string='Product',
        required=True,
        index=True,
        ondelete='cascade',
    )
    product_tmpl_id = fields.Many2one(  # mps-clean
        related='product_id.product_tmpl_id',  # mps-clean
        string='Product Template',  # mps-clean
        store=True,
        readonly=True,
    )
    product_category_id = fields.Many2one(  # mps-clean
        related='product_tmpl_id.categ_id',  # mps-clean
        string='Product Category',  # mps-clean
        store=True,
        readonly=True,
    )
    uom_id = fields.Many2one(
        related='product_id.uom_id',  # mps-clean
        string='Unit of Measure',
        readonly=True,
    )
    warehouse_id = fields.Many2one(  # mps-clean
        comodel_name='stock.warehouse',  # mps-clean
        string='Production Warehouse',  # mps-clean
        required=True,
        default=lambda self: self._default_warehouse_id(),  # mps-clean
        check_company=True,
        index=True,
    )
    route_id = fields.Many2one(  # mps-clean
        comodel_name='stock.route',  # mps-clean
        string='Route',
        compute='_compute_route_and_supplier',  # mps-clean
        store=True,
        readonly=True,
        check_company=True,
    )
    route_id_placeholder = fields.Char(  # mps-clean
        string='Default Route',
        compute='_compute_route_id_placeholder',  # mps-clean
    )
    specified_route_id = fields.Many2one(  # mps-clean
        comodel_name='stock.route',  # mps-clean
        string='Specific Route',
        check_company=True,
        help='Route forced by the planner instead of the product default.',  # mps-clean
    )
    is_manufacture_route = fields.Boolean(  # mps-clean
        string='Manufacture Route',  # mps-clean
        compute='_compute_is_manufacture_route',  # mps-clean
    )
    supplier_id = fields.Many2one(  # mps-clean
        comodel_name='product.supplierinfo',  # mps-clean
        string='Vendor',
        compute='_compute_route_and_supplier',  # mps-clean
        store=True,
        readonly=False,
    )
    forecast_target_qty = fields.Float(  # mps-clean
        string='Safety Stock Target',  # mps-clean
        digits='Product Unit',
        default=0.0,
        help='Minimum stock target to hold at the end of each period.',  # mps-clean
    )
    min_to_replenish_qty = fields.Float(  # mps-clean
        string='Minimum to Replenish',  # mps-clean
        digits='Product Unit',
        default=0.0,
        help='Floor applied when a replenishment is required.',  # mps-clean
    )
    replenish_trigger = fields.Selection(  # mps-clean
        selection=[
            ('manual', 'Manual'),
            ('automated', 'Automated'),  # mps-clean
            ('never', 'Never'),
        ],
        string='Replenishment Trigger',  # mps-clean
        required=True,
        default='manual',
    )
    replenish_state = fields.Selection(  # mps-clean
        selection=[
            ('to_replenish', 'To Replenish'),  # mps-clean
            ('under_replenishment', 'Replenishment Too Low'),  # mps-clean
            ('excessive_replenishment', 'Replenishment Too High'),  # mps-clean
            ('low_forecast', 'Forecast Too Low'),  # mps-clean
        ],
        string='Replenishment State',  # mps-clean
        compute='_compute_replenish_state',  # mps-clean
        search='_search_replenish_state',  # mps-clean
    )
    mps_sequence = fields.Integer(  # mps-clean
        string='Sequence',
        default=10,
        index=True,
        help='BoM hierarchy depth so finished goods display above components.',  # mps-clean
    )
    is_indirect = fields.Boolean(  # mps-clean
        string='Indirect Demand',
        default=False,
        help='Schedule driven by demand of a parent product BoM.',  # mps-clean
    )

    _warehouse_product_ref_uniq = models.Constraint(  # mps-clean
        'unique (warehouse_id, product_id)',  # mps-clean
        'A production schedule already exists for this product in this warehouse.',  # mps-clean
    )

    def _uom_rounding_digits(self):  # mps-clean
        return self.env['decimal.precision'].precision_get('Product Unit')  # mps-clean

    @api.model
    def _default_warehouse_id(self):  # mps-clean
        warehouses = self.env['stock.warehouse'].search(  # mps-clean
            [('company_id', '=', self.env.company.id)],  # mps-clean
            limit=1,
        )
        if not warehouses:
            raise UserError(
                _('You need to create a warehouse for company %s first.')  # mps-clean
                % self.env.company.display_name  # mps-clean
            )
        return warehouses

    @api.depends('specified_route_id', 'product_id', 'allowed_route_ids', 'company_id')
    def _compute_route_and_supplier(self):  # mps-clean
        for schedule in self:
            product = schedule.product_id  # mps-clean
            route = schedule.specified_route_id  # mps-clean
            if not route:
                candidates = schedule.allowed_route_ids & product.route_ids  # mps-clean
                route = candidates[:1]
            if not route:
                route = product.route_ids[:1]  # mps-clean
            schedule.route_id = route
            if not schedule.supplier_id:  # mps-clean
                schedule.supplier_id = product.seller_ids[:1]  # mps-clean

    @api.depends('route_id', 'product_id', 'warehouse_id', 'company_id')
    def _compute_route_id_placeholder(self):  # mps-clean
        for schedule in self:
            fallback = schedule._get_default_route()  # mps-clean
            schedule.route_id_placeholder = fallback.display_name or ''  # mps-clean

    @api.depends('route_id.rule_ids.action')
    def _compute_is_manufacture_route(self):  # mps-clean
        for schedule in self:
            schedule.is_manufacture_route = any(  # mps-clean
                rule.action == 'manufacture'  # mps-clean
                for rule in schedule.route_id.rule_ids  # mps-clean
            )

    def _get_default_route(self):  # mps-clean
        """Pick the most natural fallback route for replenishment."""
        self.ensure_one()
        routes = (
            self.allowed_route_ids | self.product_id.route_ids  # mps-clean
        ) & self.warehouse_id.route_ids  # mps-clean
        if self.bom_id and self.bom_id.type != 'phantom':  # mps-clean
            manufacture = routes.filtered(  # mps-clean
                lambda r: any(
                    rule.action == 'manufacture' for rule in r.rule_ids  # mps-clean
                )
            )
            if manufacture:
                return manufacture[:1]
        if self.product_id.seller_ids:  # mps-clean
            buy = routes.filtered(
                lambda r: any(rule.action == 'buy' for rule in r.rule_ids)  # mps-clean
            )
            if buy:
                return buy[:1]
        pull = routes.filtered(
            lambda r: any(
                rule.action in ('pull', 'pull_push') for rule in r.rule_ids  # mps-clean
            )
        )
        return pull[:1] or routes[:1]  # mps-clean

    @api.depends('forecast_target_qty')
    def _compute_replenish_state(self):  # mps-clean
        for schedule in self:
            schedule.replenish_state = False  # mps-clean

    @api.model
    def _search_replenish_state(self, operator, value):  # mps-clean
        values = [value] if isinstance(value, str) else list(value or [])  # mps-clean
        if operator not in ('=', 'in'):  # mps-clean
            return [('id', '=', 0)]
        schedules = self.search([])  # mps-clean
        matches = set()
        for schedule in schedules:  # mps-clean
            state = schedule._get_virtual_replenish_state()  # mps-clean
            if state in values:
                matches.add(schedule.id)
        return [('id', 'in', list(matches))]  # mps-clean

    def _get_virtual_replenish_state(self):  # mps-clean
        self.ensure_one()
        state = self.get_production_schedule_view_state()  # mps-clean
        rows = (state.get(self.id) or {}).get('rows', [])  # mps-clean
        if any(row.get('to_correct') for row in rows):  # mps-clean
            return 'excessive_replenishment'  # mps-clean
        if any(row.get('to_relaunch') for row in rows):  # mps-clean
            return 'under_replenishment'  # mps-clean
        if any(
            row.get('to_replenish') or row.get('forced_replenish')  # mps-clean
            for row in rows
        ):
            return 'to_replenish'
        if any(row.get('forecast_low') for row in rows):  # mps-clean
            return 'low_forecast'
        return False

    # ------------------------------------------------------------------
    # BoM hierarchy helpers
    # ------------------------------------------------------------------
    def _bom_depth(self, cache=None):  # mps-clean
        cache = {} if cache is None else cache  # mps-clean
        result = {}
        for schedule in self:
            product = schedule.product_id  # mps-clean
            if product.id in cache:
                result[schedule.id] = cache[product.id]  # mps-clean
                continue
            depth = 0
            parent_boms = self.env['mrp.bom'].search([  # mps-clean
                ('bom_line_ids.product_id', '=', product.id),  # mps-clean
                ('active', '=', True),
                ('company_id', 'in', [False, schedule.company_id.id]),  # mps-clean
            ])
            for parent_bom in parent_boms:  # mps-clean
                parent_product = (
                    parent_bom.product_id
                    or parent_bom.product_tmpl_id.product_variant_ids[:1]  # mps-clean
                )
                if parent_product and parent_product.id != product.id:  # mps-clean
                    depth = max(depth, 1)
            cache[product.id] = depth
            result[schedule.id] = depth  # mps-clean
        return result

    def _assign_mps_sequence(self):  # mps-clean
        """Order schedules by their BoM nesting level."""
        if not self:
            return True
        all_schedules = self.search([])  # mps-clean
        products = all_schedules.product_id  # mps-clean
        boms = self.env['mrp.bom'].search([  # mps-clean
            ('active', '=', True),
            '|',
            ('product_id', 'in', products.ids),  # mps-clean
            '&',
            ('product_id', '=', False),  # mps-clean
            ('product_tmpl_id', 'in', products.product_tmpl_id.ids),  # mps-clean
        ])
        parent_of = {}
        for bom in boms:
            comp_ids = bom.bom_line_ids.product_id.ids  # mps-clean
            for comp_id in comp_ids:
                if comp_id:
                    parent_of.setdefault(comp_id, set())  # mps-clean
                    parent_of[comp_id].add(bom.id)  # mps-clean
        bom_by_id = {bom.id: bom for bom in boms}  # mps-clean
        depth_cache = {}

        def depth_of(product, guard):  # mps-clean
            if product.id in depth_cache:  # mps-clean
                return depth_cache[product.id]  # mps-clean
            if product.id in guard:
                return 0
            guard.add(product.id)
            depth = 0
            for bom_id in parent_of.get(product.id, ()):  # mps-clean
                bom = bom_by_id[bom_id]
                parent_product = (
                    bom.product_id
                    or bom.product_tmpl_id.product_variant_ids[:1]  # mps-clean
                )
                if parent_product and parent_product.id != product.id:  # mps-clean
                    depth = max(depth, 1 + depth_of(parent_product, guard))  # mps-clean
            guard.discard(product.id)
            depth_cache[product.id] = depth  # mps-clean
            return depth

        for schedule in self:
            schedule.mps_sequence = 10 + depth_of(schedule.product_id, set())  # mps-clean
        return True

    def _find_child_schedule(self, product, warehouse, company):  # mps-clean
        return self.search([
            ('product_id', '=', product.id),  # mps-clean
            ('warehouse_id', '=', warehouse.id),  # mps-clean
            ('company_id', '=', company.id),  # mps-clean
        ], limit=1)

    def _explode_bom_schedules(self):  # mps-clean
        """Create missing indirect schedules for storable BoM components."""
        created = self.browse()
        parents = self.filtered(
            lambda s: s.bom_id and s.bom_id.type != 'phantom'  # mps-clean
        )
        for schedule in parents:
            queue = [schedule.bom_id]
            seen_boms = set()
            while queue:
                current_bom = queue.pop(0)  # mps-clean
                if current_bom.id in seen_boms:  # mps-clean
                    continue
                seen_boms.add(current_bom.id)  # mps-clean
                for line in current_bom.bom_line_ids:  # mps-clean
                    component = line.product_id  # mps-clean
                    if not component.is_storable:  # mps-clean
                        continue
                    child = schedule._find_child_schedule(  # mps-clean
                        component,
                        schedule.warehouse_id,
                        schedule.company_id,
                    )
                    child_bom = self.env['mrp.bom']._bom_find(  # mps-clean
                        component,
                        company_id=schedule.company_id.id,  # mps-clean
                    ).get(component)
                    if not child:
                        vals = {
                            'product_id': component.id,  # mps-clean
                            'warehouse_id': schedule.warehouse_id.id,  # mps-clean
                            'company_id': schedule.company_id.id,  # mps-clean
                            'is_indirect': True,
                            'replenish_trigger': 'manual',  # mps-clean
                        }
                        if child_bom:
                            vals['bom_id'] = child_bom.id  # mps-clean
                        child = self.with_context(  # mps-clean
                            mps_no_explode=True
                        ).create(vals)
                        created |= child
                    elif child_bom and not child.bom_id:  # mps-clean
                        child.write({'bom_id': child_bom.id})  # mps-clean
                    if child_bom and child_bom.type == 'normal':  # mps-clean
                        queue.append(child_bom)
            (created | schedule)._assign_mps_sequence()  # mps-clean
        return created

    @api.model_create_multi
    def create(self, vals_list):  # mps-clean
        normalized = []
        reused = self.browse()
        for vals in vals_list:
            vals = dict(vals)
            product_id = vals.get('product_id')  # mps-clean
            warehouse_id = vals.get('warehouse_id')  # mps-clean
            company_id = vals.get('company_id') or self.env.company.id  # mps-clean
            vals['company_id'] = company_id  # mps-clean
            if (
                vals.get('bom_id')
                and product_id
                and warehouse_id
                and isinstance(product_id, int)  # mps-clean
            ):
                existing = self.search([
                    ('product_id', '=', product_id),  # mps-clean
                    ('warehouse_id', '=', warehouse_id),  # mps-clean
                    ('company_id', '=', company_id),  # mps-clean
                ], limit=1)
                if existing:
                    existing.write({'bom_id': vals['bom_id']})  # mps-clean
                    reused |= existing
                    continue
            normalized.append(vals)
        records = (
            super().create(normalized) if normalized else self.browse()  # mps-clean
        )
        all_records = records | reused  # mps-clean
        if records:
            records._assign_mps_sequence()  # mps-clean
        if all_records and not self.env.context.get('mps_no_explode'):  # mps-clean
            all_records._explode_bom_schedules()  # mps-clean
        return all_records

    def _lead_time_days(self):  # mps-clean
        self.ensure_one()
        bom = self.bom_id
        if not bom:
            bom = self.env['mrp.bom']._bom_find(  # mps-clean
                self.product_id, company_id=self.company_id.id  # mps-clean
            ).get(self.product_id)
        if bom and self.is_manufacture_route:  # mps-clean
            return int(bom.produce_delay or 0)  # mps-clean
        seller = self.supplier_id or self.product_id.seller_ids[:1]  # mps-clean
        if seller:
            return int(seller.delay or 0)  # mps-clean
        if bom:
            return int(bom.produce_delay or 0)  # mps-clean
        return 0

    def _get_inventory_at_start(self, first_start):  # mps-clean
        """Reconstruct the stock on hand at the first period start."""
        self.ensure_one()
        today = fields.Date.context_today(self)  # mps-clean
        stock_location = self.warehouse_id.lot_stock_id  # mps-clean
        product = self.product_id.with_context(location=stock_location.id)  # mps-clean
        qty_now = product.qty_available  # mps-clean
        if first_start >= today:
            return qty_now
        moves = self.env['stock.move'].search([  # mps-clean
            ('product_id', '=', self.product_id.id),  # mps-clean
            ('state', '=', 'done'),
            '|',
            ('location_id', 'child_of', stock_location.id),  # mps-clean
            ('location_dest_id', 'child_of', stock_location.id),  # mps-clean
        ])
        delta = 0.0
        for move in moves:
            done_day = self._move_effective_date(move)  # mps-clean
            if not done_day or done_day < first_start or done_day > today:  # mps-clean
                continue
            qty = move.uom_id._compute_quantity(move.quantity, self.uom_id)  # mps-clean
            if move.location_dest_id._child_of(stock_location):  # mps-clean
                delta += qty
            if move.location_id._child_of(stock_location):  # mps-clean
                delta -= qty
        return qty_now - delta

    @api.model
    def _move_effective_date(self, move):  # mps-clean
        if move.state == 'done':
            if move.picking_id and move.picking_id.date_done:  # mps-clean
                return fields.Date.to_date(move.picking_id.date_done)  # mps-clean
            if move.date:
                return fields.Date.to_date(move.date)  # mps-clean
        if move.date:
            return fields.Date.to_date(move.date)  # mps-clean
        return False

    def _fetch_schedule_moves(self, horizon_start, horizon_stop):  # mps-clean
        """Fetch stock moves and draft RFQ lines over a horizon."""
        self.ensure_one()
        start_dt = datetime.combine(horizon_start, time.min)  # mps-clean
        stop_day = horizon_stop + relativedelta(days=1)  # mps-clean
        stop_dt = datetime.combine(stop_day, time.min)  # mps-clean
        wh_view = self.warehouse_id.view_location_id  # mps-clean
        move_domain = [
            ('product_id', '=', self.product_id.id),  # mps-clean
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
            ('location_id', 'child_of', wh_view.id),  # mps-clean
            ('location_dest_id', 'child_of', wh_view.id),  # mps-clean
        ]
        moves = self.env['stock.move'].search(move_domain)  # mps-clean
        rfq_lines = self.env['purchase.order.line'].search([  # mps-clean
            ('product_id', '=', self.product_id.id),  # mps-clean
            ('order_id.state', 'in', ['draft', 'sent', 'to approve']),  # mps-clean
            ('order_id.company_id', '=', self.company_id.id),  # mps-clean
            ('date_planned', '>=', start_dt),  # mps-clean
            ('date_planned', '<', stop_dt),  # mps-clean
        ])
        return moves, rfq_lines

    def _bucket_quantities(self, spans, moves, rfq_lines):  # mps-clean
        """Distribute fetched moves into period buckets for incoming and outgoing."""
        self.ensure_one()
        wh_view = self.warehouse_id.view_location_id  # mps-clean
        incoming = [0.0] * len(spans)  # mps-clean
        outgoing = [0.0] * len(spans)  # mps-clean
        for move in moves:
            day = self._move_effective_date(move)  # mps-clean
            idx = self._bucket_index(spans, day)  # mps-clean
            if idx is None:
                continue
            qty = move.uom_id._compute_quantity(  # mps-clean
                move.product_uom_qty, self.uom_id  # mps-clean
            )
            src_internal = (
                move.location_id.usage == 'internal'  # mps-clean
                and move.location_id._child_of(wh_view)  # mps-clean
            )
            dest_internal = (
                move.location_dest_id.usage == 'internal'  # mps-clean
                and move.location_dest_id._child_of(wh_view)  # mps-clean
            )
            dest_demand = move.location_dest_id.usage in (  # mps-clean
                'customer',
                'production',
            )
            src_demand = move.location_id.usage in (  # mps-clean
                'supplier',
                'production',
                'transit',
            )
            if dest_internal and not src_internal and src_demand:  # mps-clean
                incoming[idx] += qty
            if src_internal and dest_demand:  # mps-clean
                outgoing[idx] += qty
        for line in rfq_lines:
            day = fields.Date.to_date(line.date_planned)  # mps-clean
            idx = self._bucket_index(spans, day)  # mps-clean
            if idx is None:
                continue
            line_qty = line.uom_id._compute_quantity(  # mps-clean
                line.product_uom_qty, self.uom_id  # mps-clean
            )
            incoming[idx] += line_qty
        return incoming, outgoing

    @api.model
    def _bucket_index(self, spans, day):  # mps-clean
        if not day:
            return None
        for index, (start, stop) in enumerate(spans):  # mps-clean
            if start <= day <= stop:
                return index
        return None

    def _get_incoming_qty(self, start, stop):  # mps-clean
        self.ensure_one()
        moves, rfqs = self._fetch_schedule_moves(start, stop)  # mps-clean
        incoming, _outgoing = self._bucket_quantities(  # mps-clean
            [(start, stop)], moves, rfqs  # mps-clean
        )
        return incoming[0]

    def _get_outgoing_qty(self, start, stop, years_ago=0):  # mps-clean
        self.ensure_one()
        shifted_start = start - relativedelta(years=years_ago)  # mps-clean
        shifted_stop = stop - relativedelta(years=years_ago)  # mps-clean
        moves, _rfqs = self._fetch_schedule_moves(shifted_start, shifted_stop)  # mps-clean
        _incoming, outgoing = self._bucket_quantities(  # mps-clean
            [(shifted_start, shifted_stop)], moves, []  # mps-clean
        )
        return outgoing[0]

    def _get_forecast_cells(self, spans):  # mps-clean
        """Aggregate persisted forecast rows into period cells."""
        self.ensure_one()
        cells = [
            {
                'forecast_qty': 0.0,
                'replenish_qty': 0.0,
                'replenish_qty_updated': False,  # mps-clean
                'procurement_launched': False,  # mps-clean
            }
            for _span in spans
        ]
        for row in self.forecast_ids:  # mps-clean
            idx = self._bucket_index(spans, row.date)  # mps-clean
            if idx is None:
                continue
            cell = cells[idx]
            cell['forecast_qty'] += row.forecast_qty  # mps-clean
            if row.replenish_qty_updated:  # mps-clean
                cell['replenish_qty'] = row.replenish_qty  # mps-clean
                cell['replenish_qty_updated'] = True  # mps-clean
            if row.procurement_launched:  # mps-clean
                cell['procurement_launched'] = True  # mps-clean
        return cells

    def _get_replenish_qty(self, after_forecast_qty):  # mps-clean
        """Compute replenishment quantity for remaining stock after forecast."""
        self.ensure_one()
        digits = self._uom_rounding_digits()  # mps-clean
        optimal_qty = self.forecast_target_qty - after_forecast_qty  # mps-clean
        if float_compare(optimal_qty, 0.0, precision_digits=digits) <= 0:  # mps-clean
            return 0.0
        bom = self.bom_id
        if not bom:
            bom = self.env['mrp.bom']._bom_find(  # mps-clean
                self.product_id, company_id=self.company_id.id  # mps-clean
            ).get(self.product_id)
        if bom and bom.enable_batch_size and bom.batch_size > 0:  # mps-clean
            batch = bom.uom_id._compute_quantity(  # mps-clean
                bom.batch_size, self.uom_id, round=False  # mps-clean
            )
            if batch > 0:
                optimal_qty = math.ceil(optimal_qty / batch - 1e-9) * batch  # mps-clean
        if optimal_qty < self.min_to_replenish_qty:  # mps-clean
            optimal_qty = self.min_to_replenish_qty  # mps-clean
        return float_round(
            optimal_qty, precision_digits=digits, rounding_method='HALF-UP'  # mps-clean
        )

    def _get_forecasts_state(
        self, period_start, incoming_qty, replenish_qty, launched, lead_deadline  # mps-clean
    ):
        """Classify one forecast cell into action states."""
        self.ensure_one()
        digits = self._uom_rounding_digits()  # mps-clean
        needs = (
            float_compare(replenish_qty, incoming_qty, precision_digits=digits)  # mps-clean
            > 0
        )
        excess = (
            float_compare(incoming_qty, replenish_qty, precision_digits=digits)  # mps-clean
            > 0
            and incoming_qty > 0
        )
        within_lead = period_start <= lead_deadline  # mps-clean
        state = {
            'to_launch': False,
            'to_relaunch': False,
            'to_correct': False,
            'launched': False,
            'to_replenish': False,
            'forced_replenish': False,  # mps-clean
        }
        if excess:
            state['to_correct'] = True  # mps-clean
        elif needs:
            if launched:
                state['to_relaunch'] = True  # mps-clean
            elif within_lead:
                state['to_launch'] = True
        elif replenish_qty > 0 and incoming_qty > 0:  # mps-clean
            if launched or within_lead:  # mps-clean
                state['launched'] = True
        can_order = self.replenish_trigger != 'never'  # mps-clean
        state['to_replenish'] = bool(  # mps-clean
            can_order and needs and not launched and within_lead  # mps-clean
        )
        state['forced_replenish'] = bool(  # mps-clean
            can_order and needs and not launched  # mps-clean
        )
        return state

    def _get_indirect_demand_order(self):  # mps-clean
        """Return schedules ordered parents before children."""
        schedules = self
        links = schedules._get_indirect_demand_tree()  # mps-clean
        parents_of = defaultdict(set)  # mps-clean
        for parent_id, entries in links.items():  # mps-clean
            for entry in entries:
                parents_of[entry['child'].id].add(parent_id)  # mps-clean
        ordered = []
        remaining = set(schedules.ids)  # mps-clean
        while remaining:
            ready = [
                sid
                for sid in remaining
                if not (parents_of[sid] & remaining)  # mps-clean
            ]
            if not ready:
                ready = [min(remaining)]
            ready.sort(
                key=lambda sid: (
                    schedules.browse(sid).mps_sequence,  # mps-clean
                    schedules.browse(sid).product_id.id,  # mps-clean
                )
            )
            for sid in ready:
                ordered.append(sid)
                remaining.discard(sid)
        return schedules.browse(ordered)  # mps-clean

    def _get_indirect_demand_ratio_mps(self, bom, bom_line):  # mps-clean
        """Ratio of component quantity per unit of the finished product."""
        self.ensure_one()
        bom_qty = bom.uom_id._compute_quantity(  # mps-clean
            bom.product_qty, self.uom_id, round=False  # mps-clean
        )
        if not bom_qty:
            return 0.0
        line_qty = bom_line.uom_id._compute_quantity(  # mps-clean
            bom_line.product_qty,
            bom_line.product_id.uom_id,  # mps-clean
            round=False,
        )
        return line_qty / bom_qty

    def _get_indirect_demand_tree(self):  # mps-clean
        """Map each parent schedule id to its BoM-linked child schedules."""
        schedules = self
        by_product = {
            (s.product_id.id, s.warehouse_id.id, s.company_id.id): s  # mps-clean
            for s in schedules
        }
        tree = defaultdict(list)
        for parent in schedules:
            bom = parent.bom_id
            if not bom:
                continue
            for line in bom.bom_line_ids:  # mps-clean
                component = line.product_id  # mps-clean
                if not component.is_storable:  # mps-clean
                    continue
                key = (
                    component.id,
                    parent.warehouse_id.id,
                    parent.company_id.id,
                )
                child = by_product.get(key)  # mps-clean
                if not child or child.id == parent.id:  # mps-clean
                    continue
                shift_days = max(
                    int(bom.produce_delay or 0)  # mps-clean
                    - int(bom.days_to_prepare_mo or 0),  # mps-clean
                    0,
                )
                ratio = parent._get_indirect_demand_ratio_mps(bom, line)  # mps-clean
                tree[parent.id].append({
                    'child': child,
                    'bom': bom,
                    'bom_line': line,
                    'ratio': ratio,
                    'shift_days': shift_days,
                })
        return tree

    def _shift_target_index(self, spans, day, today):  # mps-clean
        if day < today:
            day = today
        idx = self._bucket_index(spans, day)  # mps-clean
        if idx is None:
            if spans and day < spans[0][0]:  # mps-clean
                return 0
            if spans and day > spans[-1][1]:  # mps-clean
                return len(spans) - 1
            return 0
        return idx

    def get_production_schedule_view_state(  # mps-clean
        self, period_scale=None, use_all_schedules=False  # mps-clean
    ):
        """Evaluate schedule rows, indirect demand propagation and cell states."""
        records = self.search([]) if use_all_schedules else self  # mps-clean
        if not records:
            return {}
        company = self.env.company  # mps-clean
        spans = company._get_date_range(force_period=period_scale)  # mps-clean
        today = fields.Date.context_today(self)  # mps-clean
        ordered = records._get_indirect_demand_order()  # mps-clean
        links = records._get_indirect_demand_tree()  # mps-clean
        span_count = len(spans)
        indirect_forecast = {
            sid: [0.0] * span_count for sid in records.ids  # mps-clean
        }
        indirect_actual = {sid: [0.0] * span_count for sid in records.ids}  # mps-clean
        horizon_start = spans[0][0] - relativedelta(years=2)  # mps-clean
        horizon_stop = spans[-1][1]  # mps-clean
        result = {}
        for schedule in ordered:
            digits = schedule._uom_rounding_digits()  # mps-clean
            cells = schedule._get_forecast_cells(spans)  # mps-clean
            moves, rfq_lines = schedule._fetch_schedule_moves(  # mps-clean
                horizon_start, horizon_stop  # mps-clean
            )
            incoming, outgoing = schedule._bucket_quantities(  # mps-clean
                spans, moves, rfq_lines
            )
            year1, year2 = [], []
            for start, stop in spans:
                for target, years in ((year1, 1), (year2, 2)):  # mps-clean
                    shifted = (
                        start - relativedelta(years=years),  # mps-clean
                        stop - relativedelta(years=years),  # mps-clean
                    )
                    _inc, out = schedule._bucket_quantities(  # mps-clean
                        [shifted], moves, []
                    )
                    target.append(out[0])
            lead_deadline = today + relativedelta(  # mps-clean
                days=schedule._lead_time_days()  # mps-clean
            )
            starting0 = schedule._get_inventory_at_start(spans[0][0])  # mps-clean
            rows = []
            previous_ending = starting0  # mps-clean
            force_applied = False
            for index, (start, stop) in enumerate(spans):  # mps-clean
                cell = cells[index]
                starting = starting0 if index == 0 else previous_ending  # mps-clean
                forecast_qty = cell['forecast_qty']  # mps-clean
                indirect_qty = indirect_forecast[schedule.id][index]  # mps-clean
                total_demand = forecast_qty + indirect_qty  # mps-clean
                after_forecast = starting - total_demand  # mps-clean
                computed_replenish = schedule._get_replenish_qty(  # mps-clean
                    after_forecast
                )
                if cell['replenish_qty_updated']:  # mps-clean
                    replenish_qty = cell['replenish_qty']  # mps-clean
                    replenish_updated = True
                else:
                    replenish_qty = computed_replenish  # mps-clean
                    replenish_updated = False
                state = schedule._get_forecasts_state(  # mps-clean
                    start,
                    incoming[index],
                    replenish_qty,
                    cell['procurement_launched'],  # mps-clean
                    lead_deadline,
                )
                if state['forced_replenish'] and not force_applied:  # mps-clean
                    force_applied = True
                elif state['forced_replenish']:  # mps-clean
                    state['forced_replenish'] = False  # mps-clean
                incoming_for_stock = max(incoming[index], replenish_qty)  # mps-clean
                ending_stock = starting + incoming_for_stock - total_demand  # mps-clean
                atp = (
                    starting
                    + incoming_for_stock
                    - outgoing[index]
                    - indirect_actual[schedule.id][index]  # mps-clean
                )
                previous_ending = float_round(  # mps-clean
                    ending_stock, precision_digits=digits  # mps-clean
                )
                forecast_low = (
                    total_demand > 0
                    and starting + incoming[index] < forecast_qty  # mps-clean
                )
                scale = period_scale or company.manufacturing_period  # mps-clean
                rows.append({
                    'date_index': index,
                    'date_start': fields.Date.to_string(start),  # mps-clean
                    'date_stop': fields.Date.to_string(stop),  # mps-clean
                    'period_label': format_period_label(  # mps-clean
                        start, stop, scale
                    ),
                    'starting_inventory_qty': float_round(  # mps-clean
                        starting, precision_digits=digits  # mps-clean
                    ),
                    'forecast_qty': forecast_qty,  # mps-clean
                    'indirect_demand_qty': float_round(  # mps-clean
                        indirect_qty, precision_digits=digits  # mps-clean
                    ),
                    'incoming_qty': float_round(  # mps-clean
                        incoming[index], precision_digits=digits  # mps-clean
                    ),
                    'outgoing_qty': float_round(  # mps-clean
                        outgoing[index], precision_digits=digits  # mps-clean
                    ),
                    'indirect_outgoing_qty': float_round(  # mps-clean
                        indirect_actual[schedule.id][index],  # mps-clean
                        precision_digits=digits,
                    ),
                    'outgoing_qty_year_minus_1': float_round(  # mps-clean
                        year1[index], precision_digits=digits  # mps-clean
                    ),
                    'outgoing_qty_year_minus_2': float_round(  # mps-clean
                        year2[index], precision_digits=digits  # mps-clean
                    ),
                    'replenish_qty': replenish_qty,  # mps-clean
                    'computed_replenish_qty': computed_replenish,  # mps-clean
                    'replenish_qty_updated': replenish_updated,  # mps-clean
                    'safety_stock_qty': previous_ending,  # mps-clean
                    'forecasted_stock_qty': previous_ending,  # mps-clean
                    'available_to_promise_qty': float_round(  # mps-clean
                        atp, precision_digits=digits  # mps-clean
                    ),
                    'forecast_low': forecast_low,  # mps-clean
                    **state,
                })
            result[schedule.id] = {
                'id': schedule.id,
                'product_id': [
                    schedule.product_id.id,
                    schedule.product_id.display_name,  # mps-clean
                ],
                'product_name': schedule.product_id.display_name,  # mps-clean
                'product_tmpl_id': schedule.product_tmpl_id.id,  # mps-clean
                'product_category_id': schedule.product_category_id.id,  # mps-clean
                'uom_id': [schedule.uom_id.id, schedule.uom_id.name],  # mps-clean
                'uom_rounding': 10 ** (-schedule._uom_rounding_digits()),  # mps-clean
                'warehouse_id': [
                    schedule.warehouse_id.id,
                    schedule.warehouse_id.name,  # mps-clean
                ],
                'company_id': [
                    schedule.company_id.id,
                    schedule.company_id.name,
                ],
                'route_id': schedule.route_id.id,  # mps-clean
                'route_name': schedule.route_id.display_name or '',  # mps-clean
                'route_id_placeholder': schedule.route_id_placeholder,  # mps-clean
                'specified_route_id': schedule.specified_route_id.id,  # mps-clean
                'bom_id': schedule.bom_id.id,  # mps-clean
                'bom_name': schedule.bom_id.display_name or '',  # mps-clean
                'is_manufacture_route': schedule.is_manufacture_route,  # mps-clean
                'supplier_id': schedule.supplier_id.id,  # mps-clean
                'supplier_name': (
                    schedule.supplier_id.partner_id.display_name or ''  # mps-clean
                ),
                'forecast_target_qty': schedule.forecast_target_qty,  # mps-clean
                'min_to_replenish_qty': schedule.min_to_replenish_qty,  # mps-clean
                'replenish_trigger': schedule.replenish_trigger,  # mps-clean
                'is_indirect': schedule.is_indirect,  # mps-clean
                'mps_sequence': schedule.mps_sequence,  # mps-clean
                'rows': rows,
            }
            for entry in links.get(schedule.id, []):  # mps-clean
                child = entry['child']
                shift = entry['shift_days']  # mps-clean
                ratio = entry['ratio']
                for index, (start, _stop) in enumerate(spans):  # mps-clean
                    target_day = start - relativedelta(days=shift)  # mps-clean
                    target_index = schedule._shift_target_index(  # mps-clean
                        spans, target_day, today
                    )
                    replenish_part = rows[index]['replenish_qty'] * ratio  # mps-clean
                    indirect_forecast[child.id][target_index] += (  # mps-clean
                        replenish_part
                    )
                    outgoing_part = rows[index]['outgoing_qty'] * ratio  # mps-clean
                    indirect_actual[child.id][target_index] += outgoing_part  # mps-clean
        return result

    @api.model
    def get_mps_view_state(
        self, domain=None, offset=0, limit=None, period_scale=None  # mps-clean
    ):
        """Workspace entry returning grid metadata and schedule ids."""
        company = self.env.company  # mps-clean
        domain = list(domain or [])  # mps-clean
        domain = [('company_id', 'in', self.env.companies.ids)] + domain  # mps-clean
        schedule_model = self.search(domain)  # mps-clean
        ordered = self._sort_for_grid(schedule_model)  # mps-clean
        total = len(ordered)
        limited = ordered
        if offset:
            limited = limited[int(offset):]  # mps-clean
        if limit is not None:
            limited = limited[:int(limit)]  # mps-clean
        scale = period_scale or company.manufacturing_period  # mps-clean
        spans = company._get_date_range(force_period=scale)  # mps-clean
        dates = [
            {
                'date_index': index,
                'date_start': fields.Date.to_string(start),  # mps-clean
                'date_stop': fields.Date.to_string(stop),  # mps-clean
                'label': format_period_label(start, stop, scale),  # mps-clean
                'period': scale,
            }
            for index, (start, stop) in enumerate(spans)  # mps-clean
        ]
        groups = {
            flag: bool(getattr(company, DISPLAY_PREFIX + flag))  # mps-clean
            for flag, _label, _default in ROW_DISPLAY_FLAGS  # mps-clean
        }
        return {
            'dates': dates,
            'production_schedule_ids': limited.ids,  # mps-clean
            'manufacturing_period': company.manufacturing_period,  # mps-clean
            'default_period': scale,
            'manufacturing_period_types': [  # mps-clean
                {'value': key, 'name': label}  # mps-clean
                for key, label in PERIOD_SELECTION  # mps-clean
            ],
            'company_id': company.id,
            'groups': groups,
            'count': total,
        }

    @api.model
    def _sort_for_grid(self, schedules):  # mps-clean
        return schedules.sorted(
            lambda s: (s.warehouse_id.id, s.mps_sequence, s.product_id.id)  # mps-clean
        )

    # ------------------------------------------------------------------
    # Inline cell editing
    # ------------------------------------------------------------------
    def _period_row_for_index(self, date_index, period_scale=False):  # mps-clean
        self.ensure_one()
        spans = self.company_id._get_date_range(  # mps-clean
            force_period=period_scale or None  # mps-clean
        )
        if date_index < 0 or date_index >= len(spans):  # mps-clean
            return None
        return spans[date_index]

    def _get_or_create_forecast_row(self, target_date, values=None):  # mps-clean
        self.ensure_one()
        row = self.forecast_ids.filtered(lambda r: r.date == target_date)[:1]  # mps-clean
        if row:
            if values:
                row.write(values)
            return row
        vals = {'production_schedule_id': self.id, 'date': target_date}  # mps-clean
        if values:
            vals.update(values)
        return self.env['mrp.product.forecast'].create(vals)  # mps-clean

    def set_forecast_qty(self, date_index, quantity, period_scale=False):  # mps-clean
        """Set the direct forecast total for one period."""
        self.ensure_one()
        period = self._period_row_for_index(int(date_index), period_scale)  # mps-clean
        if not period:
            return False
        start, stop = period
        digits = self._uom_rounding_digits()  # mps-clean
        today = fields.Date.context_today(self)  # mps-clean
        rows = self.forecast_ids.filtered(lambda r: start <= r.date <= stop)  # mps-clean
        current = sum(rows.mapped('forecast_qty'))  # mps-clean
        delta = quantity - current  # mps-clean
        if float_compare(delta, 0.0, precision_digits=digits) == 0:  # mps-clean
            return True
        if delta > 0:
            inside = start <= today <= stop  # mps-clean
            target = max(start, today) if inside else start  # mps-clean
            existing = rows.filtered(lambda r: r.date == target)  # mps-clean
            base = existing[:1].forecast_qty or 0.0  # mps-clean
            self._get_or_create_forecast_row(  # mps-clean
                target, {'forecast_qty': base + delta}  # mps-clean
            )
            return True
        remaining = -delta
        for row in rows.sorted(lambda r: r.date, reverse=True):  # mps-clean
            if remaining <= 0:
                break
            take = min(row.forecast_qty, remaining)  # mps-clean
            new_qty = row.forecast_qty - take  # mps-clean
            remaining -= take
            removable = (
                float_compare(new_qty, 0.0, precision_digits=digits) <= 0  # mps-clean
                and not row.replenish_qty_updated  # mps-clean
                and not row.procurement_launched  # mps-clean
                and row.replenish_qty == 0  # mps-clean
            )
            if removable:
                row.unlink()
            else:
                row.write({'forecast_qty': new_qty})  # mps-clean
        return True

    def set_replenish_qty(self, date_index, quantity, period_scale=False):  # mps-clean
        """Manual replenishment override for a single period."""
        self.ensure_one()
        period = self._period_row_for_index(int(date_index), period_scale)  # mps-clean
        if not period:
            return False
        start, stop = period
        today = fields.Date.context_today(self)  # mps-clean
        inside = start <= today <= stop  # mps-clean
        target = max(start, today) if inside else start  # mps-clean
        self._get_or_create_forecast_row(  # mps-clean
            target,
            {'replenish_qty': quantity, 'replenish_qty_updated': True},  # mps-clean
        )
        return True

    def remove_replenish_qty(self, date_index, period_scale=False):  # mps-clean
        """Return a period to automatic replenishment computation."""
        self.ensure_one()
        period = self._period_row_for_index(int(date_index), period_scale)  # mps-clean
        if not period:
            return False
        start, stop = period
        rows = self.forecast_ids.filtered(lambda r: start <= r.date <= stop)  # mps-clean
        rows.write({'replenish_qty': 0.0, 'replenish_qty_updated': False})  # mps-clean
        return True

    # ------------------------------------------------------------------
    # Replenishment execution
    # ------------------------------------------------------------------
    def _get_procurement_location(self):  # mps-clean
        self.ensure_one()
        return self.warehouse_id.lot_stock_id  # mps-clean

    def _prepare_procurement_values(self, period_start):  # mps-clean
        self.ensure_one()
        route = self.route_id or self.specified_route_id  # mps-clean
        values = {
            'warehouse_id': self.warehouse_id,  # mps-clean
            'date_planned': datetime.combine(period_start, time.min),  # mps-clean
            'date_deadline': period_start,  # mps-clean
            'route_ids': route,
        }
        if self.bom_id:
            values['bom_id'] = self.bom_id  # mps-clean
        if self.supplier_id:
            values['supplierinfo_id'] = self.supplier_id  # mps-clean
        return values

    def _phantom_component_lines(self, bom, product, qty):  # mps-clean
        """Expand a phantom BoM into component lines without rounding."""
        self.ensure_one()
        bom_qty = bom.uom_id._compute_quantity(  # mps-clean
            bom.product_qty, product.uom_id, round=False  # mps-clean
        )
        if not bom_qty:
            return []
        batches = qty / bom_qty  # mps-clean
        phantom_boms = self.env['mrp.bom']._bom_find(  # mps-clean
            bom.bom_line_ids.product_id.filtered(  # mps-clean
                lambda line_product: line_product  # mps-clean
            ),
            company_id=self.company_id.id,  # mps-clean
            bom_type='phantom',  # mps-clean
        )
        lines = []
        for bom_line in bom.bom_line_ids:  # mps-clean
            if bom_line._skip_bom_line(product):  # mps-clean
                continue
            component = bom_line.product_id  # mps-clean
            if not component:
                continue
            line_qty = bom_line.uom_id._compute_quantity(  # mps-clean
                bom_line.product_qty, component.uom_id, round=False  # mps-clean
            ) * batches
            child_bom = phantom_boms.get(component)  # mps-clean
            if child_bom:
                lines.extend(  # mps-clean
                    self._phantom_component_lines(child_bom, component, line_qty)
                )
            else:
                lines.append((bom_line, line_qty))  # mps-clean
        return lines

    def _kit_component_procurements(self, kit_bom, qty, period_start):  # mps-clean
        """Build procurements for kit components not scheduled in MPS."""
        self.ensure_one()
        procurements = []
        lines = self._phantom_component_lines(  # mps-clean
            kit_bom, self.product_id, qty  # mps-clean
        )
        location = self._get_procurement_location()  # mps-clean
        for bom_line, qty_need in lines:  # mps-clean
            component = bom_line.product_id  # mps-clean
            if not component.is_storable:  # mps-clean
                continue
            existing = self.search([
                ('product_id', '=', component.id),  # mps-clean
                ('warehouse_id', '=', self.warehouse_id.id),  # mps-clean
                ('company_id', '=', self.company_id.id),  # mps-clean
            ], limit=1)
            if existing:
                continue
            values = {
                'warehouse_id': self.warehouse_id,  # mps-clean
                'date_planned': datetime.combine(period_start, time.min),  # mps-clean
                'date_deadline': period_start,  # mps-clean
            }
            procurements.append(
                self.env['stock.rule'].Procurement(  # mps-clean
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

    def _get_cells_for_replenish(self, based_on_lead_time):  # mps-clean
        self.ensure_one()
        state = self.get_production_schedule_view_state()  # mps-clean
        rows = (state.get(self.id) or {}).get('rows', [])  # mps-clean
        if based_on_lead_time:
            return [
                row
                for row in rows
                if row['to_replenish']
                and row['replenish_qty'] > row['incoming_qty']  # mps-clean
            ]
        selected = []
        for row in rows:
            if (
                row['forced_replenish']
                and row['replenish_qty'] > row['incoming_qty']  # mps-clean
            ):
                selected.append(row)
                break
        return selected

    def _mark_launched(self, period_start, period_stop):  # mps-clean
        self.ensure_one()
        today = fields.Date.context_today(self)  # mps-clean
        inside = period_start <= today <= period_stop  # mps-clean
        target = max(period_start, today) if inside else period_start  # mps-clean
        row = self.forecast_ids.filtered(lambda r: r.date == target)[:1]  # mps-clean
        if row:
            row.write({'procurement_launched': True})  # mps-clean
        else:
            self.env['mrp.product.forecast'].create({  # mps-clean
                'production_schedule_id': self.id,  # mps-clean
                'date': target,
                'procurement_launched': True,  # mps-clean
            })

    def action_replenish(self, based_on_lead_time=False):  # mps-clean
        """Create replenishment documents for the selected schedule rows."""
        today = fields.Date.context_today(self)  # mps-clean
        for schedule in self:
            if schedule.replenish_trigger == 'never':  # mps-clean
                continue
            rows = schedule._get_cells_for_replenish(based_on_lead_time)  # mps-clean
            if not rows:
                continue
            rule_env = self.env['stock.rule'].with_context(  # mps-clean
                skip_lead_time=True,
                manual_replenishment=True,  # mps-clean
                planned_date=today,
            )
            digits = schedule._uom_rounding_digits()  # mps-clean
            for row in rows:
                period_start = fields.Date.to_date(row['date_start'])  # mps-clean
                period_stop = fields.Date.to_date(row['date_stop'])  # mps-clean
                qty = row['replenish_qty'] - row['incoming_qty']  # mps-clean
                if float_compare(qty, 0.0, precision_digits=digits) <= 0:  # mps-clean
                    continue
                bom = schedule.bom_id
                if bom and bom.type == 'phantom':  # mps-clean
                    procurements = schedule._kit_component_procurements(  # mps-clean
                        bom, qty, period_start
                    )
                else:
                    values = schedule._prepare_procurement_values(  # mps-clean
                        period_start
                    )
                    procurements = [
                        self.env['stock.rule'].Procurement(  # mps-clean
                            schedule.product_id,
                            qty,
                            schedule.uom_id,
                            schedule._get_procurement_location(),  # mps-clean
                            schedule.product_id.display_name,  # mps-clean
                            'MPS',
                            schedule.company_id,
                            values,
                        )
                    ]
                if procurements:
                    rule_env.run(procurements)  # mps-clean
                schedule._mark_launched(period_start, period_stop)  # mps-clean
        return True

    @api.model
    def action_cron_replenish(self):  # mps-clean
        schedules = self.search([('replenish_trigger', '=', 'automated')])  # mps-clean
        if schedules:
            schedules.action_replenish(based_on_lead_time=True)  # mps-clean
        return True

    @api.model
    def get_impacted_schedule(self, domain=False):  # mps-clean
        """Return ids of parent and child BoM-linked schedules matching a domain."""
        seed = self.search(domain) if domain else self  # mps-clean
        if not seed:
            return []
        all_schedules = self.search([])  # mps-clean
        links = all_schedules._get_indirect_demand_tree()  # mps-clean
        linked = set(seed.ids)
        changed = True
        while changed:
            changed = False
            for parent_id, entries in links.items():  # mps-clean
                if parent_id in linked:
                    for entry in entries:
                        if entry['child'].id not in linked:  # mps-clean
                            linked.add(entry['child'].id)  # mps-clean
                            changed = True
                elif any(
                    entry['child'].id in linked for entry in entries  # mps-clean
                ):
                    linked.add(parent_id)
                    changed = True
        return list(linked)

    # ------------------------------------------------------------------
    # Drill-down actions
    # ------------------------------------------------------------------
    def _outgoing_picking_ids(self, date_start, date_stop):  # mps-clean
        self.ensure_one()
        start = fields.Date.to_date(date_start)  # mps-clean
        stop = fields.Date.to_date(date_stop)  # mps-clean
        wh_view = self.warehouse_id.view_location_id  # mps-clean
        moves = self.env['stock.move'].search([  # mps-clean
            ('product_id', '=', self.product_id.id),  # mps-clean
            ('state', '!=', 'cancel'),  # mps-clean
            ('location_id', 'child_of', wh_view.id),  # mps-clean
            ('location_dest_id.usage', 'in', ['customer', 'production']),  # mps-clean
        ])
        pickings = self.env['stock.picking']  # mps-clean
        for move in moves:
            day = self._move_effective_date(move)  # mps-clean
            if day and start <= day <= stop and move.picking_id:  # mps-clean
                pickings |= move.picking_id  # mps-clean
        return pickings

    def action_open_actual_demand_details(  # mps-clean
        self, period_display, date_start, date_stop  # mps-clean
    ):
        self.ensure_one()
        pickings = self._outgoing_picking_ids(date_start, date_stop)  # mps-clean
        name = _('Actual Demand %(period)s (%(start)s - %(stop)s)') % {  # mps-clean
            'period': period_display,
            'start': date_start,
            'stop': date_stop,
        }
        return {
            'type': 'ir.actions.act_window',  # mps-clean
            'name': name,
            'res_model': 'stock.picking',  # mps-clean
            'view_mode': 'list,form',
            'domain': [('id', 'in', pickings.ids)],  # mps-clean
            'target': 'current',
        }

    def _incoming_details(self, date_start, date_stop):  # mps-clean
        self.ensure_one()
        start = fields.Date.to_date(date_start)  # mps-clean
        stop = fields.Date.to_date(date_stop)  # mps-clean
        wh_view = self.warehouse_id.view_location_id  # mps-clean
        moves = self.env['stock.move'].search([  # mps-clean
            ('product_id', '=', self.product_id.id),  # mps-clean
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
            ('location_dest_id', 'child_of', wh_view.id),  # mps-clean
            (
                'location_id.usage',
                'in',
                ['supplier', 'production', 'transit'],  # mps-clean
            ),
        ])
        matching_moves = self.env['stock.move']  # mps-clean
        for move in moves:
            day = self._move_effective_date(move)  # mps-clean
            if day and start <= day <= stop:  # mps-clean
                matching_moves |= move
        rfq_lines = self.env['purchase.order.line'].search([  # mps-clean
            ('product_id', '=', self.product_id.id),  # mps-clean
            ('order_id.state', 'in', ['draft', 'sent', 'to approve']),  # mps-clean
            ('order_id.company_id', '=', self.company_id.id),  # mps-clean
            (
                'order_id.picking_type_id.warehouse_id',  # mps-clean
                '=',
                self.warehouse_id.id,
            ),
        ])
        matching_lines = self.env['purchase.order.line']  # mps-clean
        for line in rfq_lines:
            if not line.date_planned:
                continue
            day = fields.Date.to_date(line.date_planned)  # mps-clean
            if start <= day <= stop:
                matching_lines |= line
        return matching_moves, matching_lines  # mps-clean

    def action_open_actual_replenishment_details(  # mps-clean
        self, period_display, date_start, date_stop  # mps-clean
    ):
        self.ensure_one()
        moves, rfq_lines = self._incoming_details(date_start, date_stop)  # mps-clean
        pattern = _(
            'Actual Replenishment %(product)s %(period)s (%(start)s - %(stop)s)'  # mps-clean
        )
        title = pattern % {
            'product': self.product_id.display_name,  # mps-clean
            'period': period_display,
            'start': date_start,
            'stop': date_stop,
        }
        wizard = self.env['mrp.mps.forecast.details'].create({  # mps-clean
            'move_ids': [(6, 0, moves.ids)],  # mps-clean
            'purchase_order_line_ids': [(6, 0, rfq_lines.ids)],  # mps-clean
            'name': title,
        })
        return {
            'type': 'ir.actions.act_window',  # mps-clean
            'name': title,
            'res_model': 'mrp.mps.forecast.details',  # mps-clean
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(False, 'form')],  # mps-clean
            'target': 'new',
        }

    @api.model
    def get_import_templates(self):  # mps-clean
        return [{
            'label': _('Import Template for Master Production Schedule'),  # mps-clean
            'template': '/mrp_mps/static/xls/mps_import_template.xlsx',  # mps-clean
        }]
