// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const EQUITY_TRANSACTION_MODEL = "equity.transaction";

function sampleCompany() {
    return {
        partner_id: 0,
        name: "Sample Company",
        sample: true,
        currency: { symbol: "$", position: "before", decimal_places: 2 },
        classes: [
            { id: 1, name: "Common Shares", class_type: "shares" },
            { id: 2, name: "Preferred Shares", class_type: "shares" },
        ],
        holders: [
            {
                holder_id: 1,
                name: "Alex Morgan",
                securities_by_class: { 1: 6000, 2: 0 },
                securities: 6000,
                ownership: 60,
                voting_rights: 60,
                dividend_payout: 60,
                dilution: 50,
                valuation: 600000,
            },
            {
                holder_id: 2,
                name: "River Capital",
                securities_by_class: { 1: 2000, 2: 2000 },
                securities: 4000,
                ownership: 40,
                voting_rights: 40,
                dividend_payout: 40,
                dilution: 33.33,
                valuation: 400000,
            },
            {
                holder_id: false,
                name: "Unassigned",
                securities_by_class: { 1: 0, 2: 0 },
                securities: 0,
                ownership: 0,
                voting_rights: 0,
                dividend_payout: 0,
                dilution: 0,
                valuation: 0,
            },
        ],
        totals: {
            securities_by_class: { 1: 8000, 2: 2000 },
            securities: 10000,
            ownership: 100,
            voting_rights: 100,
            dividend_payout: 100,
            dilution: 100,
            valuation: 1200000,
        },
        latest_valuation: 1200000,
    };
}

class CapTable extends Component {
    static template = "equity." + "CapTable";
    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = proxy({
            loading: true,
            error: false,
            companies: [],
            sample: false,
        });
        onWillStart(async () => {
            await this.loadData();
        });
    }

    get actionContext() {
        let context = this.props.action?.context || {};
        if (typeof context === "string") {
            try {
                context = JSON.parse(context);
            } catch {
                context = {};
            }
        }
        return context;
    }

    async loadData() {
        this.state.loading = true;
        this.state.error = false;
        try {
            const context = this.actionContext;
            const partnerId =
                context.default_partner_id ||
                context.active_id ||
                this.props.action?.params?.default_partner_id ||
                false;
            const partnerIds = partnerId ? [Number(partnerId)] : [];
            const data = await this.orm.call("equity.cap.table", "get_cap_table_data", [partnerIds]);
            const companies = Object.values(data || {}).sort((a, b) => a.partner_id - b.partner_id);
            if (companies.length) {
                this.state.companies = companies;
                this.state.sample = false;
            } else {
                this.state.companies = [sampleCompany()];
                this.state.sample = true;
            }
        } catch (error) {
            this.state.error = String(error?.message || error);
        } finally {
            this.state.loading = false;
        }
    }

    primaryCompany() {
        return (this.state.companies || []).find((company) => !company.sample) || null;
    }

    formatAmount(amount, currency) {
        const value = Number(amount || 0);
        const decimals = currency?.decimal_places ?? 2;
        const formatted = Math.abs(value).toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
        const symbol = currency?.symbol || "";
        const sign = value < 0 ? "-" : "";
        return currency?.position === "after"
            ? sign + formatted + " " + symbol
            : sign + symbol + formatted;
    }

    formatSecurities(value) {
        return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });
    }

    formatPercent(value) {
        return Number(value || 0).toFixed(2) + "%";
    }

    initials(name) {
        const words = String(name || "")
            .trim()
            .split(/\s+/)
            .filter(Boolean);
        if (!words.length) {
            return "?";
        }
        return words
            .slice(0, 2)
            .map((word) => word[0].toUpperCase())
            .join("");
    }

    avatarClass(holder) {
        const seed = Number(holder.holder_id || 0);
        return "o_equity_avatar o_equity_avatar_" + (seed % 5);
    }

    async openNewTransaction(company) {
        const context = {};
        if (company && !company.sample) {
            context.default_partner_id = company.partner_id;
            if (company.classes?.length) {
                context.default_security_class_id = company.classes[0].id;
            }
        }
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "New Transaction",
            res_model: EQUITY_TRANSACTION_MODEL,
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
            context,
        });
    }

    async sendInvitation(company) {
        const target = company && !company.sample ? company : this.primaryCompany();
        if (!target) {
            return;
        }
        const action = await this.orm.call("res.partner", "action_partner_equity_send", [
            [target.partner_id],
        ]);
        if (action) {
            await this.actionService.doAction(action);
        }
    }

    async openCompany(company) {
        if (!company || company.sample) {
            return;
        }
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: company.name,
            res_model: "res.partner",
            res_id: company.partner_id,
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    async drillDown(company, holder, securityClass) {
        if (!company || company.sample) {
            return;
        }
        const domain = [["partner_id", "=", company.partner_id]];
        if (holder && holder.holder_id) {
            domain.push(
                "|",
                ["seller_id", "=", holder.holder_id],
                ["subscriber_id", "=", holder.holder_id]
            );
        }
        if (securityClass) {
            domain.push(
                "|",
                ["security_class_id", "=", securityClass.id],
                ["destination_class_id", "=", securityClass.id]
            );
        }
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Transactions",
            res_model: EQUITY_TRANSACTION_MODEL,
            view_mode: "list,kanban,form",
            views: [[false, "list"], [false, "kanban"], [false, "form"]],
            domain,
            context: { default_partner_id: company.partner_id },
        });
    }
}

export { CapTable };

const capTableActionRegistry = registry.category("actions");
capTableActionRegistry.add("equity.CapTable", CapTable);
