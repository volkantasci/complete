// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";  // payroll
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { _t } from "@web/core/l10n/translation";  // payroll
import { formatDate } from "@web/core/l10n/dates";  // payroll
import { useService } from "@web/core/utils/hooks";  // payroll
import { formatMonetary } from "@web/views/fields/formatters";  // payroll
import { monetaryField as coreMonetaryField } from "@web/views/fields/monetary/monetary_field";  // payroll
import { standardFieldProps } from "@web/views/fields/standard_field_props";  // payroll
import { x2ManyField as coreX2ManyField } from "@web/views/fields/x2many/x2many_field";  // payroll

export class GenericPayrollField extends Component {  // payroll
    static template = "hr_payroll.PayrollFieldValue";  // payroll

    props = useProps({ ...standardFieldProps });  // payroll

    get displayValue() {
        const value = this.props.record.data[this.props.name];  // payroll
        const fieldDef = this.props.record.fields?.[this.props.name];  // payroll
        if (Array.isArray(value)) {
            return value.length;
        }
        if (value && typeof value === "object") {  // payroll
            if (value.display_name !== undefined) {  // payroll
                return value.display_name;
            }
            if (value.id !== undefined) {
                return value.id;
            }
        }
        if (fieldDef?.type === "selection" && Array.isArray(fieldDef.selection)) {  // payroll
            const found = fieldDef.selection.find(([key]) => key === value);  // payroll
            if (found) {
                return found[1];
            }
        }
        if ((fieldDef?.type === "monetary" || fieldDef?.type === "float") && typeof value === "number") {  // payroll
            return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });  // payroll
        }
        if (this.props.type === "binary" && this.props.record.data[this.props.name]) {  // payroll
            return this.props.record.data.payment_report_filename || "Download";  // payroll
        }
        return value === false || value === undefined || value === null ? "" : value;  // payroll
    }
}

export class ActionableWarningsField extends Component {  // payroll
    static template = "hr_payroll.ActionableWarnings";  // payroll

    props = useProps({ ...standardFieldProps });  // payroll

    get issues() {
        const value = this.props.record.data[this.props.name];  // payroll
        return Array.isArray(value) ? value : [];  // payroll
    }
}

export class PayrollStatusBadge extends Component {  // payroll
    static template = "hr_payroll.PayrollStatusBadge";  // payroll

    props = useProps({ ...standardFieldProps });  // payroll

    get value() {
        return this.props.record.data[this.props.name];  // payroll
    }

    get label() {
        const fieldDef = this.props.record.fields?.[this.props.name];  // payroll
        const selection = fieldDef?.selection || [];  // payroll
        const found = selection.find(([key]) => key === this.value);  // payroll
        return found ? found[1] : this.value || "";  // payroll
    }

    get badgeClass() {
        return "o_hr_payroll_status_" + (this.value || "unknown");  // payroll
    }
}

export class PayrollConfigTimelineField extends GenericPayrollField {  // payroll
    static template = "hr_payroll.PayrollConfigTimeline";  // payroll

    get displayValue() {
        const value = this.props.record.data[this.props.name];  // payroll
        return value && value.display_name ? value.display_name : super.displayValue;  // payroll
    }
}

export class PayslipHeader extends Component {  // payroll
    static template = "hr_payroll.PayslipHeader";  // payroll

    props = useProps({ record: t.object(), readonly: t.boolean().optional() });  // payroll

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ fetchedEmployeeName: "" });
        this._fetchedEmpId = null;
        onWillStart(async () => {
            await this._ensureEmployeeName(this.props.record);
        });
        onWillUpdateProps(async (nextProps) => {
            await this._ensureEmployeeName(nextProps.record);
        });
    }

    async _ensureEmployeeName(record) {
        const emp = record?.data?.employee_id;
        const empId = Array.isArray(emp) ? emp[0] : emp?.id;
        const known = Array.isArray(emp) ? emp[1] : (emp?.display_name || emp?.name || "");
        if (known) {
            this.state.fetchedEmployeeName = known;
            this._fetchedEmpId = empId;
            return;
        }
        if (!empId || this._fetchedEmpId === empId) {
            return;
        }
        this._fetchedEmpId = empId;
        const rows = await this.orm.read("hr.employee", [empId], ["name"]).catch(() => []);
        if (rows && rows[0]?.name) {
            this.state.fetchedEmployeeName = rows[0].name;
        }
    }

    get data() {
        return this.props.record.data;  // payroll
    }

    get employee() {
        return this.data.employee_id || false;  // payroll
    }

    get employeeId() {
        if (!this.employee) {
            return false;
        }
        return Array.isArray(this.employee) ? this.employee[0] : this.employee.id;  // payroll
    }

    get employeeName() {
        if (this.state.fetchedEmployeeName) {
            return this.state.fetchedEmployeeName;
        }
        if (Array.isArray(this.employee) && this.employee[1]) {
            return this.employee[1];
        }
        return this.employee?.display_name || this.employee?.name || this.data.name || "";  // payroll
    }

    get avatarUrl() {
        return this.employeeId ? `/web/image/hr.employee/${this.employeeId}/avatar_128` : "";  // payroll
    }

    get period() {
        const start = this.data.date_from ? formatDate(this.data.date_from, { format: "MMM d" }) : "";  // payroll
        const stop = this.data.date_to ? formatDate(this.data.date_to, { format: "MMM d" }) : "";  // payroll
        return start && stop ? `${start} \u2192 ${stop}` : start || stop;  // payroll
    }

    get currencyId() {
        return this.data.currency_id ? this.data.currency_id.id : undefined;  // payroll
    }

    get netSalary() {
        return formatMonetary(this.data.net_wage || 0, { currencyId: this.currencyId });  // payroll
    }

    get workedDays() {
        return `${Math.round(this.data.sum_worked_days || 0)} Days`;  // payroll
    }

    get workedHours() {
        return `${Math.round(this.data.sum_worked_hours || 0)}h`;  // payroll
    }
}

export class PayslipTiles extends Component {  // payroll
    static template = "hr_payroll.PayslipTiles";  // payroll

    props = useProps({ record: t.object(), readonly: t.boolean().optional() });  // payroll

    setup() {
        this.action = useService("action");  // payroll
        this.dialog = useService("dialog");  // payroll
        this.orm = useService("orm");  // payroll
        this.state = proxy({ workedDays: [], inputs: [] });  // payroll
        this._loadedKey = null;  // payroll
        onWillStart(async () => {
            await this._loadTiles(this.props.record);
        });
        onWillUpdateProps(async (nextProps) => {
            await this._loadTiles(nextProps.record);
        });
    }

    async _loadTiles(record) {
        const slipId = record?.resId;
        const stateKey = `${slipId || 0}|${record?.data?.state || ""}|${record?.data?.net_wage || 0}|${record?.data?.sum_worked_days || 0}`;
        if (!slipId) {
            this.state.workedDays = [];
            this.state.inputs = [];
            return;
        }
        if (this._loadedKey === stateKey) {
            return;
        }
        this._loadedKey = stateKey;
        const [wdRows, inRows] = await Promise.all([
            this.orm.searchRead(
                "hr.payslip.worked_days",
                [["payslip_id", "=", slipId]],
                ["name", "code", "work_entry_type_id", "number_of_days", "number_of_hours", "amount"]
            ).catch(() => []),
            this.orm.searchRead(
                "hr.payslip.input",
                [["payslip_id", "=", slipId]],
                ["name", "code", "salary_rule_id", "custom_name", "amount", "user_instructions"]
            ).catch(() => []),
        ]);
        this.state.workedDays = wdRows || [];
        this.state.inputs = inRows || [];
    }

    get data() {
        return this.props.record.data;  // payroll
    }

    get currencyId() {
        return this.data.currency_id ? this.data.currency_id.id : undefined;  // payroll
    }

    get workedDays() {
        return (this.state.workedDays || []).map((row) => {  // payroll
            const wetName = Array.isArray(row.work_entry_type_id) ? row.work_entry_type_id[1] : "";
            const name = row.name || wetName || row.code || "Work";  // payroll
            return {
                id: row.id,
                name,
                badge: this.badgeFor(name),
                days: this.formatNumber(row.number_of_days),  // payroll
                hours: this.formatNumber(row.number_of_hours),  // payroll
                amount: formatMonetary(row.amount || 0, { currencyId: this.currencyId }),  // payroll
            };
        });
    }

    get inputs() {
        return (this.state.inputs || []).map((row) => {  // payroll
            const ruleLabel = Array.isArray(row.salary_rule_id) ? row.salary_rule_id[1] : "";
            const ruleName = ruleLabel || row.name || row.code || "Input";  // payroll
            const custom = row.custom_name || "";  // payroll
            return {
                id: row.id,
                name: ruleName,
                description: custom && custom !== ruleName ? custom : "",  // payroll
                amount: formatMonetary(row.amount || 0, { currencyId: this.currencyId }),  // payroll
            };
        });
    }

    get canAddInputs() {
        return Boolean(this.props.record.resId) && this.data.state === "draft";  // payroll
    }

    get isCompanyExecutive() {
        return Boolean(this.data.is_company_executive);  // payroll
    }

    get showWorkedDays() {
        return !this.isCompanyExecutive;  // payroll
    }

    get instructionTooltip() {
        const rows = this.state.inputs || [];  // payroll
        const text = rows.map((row) => row.user_instructions || "").join(" ").replace(/<[^>]*>/g, " ").trim();
        return text || "";  // payroll
    }

    badgeFor(name) {
        const lower = (name || "").toLowerCase();  // payroll
        if (lower.includes("leave") || lower.includes("time off") || lower.includes("pto")) {  // payroll
            return "PTO";
        }
        const words = (name || "").split(/\s+/).filter(Boolean);  // payroll
        if (!words.length) {
            return "?";
        }
        if (words.length === 1) {
            return words[0].slice(0, 1).toUpperCase();  // payroll
        }
        return words.slice(0, 3).map((word) => word[0].toUpperCase()).join("");  // payroll
    }

    formatNumber(value) {
        const number = Number(value || 0);  // payroll
        return Number.isInteger(number) ? String(number) : number.toFixed(2);  // payroll
    }

    get hasManualLineEdits() {
        const list = this.props.record.data.line_ids;  // payroll
        const records = list?.records || [];  // payroll
        return records.some(  // payroll
            (line) => line.data?.manually_modified || line.dirty  // payroll
        );  // payroll
    }

    async openAddInputs() {
        if (!this.props.record.resId) {  // payroll
            return;
        }
        if (this.hasManualLineEdits) {  // payroll
            // R20/W2: adding an input triggers a recompute server-side, which  // payroll
            // discards hand edits; ask before opening the input wizard.  // payroll
            this.dialog.add(ConfirmationDialog, {  // payroll
                title: _t("Recompute Payslip"),  // payroll
                body: _t(  // payroll
                    "Manual line edits will be discarded when this payslip is recomputed. Continue?"  // payroll
                ),  // payroll
                confirmLabel: _t("Recompute"),  // payroll
                cancelLabel: _t("Discard"),  // payroll
                confirm: () => this._openAddInputsDialog(),  // payroll
                cancel: () => {},  // payroll
                dismiss: () => {},  // payroll
            });  // payroll
            return;
        }
        await this._openAddInputsDialog();
    }

    async _openAddInputsDialog() {
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: "Create Payslip Inputs",
                res_model: "hr.payslip.input.wizard",
                view_mode: "form",
                views: [[false, "form"]],
                target: "new",
                context: { default_payslip_id: this.props.record.resId },
            },
            {
                onClose: async () => {
                    this._loadedKey = null;
                    await this.props.record.model.load();
                    await this._loadTiles(this.props.record);
                },
            }
        );
    }
}

export class PayslipPdfPreview extends Component {  // payroll
    static template = "hr_payroll.PayslipPdfPreview";  // payroll

    props = useProps({ record: t.object(), readonly: t.boolean().optional() });  // payroll

    setup() {
        this.ui = useService("ui");
        this.state = proxy({ collapsed: false });  // payroll
    }

    get visible() {
        const st = this.props.record.data.state;
        return Boolean(
            this.props.record.resId &&
            (this.props.record.data.pdf_preview || st === "validated" || st === "paid") &&  // payroll
            !this.ui.isSmall
        );
    }

    get pdfUrl() {
        return `/report/html/hr_payroll.report_payslip_lang/${this.props.record.resId}`;  // payroll
    }

    toggle() {
        this.state.collapsed = !this.state.collapsed;  // payroll
    }
}

export class PayslipShowAllToggle extends Component {  // payroll
    static template = "hr_payroll.PayslipShowAllToggle";  // payroll

    props = useProps({
        record: t.object().optional(),  // payroll
        fieldName: t.string().optional(),  // payroll
    });

    setup() {
        this.state = proxy({ showAll: false });  // payroll
    }

    toggle() {
        this.state.showAll = !this.state.showAll;  // payroll
        const formEl = document.querySelector(".o_hr_payroll_payslip_form");
        if (formEl) {
            formEl.classList.toggle("o_hr_payroll_show_all_lines", this.state.showAll);
        }
    }
}

export class UnpaidItemsLink extends Component {  // payroll
    static template = "hr_payroll.UnpaidItemsLink";  // payroll

    props = useProps({
        record: t.object().optional(),  // payroll
        fieldName: t.string().optional(),  // payroll
    });
}

const FIELD_WIDGETS = {
    salary_rule_style: ["selection"],  // payroll
    salary_attachment_2many: ["many2many"],  // payroll
    payrun_binary: ["binary"],
    many2one_bank_partner: ["many2one"],  // payroll
    float_with_suffix: ["float", "monetary"],  // payroll
    amount_with_rule_unit: ["float", "monetary"],  // payroll
    input_unit_tile: ["float", "monetary"],  // payroll
    salary_rule_unit_tile: ["float", "monetary"],  // payroll
    work_entry_type_tile: ["many2one"],  // payroll
    formatted_text_preview: ["text", "html", "char"],  // payroll
    "list.warning_color_badge": ["selection", "integer"],  // payroll
    whitelisted_radio: ["selection"],  // payroll
    filterable_radio: ["selection"],  // payroll
    explanation_tooltip: ["text", "char"],  // payroll
};

for (const [widgetName, supportedTypes] of Object.entries(FIELD_WIDGETS)) {  // payroll
    registry.category("fields").add(widgetName, {  // payroll
        component: GenericPayrollField,  // payroll
        supportedTypes,
    });
}

const fieldsRegistry = registry.category("fields");  // payroll
const one2manyField = fieldsRegistry.get("one2many", null) || coreX2ManyField;  // payroll
if (one2manyField) {
    fieldsRegistry.add("payslip_lines_2many", one2manyField);  // payroll
}

fieldsRegistry.add("actionable_warnings", {  // payroll
    component: ActionableWarningsField,  // payroll
    supportedTypes: ["json", "char", "text"],  // payroll
});

fieldsRegistry.add("payroll_config_timeline", {  // payroll
    component: PayrollConfigTimelineField,  // payroll
    supportedTypes: ["many2one"],
});

fieldsRegistry.add("dropdown_selection_badge", {  // payroll
    component: PayrollStatusBadge,  // payroll
    supportedTypes: ["selection"],  // payroll
});

const avatarEmployeeField = fieldsRegistry.get("many2one_avatar_employee", null);  // payroll
fieldsRegistry.add(
    "many2one_avatar_employee_payroll",  // payroll
    avatarEmployeeField || {
        component: GenericPayrollField,  // payroll
        supportedTypes: ["many2one"],
    }
);

const monetaryField = fieldsRegistry.get("monetary", null) || coreMonetaryField;  // payroll
for (const alias of ["payrun_kpi", "payslip_summary_figure"]) {  // payroll
    fieldsRegistry.add(
        alias,
        monetaryField || {
            component: GenericPayrollField,  // payroll
            supportedTypes: ["monetary", "float"],  // payroll
        }
    );
}

registry.category("view_widgets").add("payslip_show_all_toggle", {  // payroll
    component: PayslipShowAllToggle,  // payroll
});

registry.category("view_widgets").add("unpaid_items_link", {  // payroll
    component: UnpaidItemsLink,
});

registry.category("view_widgets").add("payslip_header", {  // payroll
    component: PayslipHeader,
});

registry.category("view_widgets").add("payslip_tile_grid", {  // payroll
    component: PayslipTiles,
});

registry.category("view_widgets").add("payslip_pdf_preview", {  // payroll
    component: PayslipPdfPreview,
});
