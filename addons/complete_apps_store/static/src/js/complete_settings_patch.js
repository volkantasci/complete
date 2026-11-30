// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { BooleanField } from "@web/views/fields/boolean/boolean_field";
import { UpgradeBooleanField } from "@web/webclient/settings_form_view/fields/upgrade_boolean_field";
import { UpgradeDialog } from "@web/webclient/settings_form_view/fields/upgrade_dialog";
import { FormLabelHighlightText } from "@web/webclient/settings_form_view/highlight_text/form_label_highlight_text";

// Suppress purple "Enterprise" upsell badges next to Settings toggles.
patch(FormLabelHighlightText.prototype, {
    setup() {
        super.setup(...arguments);
        this.upgradeEnterprise = false;
    },
});

// Allow Settings checkboxes to behave as standard toggles without popping up
// external vendor upgrade dialogs.
patch(UpgradeBooleanField.prototype, {
    async onChange(newValue) {
        return BooleanField.prototype.onChange.call(this, newValue);
    },
});

// Safety fallback if any third-party widget explicitly opens UpgradeDialog:
// show a local Complete notice instead of opening odoo.com/odoo-enterprise/upgrade.
patch(UpgradeDialog.prototype, {
    setup() {
        super.setup(...arguments);
        this.completeNotification = useService("notification");
    },
    async _confirmUpgrade() {
        this.completeNotification.add(
            _t("This optional connector is not installed in this Complete instance."),
            { type: "info" }
        );
        this.props.close();
    },
});
