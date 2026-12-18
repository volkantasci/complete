# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PosPrepLine(models.Model):
    _inherit = 'pos.prep.line'

    todo = fields.Boolean(default=True)
    stage_id = fields.Many2one(
        'pos.prep.stage', string='Stage', ondelete='cascade',
        index='btree_not_null',
    )
    last_stage_id = fields.Many2one(
        'pos.prep.stage', string='Last Stage', ondelete='cascade',
        index='btree_not_null',
    )
    last_stage_change = fields.Datetime(string='Last Stage Change')
    associated_barcodes = fields.Json(string='Associated Barcodes')
    prep_display_ids = fields.Many2many(
        'pos.prep.display', string='Preparation Displays',
        compute='_compute_prep_display_ids', store=True,
    )
    is_first_stage = fields.Boolean(compute='_compute_stage_position')
    is_second_to_last_stage = fields.Boolean(compute='_compute_stage_position')
    is_last_stage = fields.Boolean(compute='_compute_stage_position')

    def _compute_displays_for_line(self):
        self.ensure_one()
        display_env = self.env['pos.prep.display'].sudo()
        order = self.prep_order_id.pos_order_id
        product = self.product_id
        if not order or not product:
            return display_env.browse()
        categ_ids = product.product_tmpl_id.pos_categ_ids.ids
        displays = display_env.browse()
        for display in display_env.search([]):
            if display.pos_config_ids and order.config_id not in display.pos_config_ids:
                continue
            if display.category_ids:
                if not categ_ids or not set(display.category_ids.ids) & set(categ_ids):
                    continue
            displays |= display
        return displays

    @api.depends(
        'stage_id', 'todo', 'prep_order_id.pos_order_id',
        'prep_order_id.pos_order_id.config_id', 'product_id',
    )
    def _compute_prep_display_ids(self):  # pdis
        for line in self:
            line.prep_display_ids = line._compute_displays_for_line()

    @api.depends('stage_id', 'prep_display_ids')
    def _compute_stage_position(self):  # pdis
        for line in self:
            stages = line._stage_candidates()
            line.is_first_stage = bool(stages) and line.stage_id == stages[0]
            line.is_last_stage = bool(stages) and line.stage_id == stages[-1]
            line.is_second_to_last_stage = len(stages) >= 2 and line.stage_id == stages[-2]

    def _stage_candidates(self):
        self.ensure_one()
        display = self.prep_display_ids[:1]
        if not display:
            return self.env['pos.prep.stage']
        return display.stage_ids.sorted(key=lambda stage: (stage.sequence, stage.id))

    def _get_pos_order_line(self):
        self.ensure_one()
        if self.pos_order_line_id:
            return self.pos_order_line_id
        order = self.prep_order_id.pos_order_id
        return order.lines.filtered(lambda line: line.product_id == self.product_id)[:1]

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._set_preparation_stage()
        return lines

    def _set_preparation_stage(self):  # pdis
        self._compute_prep_display_ids()
        for line in self:
            if line.combo_parent_id or not line.prep_order_id:
                continue
            vals = {}
            if not line.prep_display_ids:
                displays = line._compute_displays_for_line()
                if displays:
                    vals['prep_display_ids'] = [(6, 0, displays.ids)]
            if not line.stage_id and line.prep_display_ids:
                display = line.prep_display_ids[:1]
                stages = display.stage_ids.sorted(key=lambda stage: (stage.sequence, stage.id))
                if stages:
                    vals.update({
                        'stage_id': stages[0].id,
                        'last_stage_id': stages[0].id,
                    })
            if not line.last_stage_change:
                vals['last_stage_change'] = fields.Datetime.now()
            if vals:
                line.sudo().write(vals)

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        prep_orders = data.get('pos.prep.order')
        if not prep_orders:
            return []
        return [('prep_order_id', 'in', prep_orders.ids)]

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return [
            'id', 'uuid', 'prep_order_id', 'pos_order_line_id', 'product_id',
            'quantity', 'cancelled', 'combo_line_ids', 'combo_parent_id',
            'attribute_value_ids', 'stage_id', 'last_stage_id', 'todo',
            'last_stage_change', 'is_first_stage', 'is_second_to_last_stage',
            'is_last_stage', 'prep_display_ids',
        ]

    @api.model
    def change_state_status(self, line_updates):
        updates = list(line_updates or [])
        ids = [entry.get('id') for entry in updates if entry.get('id')]
        lines = self.browse(ids)
        now = fields.Datetime.now()
        for entry in updates:
            target_id = entry.get('id')
            line = lines.filtered(lambda rec, target=target_id: rec.id == target)[:1]
            if not line:
                continue
            todo = bool(entry.get('todo'))
            vals = {'todo': todo}
            pos_line = line._get_pos_order_line()
            if not todo and line.is_first_stage:
                if pos_line and pos_line.preparation_time < 0:
                    reference = line.last_stage_change or now
                    elapsed = max(0, int((now - reference).total_seconds()))
                    pos_line.sudo().write({'preparation_time': elapsed})
            elif todo and line.is_first_stage:
                if pos_line and pos_line.preparation_time >= 0:
                    pos_line.sudo().write({'preparation_time': -1})
            line.sudo().write(vals)
        displays = lines.mapped('prep_display_ids')
        payload = [
            {'id': entry.get('id'), 'todo': bool(entry.get('todo'))}
            for entry in updates
        ]
        for display in displays:
            display._send_bus_message('CHANGE_STATE_STATUS', payload)
        return True

    def _get_line_display(self, line, display_id=None):
        candidate = (
            self.env['pos.prep.display'].browse(display_id)
            if display_id else self.env['pos.prep.display']
        )
        if candidate and candidate in line.prep_display_ids:
            return candidate
        return line.prep_display_ids[:1]

    def _apply_line_stage(self, line, stages, direction, now):
        if not stages or not line.stage_id:
            return
        current_index = next(
            (index for index, stage in enumerate(stages) if stage == line.stage_id), 0,
        )
        if direction > 0:
            next_index = min(current_index + 1, len(stages) - 1)
        elif direction < 0:
            next_index = max(current_index - 1, 0)
        else:
            next_index = 0
        new_stage = stages[next_index]
        vals = {
            'last_stage_id': line.stage_id.id,
            'stage_id': new_stage.id,
            'last_stage_change': now,
        }
        pos_line = line._get_pos_order_line()
        if direction == 0:
            vals['todo'] = True
            vals['last_stage_id'] = new_stage.id
            if pos_line:
                pos_line.sudo().write({'preparation_time': -1, 'service_time': -1})
        elif new_stage == stages[-1]:
            vals['todo'] = True
            if pos_line:
                self._record_service_time(line, pos_line, now)
        elif len(stages) >= 3 and new_stage == stages[-2]:
            if pos_line and pos_line.preparation_time < 0:
                reference = line.last_stage_change or now
                elapsed = max(0, int((now - reference).total_seconds()))
                pos_line.sudo().write({'preparation_time': elapsed})
        elif new_stage == stages[0]:
            vals['todo'] = True
            if pos_line:
                pos_line.sudo().write({'preparation_time': -1, 'service_time': -1})
        line.sudo().write(vals)

    def _record_service_time(self, line, pos_line, now):
        if pos_line.service_time < 0:
            reference = line.last_stage_change or now
            service_time = max(0, int((now - reference).total_seconds()))
            pos_line.sudo().write({'service_time': service_time})
        order = pos_line.order_id
        if not order:
            return
        totals = []
        for order_line in order.lines:
            prep_time = order_line.preparation_time
            service = order_line.service_time
            if prep_time >= 0 or service >= 0:
                totals.append(max(prep_time, 0) + max(service, 0))
        completion = int(max(totals, default=0) // 60)
        prep_order = line.prep_order_id
        if prep_order:
            prep_order.sudo().write({'completion_time': completion})

    @api.model
    def change_prep_line_stage(self, line_ids, direction=1, display_id=None):
        lines = (
            line_ids if isinstance(line_ids, models.BaseModel) else self.browse(line_ids)
        )
        now = fields.Datetime.now()
        for line in lines.exists():
            display = self._get_line_display(line, display_id)
            stages = (
                display.stage_ids.sorted(key=lambda stage: (stage.sequence, stage.id))
                if display else self.env['pos.prep.stage']
            )
            self._apply_line_stage(line, stages, direction, now)
        displays = lines.mapped('prep_display_ids')
        if display_id:
            displays |= self.env['pos.prep.display'].browse(display_id)
        for display in displays:
            display._send_load_orders_message()
        return True

    def update_associated_barcodes(self, line_id, barcodes):
        line = self.browse(int(line_id)).exists()
        if not line:
            return False
        values = list(barcodes or [])
        line.sudo().write({'associated_barcodes': values})
        for display in line.prep_display_ids:
            display._send_bus_message('STATE_BARCODE_UPDATE', {str(line.id): values})
        return True

    def reset_entry(self):
        self.ensure_one()
        self._reset_prep_entries()
        return True

    def _reset_prep_entries(self):
        pos_lines = self.env['pos.order.line']
        for line in self:
            pos_line = line._get_pos_order_line()
            if pos_line:
                pos_lines |= pos_line
        self.write({
            'todo': False, 'stage_id': False,
            'last_stage_id': False, 'last_stage_change': False,
        })
        if pos_lines:
            pos_lines.sudo().write({'preparation_time': -1, 'service_time': -1})
