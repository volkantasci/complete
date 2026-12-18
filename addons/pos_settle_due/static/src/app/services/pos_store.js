// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { patch } from "@web/core/utils/patch";
import { ask } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { CustomSelectCreateDialog } from "@point_of_sale/app/components/custom_select_create_dialog/custom_select_create_dialog";

const SETTLE_DUE_MOVE_EPSILON = 0.0001;

patch(PosStore.prototype, {
    async setup(...args) {
        this.settlingInvoice = false;
        this.depositMoney = false;
        this.settleDueInvoices = [];
        this.settleDuePartner = null;
        this.settleDuePreviousOrderUuid = null;
        this.dummy_product_for_settle_stuff = null;
        this._settleDueLoadingPartnerTotals = false;
        this._settleDueRefreshing = false;
        const result = await super.setup(...args);
        this.ensureSettleDueProduct();
        await this.setAllTotalDueOfPartners();
        return result;
    },

    get canSettleDue() {
        return Boolean(
            this.config?._due_account_move_list_view_id ||
                this.config?.due_account_move_list_view_id
        );
    },

    ensureSettleDueProduct() {
        if (this.dummy_product_for_settle_stuff) {
            return this.dummy_product_for_settle_stuff;
        }
        const templateModel = this.models["product.template"];
        const productModel = this.models["product.product"];
        if (!templateModel || !productModel) {
            return null;
        }
        const unitUom =
            this.models["uom.uom"]?.get(this.config?._unit_uom_id) ||
            this.models["uom.uom"]?.getAll()[0];
        const name = _t("Settlement");
        const template = templateModel.create({
            name,
            display_name: name,
            type: "service",
            active: true,
            list_price: 0,
            standard_price: 0,
            available_in_pos: false,
            taxes_id: [],
            uom_id: unitUom,
            currency_id: this.config?.currency_id,
        });
        const product = productModel.create({
            product_tmpl_id: template,
            lst_price: 0,
            standard_price: 0,
            display_name: name,
            currency_id: this.config?.currency_id,
        });
        this.dummy_product_for_settle_stuff = product;
        return product;
    },

    _applyPartnerDuePayload(partnerId, payload) {
        const model = this.models["res.partner"];
        if (!payload || !model?.exists(partnerId)) {
            return;
        }
        const partner = model.get(partnerId);
        const wasDirty = partner.isDirty();
        partner.update(payload, { omitUnknownField: true });
        if (!wasDirty) {
            // Refreshing computed balances is not a local customer edit.
            partner.unmarkDirty();
        }
    },

    async refreshTotalDueOfPartner(partner) {
        if (!partner || !this.canSettleDue) {
            return;
        }
        try {
            const values = await this.data.call(
                "res.partner",
                "get_total_due",
                [[partner.id], this.config.id]
            );
            const payload = Array.isArray(values) ? values[0] : values;
            if (payload) {
                this._applyPartnerDuePayload(partner.id, payload);
            }
        } catch {
            // Partners that are not synced or lack accounting rights keep their last values.
        }
    },

    async setAllTotalDueOfPartners() {
        if (!this.canSettleDue || this._settleDueLoadingPartnerTotals) {
            return;
        }
        this._settleDueLoadingPartnerTotals = true;
        try {
            const partners = this.models["res.partner"]
                ?.getAll()
                ?.filter((partner) => partner.isSynced && partner.id);
            if (!partners?.length) {
                return;
            }
            const dirty = this.models["res.partner"]
                .filter((partner) => partner.isSynced && partner.id && !partner.isDirty())
                .map((partner) => partner.id);
            if (!dirty.length) {
                return;
            }
            const values = await this.data.call(
                "res.partner",
                "get_total_due",
                [dirty, this.config.id]
            );
            if (!values || typeof values !== "object") {
                return;
            }
            const model = this.models["res.partner"];
            for (const partnerId of dirty) {
                const payload = Array.isArray(values)
                    ? values.find((entry) => entry && entry.id === partnerId)
                    : values[partnerId];
                if (payload) {
                    this._applyPartnerDuePayload(partnerId, payload);
                }
            }
        } catch {
            // Keep the values loaded with the session when the refresh is unavailable.
        } finally {
            this._settleDueLoadingPartnerTotals = false;
        }
    },

    shouldSelectPreset(order) {
        if (this.settlingInvoice || this.depositMoney) {
            return false;
        }
        return super.shouldSelectPreset(order);
    },

    async selectPreset(...args) {
        if (this.settlingInvoice || this.depositMoney) {
            return;
        }
        return super.selectPreset(...args);
    },

    addPendingOrder(orderIds, remove = false) {
        const filteredIds = [];
        for (const id of orderIds) {
            const order =
                this.models["pos.order"]?.getBy("uuid", id) ||
                this.models["pos.order"]?.get(id);
            if (order?.uiState?.isSettleDue) {
                continue;
            }
            filteredIds.push(id);
        }
        if (!filteredIds.length) {
            return true;
        }
        return super.addPendingOrder(filteredIds, remove);
    },

    async syncAllOrders(options = {}, ...args) {
        let syncOptions = options;
        if (Array.isArray(options?.orders)) {
            syncOptions = {
                ...options,
                orders: options.orders.filter((order) => !order?.uiState?.isSettleDue),
            };
        }
        const result = await super.syncAllOrders(syncOptions, ...args);
        if (
            this.canSettleDue &&
            !this.settlingInvoice &&
            !this.depositMoney &&
            !this._settleDueRefreshing
        ) {
            this._settleDueRefreshing = true;
            try {
                await this.setAllTotalDueOfPartners();
            } finally {
                this._settleDueRefreshing = false;
            }
        }
        return result;
    },

    getPendingOrder(...args) {
        const pending = super.getPendingOrder(...args);
        const isSettleDueOrder = (order) => Boolean(order?.uiState?.isSettleDue);
        return {
            orderToDelete: pending.orderToDelete.filter((order) => !isSettleDueOrder(order)),
            orderToCreate: pending.orderToCreate.filter((order) => !isSettleDueOrder(order)),
            orderToUpdate: pending.orderToUpdate.filter((order) => !isSettleDueOrder(order)),
        };
    },

    getValidationOrderOptions(args = {}) {
        const opts = super.getValidationOrderOptions(args);
        if (this.settlingInvoice || this.depositMoney) {
            delete opts.fastPaymentMethod;
        }
        return opts;
    },

    getOrderIdsToDelete(...args) {
        const ids = super.getOrderIdsToDelete(...args);
        return ids.filter((id) => {
            const order = this.models["pos.order"]?.getBy("uuid", id);
            return !order?.uiState?.isSettleDue;
        });
    },

    setPartnerToCurrentOrder(partner) {
        if (this.settlingInvoice || this.depositMoney) {
            return;
        }
        return super.setPartnerToCurrentOrder(partner);
    },

    async selectPartner(currentOrder = this.getOrder()) {
        if (this.settlingInvoice || this.depositMoney) {
            this.dialog.add(AlertDialog, {
                title: _t("Settlement in progress"),
                body: _t(
                    "The customer cannot be changed while an invoice settlement or deposit is in progress."
                ),
            });
            return false;
        }
        return super.selectPartner(currentOrder);
    },

    async onClickBackButton(...args) {
        if (!this.settlingInvoice && !this.depositMoney) {
            return super.onClickBackButton(...args);
        }
        const confirmed = await ask(this.dialog, {
            title: _t("Discard operation?"),
            body: this.settlingInvoice
                ? _t("The invoice settlement in progress will be discarded. Do you want to continue?")
                : _t("The deposit in progress will be discarded. Do you want to continue?"),
            confirmLabel: _t("Discard"),
            cancelLabel: _t("Keep"),
        });
        if (!confirmed) {
            return false;
        }
        this.finishSettleDueOrder({ navigateBack: true, discardPayments: true });
        return true;
    },

    async onClickSettleInvoices(partner) {
        if (!this.canSettleDue || !partner) {
            return;
        }
        const commercialPartnerId =
            partner.commercial_partner_id?.id || partner.raw?.commercial_partner_id || partner.id;
        const domain = [
            ["move_type", "in", ["out_invoice", "out_refund", "out_receipt"]],
            ["state", "=", "posted"],
            ["payment_state", "in", ["not_paid", "partial"]],
            ["partner_id.commercial_partner_id", "=", commercialPartnerId],
        ];
        const self = this;
        const selectedIds = await new Promise((resolve) => {
            self.dialog.add(
                CustomSelectCreateDialog,
                {
                    title: _t("Invoices"),
                    resModel: "account.move",
                    domain,
                    multiSelect: true,
                    noCreate: true,
                    listViewId:
                        this.config._due_account_move_list_view_id ||
                        this.config.due_account_move_list_view_id,
                    onSelected: (ids) => resolve(ids || []),
                },
                { onClose: () => resolve([]) }
            );
        });
        if (!selectedIds?.length) {
            return;
        }
        const lines = [];
        for (const move of await this._settleDueReadMoves(selectedIds)) {
            const residual = move.amount_residual ?? 0;
            if (!residual || this.currency.isZero(residual)) {
                continue;
            }
            const signedAmount =
                move.move_type === "out_refund" ? -Math.abs(residual) : Math.abs(residual);
            lines.push({ id: move.id, name: move.name || "", amount: signedAmount });
        }
        if (!lines.length) {
            return;
        }
        await this.startSettleDueOrder({
            partner,
            lines,
            mode: "settle",
            invoiceIds: lines.map((line) => line.id),
        });
    },

    async _settleDueReadMoves(ids) {
        try {
            return (
                (await this.data.call("account.move", "read", [
                    ids,
                    ["name", "move_type", "amount_residual"],
                ])) || []
            );
        } catch {
            return [];
        }
    },

    async onClickDepositMoney(partner) {
        if (!this.canSettleDue || !partner) {
            return;
        }
        const paymentMethods = this.config.paymentMethods || this.config.payment_method_ids || [];
        const available = paymentMethods.filter((method) => method.type !== "pay_later");
        if (!available.length) {
            this.dialog.add(AlertDialog, {
                title: _t("Deposit money"),
                body: _t("No cash or bank payment method is configured for deposits."),
            });
            return;
        }
        const firstMethod = available[0];
        await this.startSettleDueOrder({
            partner,
            lines: [{ id: false, name: _t("Deposit"), amount: 0 }],
            mode: "deposit",
            paymentMethod: firstMethod,
        });
    },

    async startSettleDueOrder({ partner, lines, mode, invoiceIds = [], paymentMethod = null }) {
        const previousOrder = this.getOrder();
        this.settleDuePreviousOrderUuid = previousOrder?.uuid || null;
        const product = this.ensureSettleDueProduct();
        if (!product) {
            return;
        }
        this.settlingInvoice = mode === "settle";
        this.depositMoney = mode === "deposit";
        const order = this.createNewOrder({});
        order.setPartner(partner);
        // Settlements force invoice mode; deposits are plain receipt operations.
        order.setToInvoice(mode === "settle");
        order.uiState.isSettleDue = true;
        order.uiState.settleDueMode = mode;
        for (const line of lines) {
            const amount = line.amount || 0;
            const isOffset = amount < 0;
            const orderline = this.models["pos.order.line"].create({
                order_id: order,
                product_id: product,
                qty: 1,
                price_unit: amount,
                price_type: "manual",
                discount: 0,
                tax_ids: [],
                full_product_name: line.name || _t("Settlement"),
            });
            if (isOffset && orderline.price_unit !== amount) {
                orderline.update({ price_unit: amount });
            }
        }
        this.settleDueInvoices = invoiceIds;
        this.settleDuePartner = partner;
        if (mode === "settle") {
            this.settlingInvoice = true;
            this.depositMoney = false;
        } else {
            this.settlingInvoice = false;
            this.depositMoney = true;
        }
        this.setOrder(order);
        if (mode === "deposit" && paymentMethod) {
            order.addPaymentline(paymentMethod);
            const payment = order.getSelectedPaymentline();
            if (payment) {
                payment.setAmount(0);
            }
            this.numberBuffer.reset();
        } else {
            this.numberBuffer.reset();
        }
        this.navigate("PaymentScreen", { orderUuid: order.uuid });
    },

    finishSettleDueOrder({ navigateBack = true, discardPayments = false } = {}) {
        const order = this.getOrder();
        const previousUuid = this.settleDuePreviousOrderUuid;
        const partner = this.settleDuePartner;
        if (order?.uiState?.isSettleDue) {
            this.removePendingOrder(order);
        }
        this.settlingInvoice = false;
        this.depositMoney = false;
        this.settleDueInvoices = [];
        this.settleDuePartner = null;
        this.settleDuePreviousOrderUuid = null;
        if (order?.uiState?.isSettleDue) {
            this.data.localDeleteCascade(order);
        }
        this.numberBuffer.reset();
        if (navigateBack) {
            const previous = this.models["pos.order"].getBy("uuid", previousUuid);
            if (previous) {
                this.setOrder(previous);
                this.navigate("ProductScreen", { orderUuid: previous.uuid });
            } else {
                const openOrders = this.getOpenOrders();
                if (openOrders.length) {
                    const last = openOrders[openOrders.length - 1];
                    this.setOrder(last);
                    this.navigate("ProductScreen", { orderUuid: last.uuid });
                } else {
                    const page = this.defaultPage;
                    this.setOrder(
                        this.models["pos.order"].getBy("uuid", page.params?.orderUuid)
                    );
                    this.navigate(page.page, page.params);
                }
            }
        }
        return partner;
    },

    _settleDuePaymentPayload(order, positiveOnly = false) {
        return order.payment_ids
            .filter(
                (payment) =>
                    payment.isDone() && (!positiveOnly || payment.getAmount() > 0)
            )
            .map((payment) => ({
                payment_method_id: payment.payment_method_id.id,
                amount: payment.getAmount(),
            }));
    },

    async settleDueInvoicesFromOrder(order) {
        const paymentLines = this._settleDuePaymentPayload(order);
        const partner = order.getPartner() || this.settleDuePartner;
        return await this.data.call(
            "account.move",
            "settle_invoices_from_pos",
            [
                this.settleDueInvoices,
                paymentLines,
                partner.id,
                this.session.id,
            ],
            { context: { allowed_company_ids: [this.company.id] } }
        );
    },

    async depositMoneyFromOrder(order) {
        const paymentLines = this._settleDuePaymentPayload(order, true);
        const partner = order.getPartner() || this.settleDuePartner;
        return await this.data.call(
            "res.partner",
            "deposit_money_from_pos",
            [[partner.id], paymentLines, this.session.id],
            { context: { allowed_company_ids: [this.company.id] } }
        );
    },
});
