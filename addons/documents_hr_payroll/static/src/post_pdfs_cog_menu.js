// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from '@odoo/owl';  // doc-pay

export class PostPdfsCogMenu extends Component {  // doc-pay
    static template = 'documents_hr_payroll.PostPdfsCogMenu';  // doc-pay

    props = useProps({
        declarations: t.array(t.any()),  // doc-pay
        onPost: t.function(),
        onResend: t.function.optional(),  // doc-pay
    });

    setup() {
        this.state = proxy({
            menuOpen: false,
            posting: false,
        });
    }

    toggleMenu() {
        this.state.menuOpen = !this.state.menuOpen;  // doc-pay
    }

    async postPdfs() {
        this.state.menuOpen = false;  // doc-pay
        this.state.posting = true;
        try {
            await this.props.onPost(this.props.declarations);  // doc-pay
        } finally {
            this.state.posting = false;
        }
    }

    resendPdfs() {
        this.state.menuOpen = false;  // doc-pay
        if (this.props.onResend) {
            this.props.onResend(this.props.declarations);  // doc-pay
        }
    }
}
