# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command


class PosEnterpriseCaseMixin:
    @classmethod
    def _setup_pos_enterprise(cls):
        cls.company = cls.env.company
        cls.sale_journal = cls.env['account.journal'].create({  # pdis
            'name': 'PE Sale Journal',
            'type': 'sale',
            'code': 'PESJ',
            'company_id': cls.company.id,
        })
        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'PE Cash Journal',
            'type': 'cash',
            'code': 'PECJ',
            'company_id': cls.company.id,
        })
        cls.cash_method = cls.env['pos.payment.method'].create({
            'name': 'PE Cash',
            'journal_id': cls.cash_journal.id,
            'type': 'cash',
            'company_id': cls.company.id,
        })
        cls.pos_config = cls.env['pos.config'].create({
            'name': 'PE Counter',
            'company_id': cls.company.id,
            'journal_id': cls.sale_journal.id,  # pdis
            'payment_method_ids': [Command.set(cls.cash_method.ids)],
            'module_pos_restaurant': False,
        })
        cls.product = cls.env['product.product'].create({
            'name': 'PE Flatbread',
            'list_price': 12.0,
            'available_in_pos': True,
        })
        cls.stage_todo = cls.env['pos.prep.stage'].create({
            'name': 'PE To Prepare', 'color': '#C8C9CB', 'alert_timer': 10, 'sequence': 1,
        })
        cls.stage_preparing = cls.env['pos.prep.stage'].create({
            'name': 'PE Preparing', 'color': '#F5A623', 'alert_timer': 7, 'sequence': 2,
        })
        cls.stage_ready = cls.env['pos.prep.stage'].create({
            'name': 'PE Ready', 'color': '#60A8FF', 'alert_timer': 5, 'sequence': 3,
        })
        cls.stage_done = cls.env['pos.prep.stage'].create({
            'name': 'PE Completed', 'color': '#59C629', 'alert_timer': 0, 'sequence': 4,
        })
        cls.stages = cls.stage_todo | cls.stage_preparing | cls.stage_ready | cls.stage_done
        cls.display = cls.env['pos.prep.display'].create({  # pdis
            'name': 'PE Main Display',
            'company_id': cls.company.id,
            'pos_config_ids': [Command.set(cls.pos_config.ids)],
            'stage_ids': [Command.set(cls.stages.ids)],
        })
        if not cls.pos_config.current_session_id:
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id

    @classmethod
    def _create_order(cls, state='paid', tracking='PE-101', with_line=True):
        order = cls.env['pos.order'].create({
            'session_id': cls.session.id,
            'company_id': cls.company.id,
            'state': state,
            'tracking_number': tracking,
            'amount_total': 12.0,
            'amount_paid': 12.0 if state != 'draft' else 0.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        if with_line:
            cls.env['pos.order.line'].create({
                'order_id': order.id,
                'product_id': cls.product.id,
                'qty': 1,
                'price_unit': cls.product.list_price,  # pdis
                'price_subtotal': 12.0,
                'price_subtotal_incl': 12.0,
            })
        return order

    @classmethod
    def _create_prep_line(cls, order, quantity=1, stage=None):
        prep_order = cls.env['pos.prep.order'].create({'pos_order_id': order.id})
        line = cls.env['pos.prep.line'].create({
            'prep_order_id': prep_order.id,
            'pos_order_line_id': order.lines[:1].id if order.lines else False,
            'product_id': cls.product.id,
            'quantity': quantity,
            'stage_id': (stage or cls.stage_todo).id,
            'last_stage_id': (stage or cls.stage_todo).id,
            'todo': True,
        })
        return prep_order, line
