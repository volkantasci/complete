// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";

export class PostPdfsCogMenu extends Component {
    static template = "documents_hr_payroll.PostPdfsCogMenu";

    props = useProps({
        declarations: t.array(t.any()),
        onPost: t.function(),
        onResend: t.function.optional(),
    });

    setup() {
        this.state = proxy({
            menuOpen: false,
            posting: false,
        });
    }

    toggleMenu() {
        this.state.menuOpen = !this.state.menuOpen;
    }

    async postPdfs() {
        this.state.menuOpen = false;
        this.state.posting = true;
        try {
            await this.props.onPost(this.props.declarations);
        } finally {
            this.state.posting = false;
        }
    }

    resendPdfs() {
        this.state.menuOpen = false;
        if (this.props.onResend) {
            this.props.onResend(this.props.declarations);
        }
    }
}
