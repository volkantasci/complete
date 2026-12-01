// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";

export class KnowledgeAnnexePickerDialog extends Component {
    static template = "knowledge.AnnexePickerDialog";
    static components = { Dialog };

    props = useProps({
        articleId: t.number(),
        onLoaded: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            loading: true,
            annexes: [],
        });
        onWillStart(() => this.loadAnnexes());
    }

    async loadAnnexes() {
        this.state.loading = true;
        try {
            this.state.annexes = await this.orm.call(
                "knowledge.article",
                "get_suggested_templates",
                [[this.props.articleId]]
            );
        } finally {
            this.state.loading = false;
        }
    }

    async onPickAnnexe(annexe) {
        const childId = await this.orm.call(
            "knowledge.article",
            "load_suggested_template",
            [[this.props.articleId], annexe.id]
        );
        await this.props.onLoaded(childId);
        this.props.close();
    }
}
