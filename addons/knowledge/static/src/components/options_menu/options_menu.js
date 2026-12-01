// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { formatDateTime } from "@web/core/l10n/dates";

export class KnowledgeOptionsMenu extends Component {
    static template = "knowledge.OptionsMenu";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        record: t.object(),
        isPortal: t.boolean().optional(false),
        hasProperties: t.boolean().optional(false),
        propertiesPanelOpen: t.boolean().optional(false),
        onToggleIcon: t.function(),
        onToggleCover: t.function(),
        onAddProperties: t.function(),
        onToggleFullWidth: t.function(),
        onMoveTo: t.function(),
        onToggleLock: t.function(),
        onDuplicate: t.function(),
        onOpenHistory: t.function(),
        onToggleArticleItem: t.function(),
        onDownloadPdf: t.function(),
        onToggleTemplateGallery: t.function(),
        onSendToTrash: t.function(),
        onRestore: t.function(),
    });

    get data() {
        return this.props.record.data;
    }

    get isActive() {
        return Boolean(this.data.active);
    }

    get isTrashed() {
        return Boolean(!this.data.active && this.data.to_delete);
    }

    get canWrite() {
        return Boolean(this.data.user_can_write);
    }

    get canEditUnlocked() {
        return this.isActive && this.canWrite && !this.data.is_locked;
    }

    get isRoot() {
        return !this.data.parent_id;
    }

    get showAddProperties() {
        return !this.props.isPortal && !this.props.hasProperties && !this.props.propertiesPanelOpen;
    }

    get showVersionHistory() {
        if (this.props.isPortal || !this.canWrite) {
            return false;
        }
        const meta = this.data.html_field_history_metadata?.body;
        if (Array.isArray(meta) && meta.length > 0) {
            return true;
        }
        const editDt = this.data.last_edition_date;
        const createDt = this.data.create_date;
        return Boolean(editDt && createDt && editDt.toMillis?.() !== createDt.toMillis?.());
    }

    get canConvertToItem() {
        return this.canWrite && !this.isRoot && !this.data.is_article_item;
    }

    get canConvertToArticle() {
        return this.canWrite && this.data.is_article_item && !this.data.has_item_parent;
    }

    get canTrash() {
        if (!this.canWrite) {
            return false;
        }
        if (this.props.isPortal) {
            return this.data.category === "private";
        }
        return true;
    }

    get lastEditorName() {
        if (this.data.last_edition_user_name) {
            return this.data.last_edition_user_name;
        }
        const uid = this.data.last_edition_uid;
        if (!uid) {
            return "";
        }
        return uid.display_name || (Array.isArray(uid) ? uid[1] : "");
    }

    get lastEditRelative() {
        const dt = this.data.last_edition_date;
        if (!dt) {
            return "";
        }
        try {
            return dt.toRelative ? dt.toRelative() : String(dt);
        } catch {
            return "";
        }
    }

    get lastEditFull() {
        const dt = this.data.last_edition_date;
        if (!dt) {
            return "";
        }
        try {
            return formatDateTime(dt);
        } catch {
            return "";
        }
    }
}
