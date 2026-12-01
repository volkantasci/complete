// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class KnowledgeMoveArticleDialog extends Component {
    static template = "knowledge.MoveArticleDialog";
    static components = { Dialog, SelectMenu };

    props = useProps({
        articleId: t.number(),
        articleName: t.string(),
        articleIcon: t.any().optional(false),
        currentCategory: t.string().optional("workspace"),
        onMoved: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.state = proxy({
            selectedValue: undefined,
            groups: [],
            optionsByValue: {},
            loading: true,
        });
        onWillStart(() => this.loadOptions());
    }

    async loadOptions() {
        this.state.loading = true;
        try {
            const parents = await this.orm.call(
                "knowledge.article",
                "get_valid_parent_options",
                [[this.props.articleId]]
            );
            const map = {
                "root:workspace": { category: "workspace", parent_id: false, label: _t("Workspace") },
                "root:private": { category: "private", parent_id: false, label: _t("Private") },
            };
            const articleChoices = parents.map((opt) => {
                const val = `article:${opt.id}`;
                const suffix = opt.root_article_name ? ` (${opt.root_article_name})` : "";
                const label = `${opt.display_name}${suffix}`;
                map[val] = { category: opt.category, parent_id: opt.id, label };
                return { value: val, label };
            });

            this.state.optionsByValue = map;
            this.state.groups = [
                {
                    label: _t("Root Categories"),
                    choices: [
                        { value: "root:workspace", label: _t("Workspace") },
                        { value: "root:private", label: _t("Private") },
                    ],
                },
                ...(articleChoices.length
                    ? [{ label: _t("Articles"), choices: articleChoices }]
                    : []),
            ];
        } finally {
            this.state.loading = false;
        }
    }

    get formattedArticleTitle() {
        return this.props.articleIcon
            ? `${this.props.articleIcon} ${this.props.articleName || _t("Untitled")}`
            : this.props.articleName || _t("Untitled");
    }

    onSelectTarget(value) {
        this.state.selectedValue = value;
    }

    async onConfirmMove() {
        const target = this.state.optionsByValue[this.state.selectedValue];
        if (!target) {
            return;
        }
        const performMove = async () => {
            await this.orm.call("knowledge.article", "move_to", [[this.props.articleId]], {
                parent_id: target.parent_id || false,
                category: target.parent_id ? false : target.category,
            });
            await this.props.onMoved();
            this.props.close();
        };

        if (target.category && target.category !== this.props.currentCategory) {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Confirm Permission Change"),
                body: _t(
                    "Moving this article into %s will update who can view or edit it. Continue?",
                    target.label
                ),
                confirmLabel: _t("Move Article"),
                confirm: performMove,
                cancel: () => {},
            });
        } else {
            await performMove();
        }
    }
}
