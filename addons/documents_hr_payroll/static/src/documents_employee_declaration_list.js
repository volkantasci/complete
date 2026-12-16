// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from '@odoo/owl';  // doc-pay

export class DocumentsEmployeeDeclarationListController extends Component {  // doc-pay
    static template = 'documents_hr_payroll.DocumentsEmployeeDeclarationList';  // doc-pay

    props = useProps({
        declarations: t.array(t.any()),  // doc-pay
        onPost: t.function.optional(),  // doc-pay
        onSeeDocuments: t.function.optional(),  // doc-pay
    });

    setup() {
        this.state = proxy({
            loading: true,
            rows: [],
        });
        onWillStart(async () => {
            this.state.rows = this.props.declarations || [];  // doc-pay
            this.state.loading = false;
        });
    }

    postDeclaration(declaration) {  // doc-pay
        if (this.props.onPost) {
            this.props.onPost([declaration]);  // doc-pay
        }
    }

    seeDocuments(declaration) {
        if (this.props.onSeeDocuments) {  // doc-pay
            this.props.onSeeDocuments(declaration);  // doc-pay
        }
    }
}
