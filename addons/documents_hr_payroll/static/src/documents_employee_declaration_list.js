// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from '@odoo/owl';

export class DocumentsEmployeeDeclarationListController extends Component {
    static template = 'documents_hr_payroll.DocumentsEmployeeDeclarationList';

    props = useProps({
        declarations: t.array(t.any()),
        onPost: t.function.optional(),
        onSeeDocuments: t.function.optional(),
    });

    setup() {
        this.state = proxy({
            loading: true,
            rows: [],
        });
        onWillStart(async () => {
            this.state.rows = this.props.declarations || [];
            this.state.loading = false;
        });
    }

    postDeclaration(declaration) {
        if (this.props.onPost) {
            this.props.onPost([declaration]);
        }
    }

    seeDocuments(declaration) {
        if (this.props.onSeeDocuments) {
            this.props.onSeeDocuments(declaration);
        }
    }
}
