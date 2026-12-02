// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class ReconcileMatchDialog extends Component {
    static template = "account_accountant.ReconcileMatchDialog";
    static components = { Dialog };

    props = useProps({
        lineId: t.number(),
        onSelect: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            loading: true,
            line: {},
            items: [],
            selectedIds: [],
            partnerFilterActive: true,
            searchText: "",
        });

        onWillStart(async () => {
            await this.fetchItems(true);
        });
    }

    async fetchItems(initial = false) {
        this.state.loading = true;
        const partnerId =
            initial || this.state.partnerFilterActive ? this.state.line.partner_id || null : null;
        const payload = await this.orm.call(
            "account.bank.statement.line",
            "get_open_items_for_dialog",
            [this.props.lineId],
            {
                search_text: this.state.searchText,
                partner_id: initial ? undefined : partnerId,
            }
        );
        if (initial && payload.line?.partner_id) {
            const filtered = await this.orm.call(
                "account.bank.statement.line",
                "get_open_items_for_dialog",
                [this.props.lineId],
                {
                    search_text: this.state.searchText,
                    partner_id: payload.line.partner_id,
                }
            );
            this.state.line = filtered.line || {};
            this.state.items = filtered.items || [];
            this.state.partnerFilterActive = true;
        } else {
            this.state.line = payload.line || {};
            this.state.items = payload.items || [];
            if (initial) {
                this.state.partnerFilterActive = false;
            }
        }
        this.state.loading = false;
    }

    get title() {
        return _t("Search: Journal Items to Match");
    }

    get liveBalanceFmt() {
        const base = this.state.line.remaining || 0;
        const chosen = this.state.items
            .filter((it) => this.state.selectedIds.includes(it.id))
            .reduce((acc, it) => acc + (it.amount_residual || 0), 0);
        const rem = base + chosen;
        const sym = this.state.line.currency_symbol || "$";
        const digits = this.state.line.currency_digits ?? 2;
        const absStr = Math.abs(rem).toLocaleString("en-US", {
            minimumFractionDigits: digits,
            maximumFractionDigits: digits,
        });
        const signed = rem < -0.0001 ? `- ${absStr}` : absStr;
        return this.state.line.currency_position === "after"
            ? `${signed} ${sym}`
            : `${sym} ${rem < -0.0001 ? "-" + absStr : absStr}`;
    }

    isSelected(id) {
        return this.state.selectedIds.includes(id);
    }

    toggleRow(id) {
        const idx = this.state.selectedIds.indexOf(id);
        if (idx >= 0) {
            this.state.selectedIds = this.state.selectedIds.filter((x) => x !== id);
        } else {
            this.state.selectedIds = [...this.state.selectedIds, id];
        }
    }

    toggleAll(ev) {
        if (ev.target.checked) {
            this.state.selectedIds = this.state.items.map((it) => it.id);
        } else {
            this.state.selectedIds = [];
        }
    }

    async removePartnerFilter() {
        this.state.partnerFilterActive = false;
        await this.fetchItems(false);
    }

    async onSearchInput(ev) {
        this.state.searchText = ev.target.value;
    }

    async onSearchKeydown(ev) {
        if (ev.key === "Enter") {
            await this.fetchItems(false);
        }
    }

    async openMove(moveId) {
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: moveId,
            views: [[false, "form"]],
            target: "current",
        });
        this.props.close();
    }

    async confirmSelect() {
        if (!this.state.selectedIds.length) {
            return;
        }
        await this.props.onSelect(this.state.selectedIds);
        this.props.close();
    }
}
