// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
// R42/A57: pay-run workspace breadcrumb rename. The hr.payslip.run workspace form
// controller (hr_payroll_batch_form.js) registers its rename host in the shared
// reactive payrunRenameStore. This module patches web.Breadcrumbs so the breadcrumb
// row shows the pencil — and the inline input while editing — only while a host is
// registered; unrelated pages and dialogs have no host, so the control never shows
// there. The pencil is hidden on the small mobile layout with Bootstrap's
// d-none d-lg-inline class.
import { onWillUnmount, proxy } from "@odoo/owl";  // payroll
import { patch } from "@web/core/utils/patch";  // payroll
import { Breadcrumbs } from "@web/search/breadcrumbs/breadcrumbs";  // payroll

export const payrunRenameStore = proxy({ host: null });  // payroll

patch(Breadcrumbs.prototype, {  // payroll
    setup() {  // payroll
        super.setup();  // payroll
        this._onPayrunRenameRequest = () => this.payrunRenameHost?.startRename?.();  // payroll
        this.env.bus?.addEventListener(  // payroll
            "PAYROLL_PAYRUN_RENAME_REQUEST",  // payroll
            this._onPayrunRenameRequest  // payroll
        );  // payroll
        onWillUnmount(() => {  // payroll
            this.env.bus?.removeEventListener(  // payroll
                "PAYROLL_PAYRUN_RENAME_REQUEST",  // payroll
                this._onPayrunRenameRequest  // payroll
            );  // payroll
        });  // payroll
    },

    get payrunRenameHost() {  // payroll
        return payrunRenameStore.host;  // payroll
    },

    get isPayrunRename() {  // payroll
        return Boolean(payrunRenameStore.host);  // payroll
    },

    get payrunRenameEditing() {  // payroll
        return Boolean(payrunRenameStore.host?.editing);  // payroll
    },

    get payrunRenameValue() {  // payroll
        return payrunRenameStore.host?.value || "";  // payroll
    },

    get payrunRenamePlaceholder() {  // payroll
        return payrunRenameStore.host?.name || "";  // payroll
    },

    onPayrunRenameClick() {  // payroll
        payrunRenameStore.host?.startRename?.();  // payroll
    },

    onPayrunRenameInput(ev) {  // payroll
        payrunRenameStore.host?.setValue?.(ev.target.value);  // payroll
    },

    onPayrunRenameKeydown(ev) {  // payroll
        if (ev.key === "Escape") {  // payroll
            ev.preventDefault();  // payroll
            payrunRenameStore.host?.cancelRename?.();  // payroll
        } else if (ev.key === "Enter") {  // payroll
            ev.preventDefault();  // payroll
            payrunRenameStore.host?.saveRename?.();  // payroll
        }  // payroll
    },

    onPayrunRenameBlur() {  // payroll
        payrunRenameStore.host?.saveRename?.();  // payroll
    },
});
