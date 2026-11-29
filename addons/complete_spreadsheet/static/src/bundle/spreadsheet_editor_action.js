// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Model } from "@odoo/o-spreadsheet";
import {
    Component,
    markRaw,
    onWillStart,
    onWillUnmount,
    proxy,
    useListener,
    useProps,
} from "@odoo/owl";
import { SpreadsheetComponent } from "@spreadsheet/actions/spreadsheet_component";
import { createDefaultCurrency } from "@spreadsheet/currency/helpers";
import { OdooDataProvider } from "@spreadsheet/data_sources/odoo_data_provider";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class CompleteSpreadsheetEditorAction extends Component {
    static template = "complete_spreadsheet.EditorAction";
    static path = "complete-spreadsheet-editor";
    static components = { SpreadsheetComponent };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notification = useService("notification");

        this.state = proxy({
            spreadsheetId: null,
            name: "",
            revisionCount: 1,
            dirty: false,
            saving: false,
            error: null,
        });
        this.model = null;

        onWillStart(async () => {
            const params = this.props.action?.params || {};
            const activeId = params.spreadsheet_id || this.props.action?.context?.active_id;
            if (!activeId) {
                this.state.error = _t("No spreadsheet workbook specified.");
                return;
            }
            const payload = await this.orm.call(
                "complete.spreadsheet",
                "get_editor_payload",
                [activeId]
            );
            this.state.spreadsheetId = payload.id;
            this.state.name = payload.name;
            this.state.revisionCount = payload.revision_count;

            const odooDataProvider = new OdooDataProvider(this.env);
            const config = {
                mode: "normal",
                custom: {
                    env: this.env,
                    orm: this.orm,
                    odooDataProvider,
                },
                defaultCurrency: createDefaultCurrency(payload.default_currency),
            };
            const model = new Model(payload.snapshot, config);
            odooDataProvider.addEventListener("data-source-updated", () =>
                model.dispatch("EVALUATE_CELLS")
            );
            this._onModelUpdate = () => {
                this.state.dirty = true;
            };
            model.on("update", this, this._onModelUpdate);
            this.model = markRaw(model);
        });

        onWillUnmount(() => {
            if (this.model && this._onModelUpdate) {
                this.model.off("update", this, this._onModelUpdate);
            }
        });

        useListener(window, "keydown", (ev) => {
            if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "s") {
                ev.preventDefault();
                this.saveWorkbook();
            }
        });
    }

    onTitleInput(ev) {
        this.state.name = ev.target.value;
        this.state.dirty = true;
    }

    async saveWorkbook() {
        if (!this.model || !this.state.spreadsheetId || this.state.saving) {
            return;
        }
        this.state.saving = true;
        try {
            const exported = this.model.exportData();
            const res = await this.orm.call("complete.spreadsheet", "save_editor_snapshot", [
                this.state.spreadsheetId,
                exported,
                this.state.name,
            ]);
            this.state.name = res.name;
            this.state.revisionCount = res.revision_count;
            this.state.dirty = false;
            this.notification.add(_t("Spreadsheet saved (v%s).", res.revision_count), {
                type: "success",
            });
        } catch (err) {
            this.notification.add(err.message || _t("Failed to save spreadsheet."), {
                type: "danger",
            });
        } finally {
            this.state.saving = false;
        }
    }

    async publishToDashboard() {
        if (!this.state.spreadsheetId) {
            return;
        }
        if (this.state.dirty) {
            await this.saveWorkbook();
        }
        const res = await this.orm.call("complete.spreadsheet", "action_publish_to_dashboard", [
            this.state.spreadsheetId,
        ]);
        this.notification.add(_t("Published '%s' to Dashboards.", res.name), {
            type: "success",
        });
    }

    backToList() {
        this.actionService.doAction("complete_spreadsheet.action_complete_spreadsheet");
    }
}

registry
    .category("actions")
    .add("complete_spreadsheet_editor", CompleteSpreadsheetEditorAction, { force: true });
