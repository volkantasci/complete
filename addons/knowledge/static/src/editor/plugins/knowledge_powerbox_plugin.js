// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { isHtmlContentSupported } from "@html_editor/core/selection_plugin";
import { Plugin } from "@html_editor/plugin";
import { closestElement } from "@html_editor/utils/dom_traversal";
import { withSequence } from "@html_editor/utils/resource";
import { _t } from "@web/core/l10n/translation";
import { KnowledgeCalendarConfigDialog } from "@knowledge/components/calendar_config_dialog/calendar_config_dialog";

const BLOCKED_ANCESTORS = ".o_editor_banner, table, [data-embedded]";

const ITEM_VIEW_PRESETS = {
    kanban_stages: {
        actionXmlId: "knowledge.knowledge_article_item_action_stages",
        viewType: "kanban",
        label: _t("Article Items"),
    },
    cards: {
        actionXmlId: "knowledge.knowledge_article_item_action",
        viewType: "kanban",
        label: _t("Article Items"),
    },
    list: {
        actionXmlId: "knowledge.knowledge_article_item_action",
        viewType: "list",
        label: _t("Article Items"),
    },
    calendar: {
        actionXmlId: "knowledge.knowledge_article_action_item_calendar",
        viewType: "calendar",
        label: _t("Article Items Calendar"),
    },
};

export class KnowledgePowerboxPlugin extends Plugin {
    static id = "knowledgePowerbox";
    static dependencies = ["selection", "dom", "history", "dialog", "embeddedComponents"];

    resources = {
        powerbox_categories: withSequence(65, { id: "knowledge", name: _t("Knowledge") }),
        user_commands: this._buildUserCommands(),
        powerbox_items: this._buildPowerboxEntries(),
    };

    _buildUserCommands() {
        const allowBlock = (sel) => this._canInsertBlock(sel);
        const allowExcept = (embeddedName) => (sel) =>
            isHtmlContentSupported(sel) &&
            !closestElement(sel.anchorNode, `[data-embedded='${embeddedName}']`);

        return [
            {
                id: "insertKnowledgeIndex",
                title: _t("Index"),
                description: _t("Show nested articles"),
                icon: "list_alt",
                isAvailable: allowBlock,
                run: () => this.insertIndexBlock(),
            },
            {
                id: "insertKnowledgeItemKanban",
                title: _t("Item Kanban"),
                description: _t("Insert a Kanban view of article items"),
                icon: "view_kanban",
                isAvailable: allowBlock,
                run: () => this.insertItemView("kanban_stages"),
            },
            {
                id: "insertKnowledgeItemCards",
                title: _t("Item Cards"),
                description: _t("Insert a Card view of article items"),
                icon: "contact_page",
                isAvailable: allowBlock,
                run: () => this.insertItemView("cards"),
            },
            {
                id: "insertKnowledgeItemList",
                title: _t("Item List"),
                description: _t("Insert a List view of article items"),
                icon: "view_list",
                isAvailable: allowBlock,
                run: () => this.insertItemView("list"),
            },
            {
                id: "insertKnowledgeItemCalendar",
                title: _t("Item Calendar"),
                description: _t("Insert a Calendar view of article items"),
                icon: "calendar_today",
                isAvailable: allowBlock,
                run: () => this.openItemCalendarConfig(),
            },
            {
                id: "insertKnowledgeClipboard",
                title: _t("Clipboard"),
                description: _t("Add a copyable snippet block"),
                icon: "content_paste",
                isAvailable: allowExcept("clipboard"),
                run: () => this.insertClipboardBlock(),
            },
            {
                id: "insertKnowledgeFoldable",
                title: _t("Foldable Section"),
                description: _t("Hide details inside a collapsible switch block"),
                icon: "chevron_forward",
                isAvailable: allowExcept("foldableSection"),
                run: () => this.insertFoldableBlock(),
            },
        ];
    }

    _buildPowerboxEntries() {
        const specs = [
            [10, "knowledge", "insertKnowledgeIndex", [_t("sub-articles"), _t("tree"), _t("children")]],
            [20, "knowledge", "insertKnowledgeItemKanban", [_t("board"), _t("stages"), _t("database")]],
            [30, "knowledge", "insertKnowledgeItemCards", [_t("gallery"), _t("cards"), _t("database")]],
            [40, "knowledge", "insertKnowledgeItemList", [_t("table"), _t("items"), _t("database")]],
            [50, "knowledge", "insertKnowledgeItemCalendar", [_t("schedule"), _t("dates"), _t("database")]],
            [55, "media", "insertKnowledgeClipboard", [_t("template"), _t("snippet"), _t("copy")]],
            [55, "structure", "insertKnowledgeFoldable", [_t("toggle"), _t("collapse"), _t("accordion")]],
        ];
        return specs.map(([seq, categoryId, commandId, keywords]) =>
            withSequence(seq, { categoryId, commandId, keywords })
        );
    }

    _canInsertBlock(selection) {
        return (
            isHtmlContentSupported(selection) &&
            !closestElement(selection.anchorNode, BLOCKED_ANCESTORS)
        );
    }

    _activeArticleId() {
        return this.config.getRecordInfo?.()?.resId || false;
    }

    _createProtectedHost(embeddedKind, embeddedProps = null) {
        const host = this.document.createElement("div");
        host.setAttribute("data-embedded", embeddedKind);
        host.setAttribute("data-oe-protected", "true");
        if (embeddedProps) {
            host.setAttribute("data-embedded-props", JSON.stringify(embeddedProps));
        }
        return host;
    }

    _insertEmbeddedNode(node) {
        const trailing = this.document.createElement("p");
        trailing.innerHTML = "<br>";
        this.dependencies.dom.insert(node);
        this.dependencies.dom.insert(trailing);
        this.dependencies.history.addStep();
    }

    insertClipboardBlock() {
        const host = this._createProtectedHost("clipboard");
        const editable = this.document.createElement("div");
        editable.setAttribute("data-embedded-editable", "clipboardContent");
        editable.innerHTML = "<p><br></p>";
        host.appendChild(editable);
        this._insertEmbeddedNode(host);
    }

    insertFoldableBlock() {
        const host = this._createProtectedHost("foldableSection", { isOpen: true });
        for (const [slotName, placeholder] of [
            ["title", _t("Add a title to your section")],
            ["content", _t("Type something inside this section")],
        ]) {
            const slotEl = this.document.createElement("div");
            slotEl.setAttribute("data-embedded-editable", slotName);
            slotEl.innerHTML = `<p>${placeholder}</p>`;
            host.appendChild(slotEl);
        }
        this._insertEmbeddedNode(host);
    }

    insertIndexBlock() {
        const host = this._createProtectedHost("articleIndex", {
            articleId: this._activeArticleId(),
            showNested: true,
        });
        this._insertEmbeddedNode(host);
    }

    async insertItemView(kind, extraConfig = {}) {
        const artId = this._activeArticleId();
        if (kind === "kanban_stages" && artId && this.config.knowledgeEnsureStages) {
            await this.config.knowledgeEnsureStages(artId);
        }
        const preset = ITEM_VIEW_PRESETS[kind] || ITEM_VIEW_PRESETS.cards;
        const baseContext = {
            active_id: artId,
            default_parent_id: artId,
            default_is_article_item: true,
        };
        if (kind === "calendar") {
            baseContext.default_mode = extraConfig.defaultScale || "month";
            baseContext.knowledge_calendar_config = extraConfig;
        }
        const viewProps = {
            actionXmlId: preset.actionXmlId,
            resModel: "knowledge.article",
            viewType: preset.viewType,
            displayName: extraConfig.displayName || preset.label,
            context: baseContext,
        };
        this._insertEmbeddedNode(this._createProtectedHost("view", { viewProps }));
    }

    openItemCalendarConfig() {
        const defs = this.config.getRecordInfo?.()?.data?.article_properties_definition || [];
        this.dependencies.dialog.addDialog(KnowledgeCalendarConfigDialog, {
            propertiesDefinition: Array.isArray(defs) ? defs : [],
            onConfirm: async (calConfig) => this.insertItemView("calendar", calConfig),
        });
    }
}
