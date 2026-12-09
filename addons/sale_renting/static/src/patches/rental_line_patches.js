/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { shortLabels } from "@sale/js/labeled_field_short_labels";
import { SaleOrderLineProductField } from "@sale/js/sale_product_field/sale_product_field";

const returnedShortLabelPatch = {
    getShortLabels() {
        return {
            ...super.getShortLabels(),
            qty_returned: _t("R:"),
        };
    },
};

function rentalParamsFromOrder(orderData) {
    if (!orderData?.rental_start_date || !orderData?.rental_return_date) {
        return {};
    }
    return {
        start_date: serializeDateTime(orderData.rental_start_date),
        end_date: serializeDateTime(orderData.rental_return_date),
    };
}

const rentalProductFieldPatch = {
    _getAdditionalRpcParams() {
        const orderData = this.props.record.model.root.data;
        return {
            ...super._getAdditionalRpcParams(),
            ...rentalParamsFromOrder(orderData),
        };
    },
    _getAdditionalDialogProps() {
        const orderData = this.props.record.model.root.data;
        return {
            ...super._getAdditionalDialogProps(),
            ...rentalParamsFromOrder(orderData),
        };
    },
};

patch(shortLabels, returnedShortLabelPatch);
patch(SaleOrderLineProductField.prototype, rentalProductFieldPatch);
