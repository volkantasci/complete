// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class SetAsMainPartnerField extends Component {
    static template = "account_reports.SetAsMainPartnerField";
    props = useProps({ ...standardFieldProps });

    setup() {
        this.orm = useService("orm");
    }

    get listRoot() {
        return this.env.model?.root;
    }

    get isGroupedByVat() {
        const root = this.listRoot;
        if (!root) {
            return false;
        }
        const groupBy = root.groupBy || [];
        return Boolean(
            root.groupByField?.name === "vat" ||
                groupBy.some((group) => String(group).split(":")[0] === "vat")
        );
    }

    get hasVat() {
        return Boolean(this.props.record.data.has_vat && this.props.record.data.vat);
    }

    get hasParent() {
        return Boolean(this.props.record.data.parent_id);
    }

    get duplicateSiblings() {
        const vat = this.props.record.data.vat;
        const records = this.listRoot?.records || [];
        return records.filter(
            (record) =>
                record !== this.props.record &&
                !record.data.parent_id &&
                record.data.has_vat &&
                record.data.vat === vat
        );
    }

    get showButton() {
        return (
            this.isGroupedByVat &&
            this.hasVat &&
            !this.hasParent &&
            this.duplicateSiblings.length > 0
        );
    }

    get partnerName() {
        const data = this.props.record.data;
        return data[this.props.name] || data.complete_name || data.display_name || data.name || "";
    }

    get buttonLabel() {
        return _t("Set as main");
    }

    async onClick(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        await this.orm.call("res.partner", "set_commercial_partner_main", [
            [this.props.record.resId],
        ]);
        await this.env.model?.load();
    }
}

registry.category("fields").add("set_as_main_partner", {
    component: SetAsMainPartnerField,
    displayName: _t("Set as main partner"),
    supportedTypes: ["char"],
    fieldDependencies: [
        { name: "vat", type: "char" },
        { name: "has_vat", type: "boolean" },
        { name: "parent_id", type: "many2one" },
    ],
});
