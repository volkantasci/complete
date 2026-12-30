// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class DocumentsDetailsPanel extends Component {
    static template = "documents.DocumentsDetailsPanel";
    static components = { Chatter, Dropdown, DropdownItem };

    props = useProps({
        doc: t.any().optional(),
        folders: t.array(),
        tags: t.array(),
        partners: t.array(),
        users: t.array(),
        companies: t.array(),
        onUpdated: t.function(),
        onOpenRecord: t.function(),
        onOpenLinkWizard: t.function(),
        onClose: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.editState = proxy({
            draftName: null,
        });
    }

    get displayName() {
        if (this.editState.draftName !== null) {
            return this.editState.draftName;
        }
        return this.props.doc ? this.props.doc.name : "";
    }

    get availableTags() {
        if (!this.props.doc) {
            return [];
        }
        const currentIds = new Set((this.props.doc.tags || []).map((tg) => tg.id));
        return this.props.tags.filter((tg) => !currentIds.has(tg.id));
    }

    onNameKeydown(ev) {
        if (ev.key === "Enter") {
            ev.target.blur();
        }
    }

    async commitName(ev) {
        const val = (ev.target.value || "").trim();
        this.editState.draftName = null;
        if (!this.props.doc || !val || val === this.props.doc.name) {
            return;
        }
        await this.orm.write("documents.document", [this.props.doc.id], { name: val });
        await this.props.onUpdated();
    }

    async updateField(fieldName, rawValue) {
        if (!this.props.doc) {
            return;
        }
        const val = rawValue ? Number(rawValue) : false;
        if (fieldName === "folder_id" && val) {
            await this.orm.call(
                "documents.document",
                "action_move_folder",
                [[this.props.doc.id], val],
                { force: true }
            );
        } else {
            await this.orm.write("documents.document", [this.props.doc.id], {
                [fieldName]: val,
            });
        }
        await this.props.onUpdated();
    }

    async addTag(tagId) {
        if (!this.props.doc) {
            return;
        }
        await this.orm.write("documents.document", [this.props.doc.id], {
            tag_ids: [[4, tagId]],
        });
        await this.props.onUpdated();
    }

    async removeTag(tagId) {
        if (!this.props.doc) {
            return;
        }
        await this.orm.write("documents.document", [this.props.doc.id], {
            tag_ids: [[3, tagId]],
        });
        await this.props.onUpdated();
    }

    async unlinkRecord() {
        if (!this.props.doc) {
            return;
        }
        await this.orm.call(
            "documents.document",
            "action_link_to_record",
            [[this.props.doc.id], false, 0]
        );
        this.notification.add(_t("Linked record removed."), { type: "info" });
        await this.props.onUpdated();
    }
}
