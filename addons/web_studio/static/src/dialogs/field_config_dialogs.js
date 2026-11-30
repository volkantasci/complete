// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";

export class SelectionValuesDialog extends Component {
    static template = "web_studio.SelectionValuesDialog";
    static components = { Dialog };

    props = useProps({
        initialValues: t.array().optional(),
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        const init = (this.props.initialValues || []).map(([val, label]) => ({
            value: val,
            label,
        }));
        this.state = proxy({
            rows: init.length
                ? init
                : [
                      { value: "option_1", label: "Option 1" },
                      { value: "option_2", label: "Option 2" },
                  ],
        });
    }

    onRowInput(idx, ev) {
        const label = ev.target.value;
        this.state.rows[idx].label = label;
        if (!this.state.rows[idx].value || this.state.rows[idx].value.startsWith("option_")) {
            this.state.rows[idx].value =
                label
                    .toLowerCase()
                    .replace(/[^a-z0-9]+/g, "_")
                    .replace(/^_|_$/g, "") || `opt_${idx + 1}`;
        }
    }

    addRow() {
        this.state.rows.push({ value: `option_${this.state.rows.length + 1}`, label: "" });
    }

    removeRow(idx) {
        this.state.rows.splice(idx, 1);
    }

    onConfirm() {
        const cleaned = this.state.rows
            .filter((r) => (r.label || "").trim())
            .map((r, i) => [r.value || `opt_${i + 1}`, r.label.trim()]);
        this.props.onConfirm(cleaned);
        this.props.close();
    }
}

export class RelationFieldDialog extends Component {
    static template = "web_studio.RelationFieldDialog";
    static components = { Dialog };

    props = useProps({
        title: t.string(),
        mode: t.string(), // "many2one" | "many2many" | "one2many" | "related"
        resModel: t.string(),
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            models: [],
            inverseFields: [],
            selectedModel: "",
            newModelName: "",
            selectedInverse: "",
            relatedPath: "",
        });
        onWillStart(async () => {
            if (this.props.mode === "one2many") {
                const invs = await this.orm.searchRead(
                    "ir.model.fields",
                    [
                        ["ttype", "=", "many2one"],
                        ["relation", "=", this.props.resModel],
                        ["store", "=", true],
                    ],
                    ["id", "name", "field_description", "model", "model_id"],
                    { order: "model asc" }
                );
                this.state.inverseFields = (invs || []).map((row) => ({
                    ...row,
                    model_name: (row.model_id && row.model_id[1]) || row.model,
                }));
            } else if (this.props.mode !== "related") {
                this.state.models = await this.orm.searchRead(
                    "ir.model",
                    [["transient", "=", false]],
                    ["id", "name", "model"],
                    { order: "name asc" }
                );
            }
        });
    }

    get canConfirm() {
        if (this.props.mode === "one2many") {
            return Boolean(this.state.selectedInverse);
        }
        if (this.props.mode === "related") {
            return Boolean((this.state.relatedPath || "").trim());
        }
        return Boolean(this.state.selectedModel || (this.state.newModelName || "").trim());
    }

    onModelChange(ev) {
        this.state.selectedModel = ev.target.value;
    }

    onNewModelInput(ev) {
        this.state.newModelName = ev.target.value;
    }

    onInverseChange(ev) {
        this.state.selectedInverse = ev.target.value;
    }

    onRelatedInput(ev) {
        this.state.relatedPath = ev.target.value;
    }

    onConfirm() {
        if (this.props.mode === "one2many") {
            const [relation, relation_field] = this.state.selectedInverse.split("|");
            this.props.onConfirm({ relation, relation_field });
        } else if (this.props.mode === "related") {
            this.props.onConfirm({ related: this.state.relatedPath.trim() });
        } else {
            this.props.onConfirm({
                relation: this.state.selectedModel || null,
                new_model_name: (this.state.newModelName || "").trim() || null,
            });
        }
        this.props.close();
    }
}

export class SmartButtonDialog extends Component {
    static template = "web_studio.SmartButtonDialog";
    static components = { Dialog };

    props = useProps({
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        this.state = proxy({ label: "", methodName: "" });
    }

    onLabelInput(ev) {
        this.state.label = ev.target.value;
    }

    onMethodInput(ev) {
        this.state.methodName = ev.target.value;
    }

    onConfirm() {
        this.props.onConfirm({
            string: this.state.label.trim(),
            name: (this.state.methodName || "").trim() || "action_custom",
        });
        this.props.close();
    }
}

export class FilterCreatorDialog extends Component {
    static template = "web_studio.FilterCreatorDialog";
    static components = { Dialog };

    props = useProps({
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        this.state = proxy({ label: "", domain: "[]" });
    }

    onLabelInput(ev) {
        this.state.label = ev.target.value;
    }

    onDomainInput(ev) {
        this.state.domain = ev.target.value;
    }

    onConfirm() {
        this.props.onConfirm({
            string: this.state.label.trim(),
            domain: (this.state.domain || "[]").trim() || "[]",
        });
        this.props.close();
    }
}

export class ViewActivateConfigDialog extends Component {
    static template = "web_studio.ViewActivateConfigDialog";
    static components = { Dialog };

    props = useProps({
        resModel: t.string(),
        viewType: t.string(),
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        this.fieldSvc = useService("field");
        this.state = proxy({
            dateFields: [],
            partnerFields: [],
            dateStart: "",
            dateStop: "",
            partnerField: "",
        });
        onWillStart(async () => {
            const fields = await this.fieldSvc.loadFields(this.props.resModel);
            const entries = Object.entries(fields || {});
            this.state.dateFields = entries
                .filter(([, meta]) => meta.type === "date" || meta.type === "datetime")
                .map(([name, meta]) => ({ name, string: meta.string || name }));
            this.state.partnerFields = entries
                .filter(([, meta]) => meta.type === "many2one" && meta.relation === "res.partner")
                .map(([name, meta]) => ({ name, string: meta.string || name }));
            if (this.state.dateFields.length) {
                this.state.dateStart = this.state.dateFields[0].name;
                this.state.dateStop =
                    (this.state.dateFields[1] && this.state.dateFields[1].name) ||
                    this.state.dateFields[0].name;
            }
            if (this.state.partnerFields.length) {
                this.state.partnerField = this.state.partnerFields[0].name;
            }
        });
    }

    get canSave() {
        if (this.props.viewType === "map") {
            return Boolean(this.state.partnerField);
        }
        return Boolean(this.state.dateStart);
    }

    onPartnerChange(ev) {
        this.state.partnerField = ev.target.value;
    }

    onStartChange(ev) {
        this.state.dateStart = ev.target.value;
    }

    onStopChange(ev) {
        this.state.dateStop = ev.target.value;
    }

    onConfirm() {
        const attrs =
            this.props.viewType === "map"
                ? { res_partner: this.state.partnerField }
                : { date_start: this.state.dateStart, date_stop: this.state.dateStop };
        this.props.onConfirm(attrs);
        this.props.close();
    }
}
