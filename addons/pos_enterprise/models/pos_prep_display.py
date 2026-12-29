# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosPrepDisplay(models.Model):  # pdis
    _name = 'pos.prep.display'
    _description = 'Preparation Display'
    _inherit = ['pos.bus.mixin', 'pos.load.mixin']

    name = fields.Char(string='Display Name', required=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,  # pdis
        default=lambda self: self.env.company,
    )
    pos_config_ids = fields.Many2many(
        'pos.config', 'pos_prep_display_pos_config_rel',
        'display_id', 'config_id', string='Point of Sale', copy=False,
    )
    category_ids = fields.Many2many(
        'pos.category', 'pos_prep_display_category_rel',
        'display_id', 'category_id', string='Product Categories', copy=False,
    )
    stage_ids = fields.Many2many(
        'pos.prep.stage', 'pos_prep_stage_display_rel',
        'display_id', 'stage_id', string='Preparation Stages', copy=False,
    )
    order_count = fields.Integer(compute='_compute_order_count', string='In Progress')
    average_time = fields.Integer(compute='_compute_order_count', string='Average Time')
    contains_bar_restaurant = fields.Boolean(
        compute='_compute_contains_bar_restaurant', store=True,
    )
    auto_clear = fields.Boolean(string='Auto Clear', default=False, copy=False)
    clear_time_interval = fields.Integer(
        string='Clear Interval (minutes)', default=10, copy=False,
    )
    printer_ids = fields.Many2many(
        'pos.printer', 'pos_prep_display_printer_rel',
        'display_id', 'printer_id', string='Printers', copy=False,
    )
    auto_print_stage_id = fields.Many2one(
        'pos.prep.stage', string='Auto Print Stage',
        domain="[('prep_display_ids', 'in', id)]",
    )
    use_barcode = fields.Boolean(string='Use Barcode', default=False)

    @api.constrains('clear_time_interval')  # pdis
    def _check_clear_time_interval_positive(self):  # pdis
        for display in self:
            if display.clear_time_interval <= 0:
                raise ValidationError(
                    _('The clear time interval must be greater than zero.')
                )

    def write(self, vals):
        if 'stage_ids' in vals:
            for display in self:
                display._check_active_lines()
        return super().write(vals)

    def _check_active_lines(self):
        self.ensure_one()
        if not self.id:
            return
        active_lines = self.env['pos.prep.line'].sudo().search_count([
            ('prep_display_ids', 'in', self.id),
            ('prep_order_id.pos_order_id.state', '!=', 'cancel'),
            ('prep_order_id.pos_order_id.session_id.state',
             'in', ['opened', 'opening_control']),
        ])
        if active_lines:
            raise ValidationError(
                _('Cannot modify stages while preparation lines are active.')
            )

    @api.constrains('stage_ids')
    def _check_stage_ids(self):
        for display in self:
            if not display.stage_ids:
                raise ValidationError(
                    _('A preparation display must have at least one stage.')
                )
            display._check_active_lines()

    @api.model_create_multi
    def create(self, vals_list):
        displays = super().create(vals_list)
        for display in displays:
            display._check_stage_ids()
            if not display.access_token:
                display._ensure_access_token()
        return displays

    @api.depends('stage_ids', 'pos_config_ids.module_pos_restaurant')
    def _compute_contains_bar_restaurant(self):  # pdis
        for display in self:
            configs = display.pos_config_ids or self.env['pos.config'].search([])
            display.contains_bar_restaurant = any(
                configs.mapped('module_pos_restaurant')
            )

    def _compute_order_count(self):
        for display in self:
            stages = display.stage_ids.sorted(
                key=lambda stage: (stage.sequence, stage.id)
            )
            last_stage = stages[-1] if stages else self.env['pos.prep.stage']
            lines = display.get_preparation_display_orders()
            active = lines.filtered(lambda line, last=last_stage: line.stage_id != last)
            display.order_count = len(active)
            totals = []
            linked_configs = display.pos_config_ids
            for line in lines.filtered(lambda rec: rec.is_last_stage):
                order = line.prep_order_id.pos_order_id
                if not order or not order.create_date:
                    continue
                if linked_configs and order.config_id not in linked_configs:
                    continue
                completed_at = max(
                    line.last_stage_change,
                    order.create_date,
                )
                if completed_at == line.last_stage_change:
                    totals.append(
                        (completed_at - order.create_date).total_seconds() / 60
                    )
            display.average_time = round(sum(totals) / len(totals)) if totals else 0

    @api.model
    def _get_pos_config_ids(self):  # pdis
        self.ensure_one()
        return self.pos_config_ids or self.env['pos.config'].search([])

    @api.model
    def _get_preparation_displays(self, pos_order, categ_ids=None):
        displays = self.env['pos.prep.display'].sudo().search([])
        displays.invalidate_recordset(['pos_config_ids', 'category_ids'])
        if not pos_order:
            return displays
        config = pos_order.config_id
        result = self.env['pos.prep.display']
        for display in displays:
            if (
                config and display.pos_config_ids
                and config not in display.pos_config_ids
            ):
                continue
            if categ_ids and display.category_ids:
                if not set(display.category_ids.ids) & set(categ_ids):
                    continue
            result |= display
        return result

    def _should_receive_order_notification(self, orders):
        self.ensure_one()
        for display in self:
            for order in orders:
                if (
                    not display.pos_config_ids
                    or order.config_id in display.pos_config_ids
                ):
                    return True
        return False

    def get_preparation_display_orders_domain(self):  # pdis
        self.ensure_one()
        stages = self.stage_ids.sorted(key=lambda stage: (stage.sequence, stage.id))
        return [
            ('prep_display_ids', 'in', self.id),
            ('stage_id', 'in', stages.ids),
            '|',
            ('prep_order_id.pos_order_id.session_id.state',
             'in', ['opened', 'opening_control']),
            ('prep_order_id.pos_order_id.preset_time', '>', fields.Datetime.now()),
            ('prep_order_id.pos_order_id.state', '!=', 'cancel'),
        ]

    def get_preparation_display_orders(self):  # pdis
        self.ensure_one()
        stages = self.stage_ids.sorted(key=lambda stage: (stage.sequence, stage.id))
        if not stages:
            return self.env['pos.prep.line']
        last_stage = stages[-1]
        domain = [
            ('prep_display_ids', 'in', self.id),
            ('stage_id', 'in', stages.ids),
            ('prep_order_id.pos_order_id.state', '!=', 'cancel'),
        ]
        lines = self.env['pos.prep.line'].sudo().search(domain)
        filtered = self.env['pos.prep.line']
        now = fields.Datetime.now()
        for line in lines:
            order = line.prep_order_id.pos_order_id
            if not order:
                continue
            session = order.session_id
            open_session = bool(
                session and session.state in ('opened', 'opening_control')
            )
            future_preset = bool(order.preset_time and order.preset_time > now)
            if not open_session and not future_preset:
                continue
            if line.quantity and line.cancelled >= line.quantity:
                continue
            if line.stage_id == last_stage and not line.todo:
                continue
            filtered |= line
        return filtered

    @api.model
    def _get_preparation_display_order_additional_info(self, prep_orders):
        return {}

    @api.model
    def _model_fields(self, model_name, records):
        fields_list = self.env[model_name]._load_pos_preparation_data_fields()
        if not fields_list:
            return []
        subset = [fname for fname in fields_list if fname in self.env[model_name]._fields]
        if 'id' not in subset:
            subset = ['id', *subset]
        return records.read(subset, load=False) if records else []

    @api.model
    def load_preparation_data(self, display_id=None):
        display = (
            self.browse(display_id).exists()
            if display_id else self.search([], limit=1)
        )
        if not display:
            return {}
        display.ensure_one()
        stages = display.stage_ids.sorted(key=lambda stage: (stage.sequence, stage.id))
        lines = display.get_preparation_display_orders()
        prep_orders = lines.mapped('prep_order_id')
        orders = prep_orders.mapped('pos_order_id')
        order_lines = lines.mapped('pos_order_line_id')
        products = lines.mapped('product_id') | order_lines.mapped('product_id')
        configs = display._get_pos_config_ids()
        product_template_attributes = products.mapped(
            'product_template_attribute_value_ids'
        )
        custom_values = order_lines.mapped('custom_attribute_value_ids')
        result = {
            'display': {
                'id': display.id, 'name': display.name,
                'access_token': display.access_token,
                'use_barcode': display.use_barcode,
                'auto_clear': display.auto_clear,
                'clear_time_interval': display.clear_time_interval,
            },
            'pos.prep.display': self._model_fields('pos.prep.display', display),
            'pos.prep.stage': [
                {
                    'id': stage.id, 'name': stage.name, 'color': stage.color,
                    'alert_timer': stage.alert_timer, 'sequence': stage.sequence,
                }
                for stage in stages
            ],
            'pos.category': self._model_fields(
                'pos.category',
                display.category_ids | products.mapped('product_tmpl_id.pos_categ_ids'),
            ),
            'pos.config': self._model_fields('pos.config', configs),
            'pos.printer': self._model_fields(
                'pos.printer', display.printer_ids | configs.mapped('preparation_printer_ids')
            ),
            'pos.preset': self._model_fields(
                'pos.preset',
                configs.mapped('available_preset_ids') | configs.mapped('default_preset_id'),
            ),
            'resource.calendar.attendance': self._model_fields(
                'resource.calendar.attendance',
                (configs.mapped('available_preset_ids') | configs.mapped('default_preset_id'))
                .mapped('attendance_ids'),
            ),
            'pos.prep.order': self._model_fields('pos.prep.order', prep_orders),
            'pos.order': self._model_fields('pos.order', orders),
            'pos.prep.line': self._model_fields('pos.prep.line', lines),
            'pos.order.line': self._model_fields('pos.order.line', order_lines),
            'product.product': self._model_fields('product.product', products),
            'product.attribute': self._model_fields(
                'product.attribute', product_template_attributes.mapped('attribute_id')
            ),
            'product.template.attribute.value': self._model_fields(
                'product.template.attribute.value',
                product_template_attributes
                | custom_values.mapped(
                    'custom_product_template_attribute_value_id'
                ),
            ),
            'product.attribute.custom.value': self._model_fields(
                'product.attribute.custom.value', custom_values
            ),
            'res.users': self._model_fields('res.users', self.env.user),
            'decimal.precision': self._model_fields(
                'decimal.precision', self.env['decimal.precision'].search([])
            ),
            'ir.ui.view': self._model_fields(
                'ir.ui.view',
                self.env['ir.ui.view'].search([
                    ('key', '=', 'point_of_sale.pos_order_change_receipt')
                ]),
            ),
            'additional': display._get_preparation_display_order_additional_info(
                prep_orders
            ),
        }
        return result

    @api.model
    def load_preparation_data_payload(self, display_id=None):
        return self.load_preparation_data(display_id)

    def reset(self):
        lines = self.get_preparation_display_orders()
        if lines:
            orders = lines.mapped('prep_order_id.pos_order_id')
            orders.mapped('lines').sudo().write({
                'preparation_time': -1, 'service_time': -1,
            })
            lines.sudo().write({
                'stage_id': False, 'todo': False, 'last_stage_id': False,
            })
        self._send_load_orders_message()
        return True

    def _send_bus_message(self, event_name, payload=None, private=True):
        self.ensure_one()
        self._notify(
            event_name, payload if payload is not None else {}, private=private
        )

    def _send_orders_to_customer_display(self):  # pdis
        return True

    def _send_load_orders_message(self, sound=False, notification=None, orderId=None):  # pdis
        self.ensure_one()
        self._send_bus_message('LOAD_ORDERS', {
            'sound': bool(sound),
            'notification': notification,
            'orderId': orderId,
        })
        self._send_orders_to_customer_display()  # pdis
        return True

    def open_ui(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/pos_preparation_display/web/?display_id={self.id}',
            'target': 'self',
        }

    def open_reset_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Reset Preparation Display'),
            'res_model': 'pos.preparation.display.reset.wizard',  # pdis
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_prep_display_id': self.id,
                'prep_display_id': self.id,
            },
        }

    @api.model
    def pos_has_valid_product(self):  # pdis
        products = self.env['product.product'].sudo().search([
            ('available_in_pos', '=', True),
            ('lst_price', '>=', 0),
        ], limit=1)
        return bool(products)

    @api.model
    def _load_pos_data_domain(self, data):
        return []

    @api.model
    def _load_pos_data_fields(self, config):
        return ['id', 'category_ids', 'write_date']  # pdis

    @api.model
    def _load_preparation_data_models(self):  # pdis
        return [
            'pos.prep.display', 'pos.prep.stage', 'pos.config', 'pos.printer',
            'pos.category', 'pos.preset', 'resource.calendar.attendance',
            'pos.prep.order', 'pos.order', 'pos.prep.line', 'pos.order.line',
            'product.product', 'product.attribute',
            'product.template.attribute.value',
            'product.attribute.custom.value',
            'res.users', 'decimal.precision', 'ir.ui.view',
        ]

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        return []

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return [
            'id', 'name', 'access_token', 'use_barcode', 'auto_clear',
            'clear_time_interval', 'category_ids', 'stage_ids', 'pos_config_ids',
            'write_date',
        ]
