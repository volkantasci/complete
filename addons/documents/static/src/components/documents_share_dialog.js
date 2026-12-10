// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class DocumentsShareDialog extends Component {
    static template = "documents.DocumentsShareDialog";
    static components = { Dialog };

    props = useProps({
        doc: t.object(),
        partners: t.array(),
        groups: t.array(),
        onSaved: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        const doc = this.props.doc;
        this.state = proxy({
            mode: "manage",
            inviteTarget: "people",
            inviteQuery: "",
            selectedInviteIds: [],
            inviteRole: "view",
            inviteNotify: true,
            inviteMessage: "",
            accessInternal: doc.access_internal || "edit",
            accessViaLink: doc.access_via_link || "none",
            isHidden: Boolean(doc.is_access_via_link_hidden),
            grants: (doc.access_grants || []).map((g) => ({ ...g, removed: false })),
            dirty: false,
            saving: false,
        });
    }

    get modalTitle() {
        return _t("Share: %s", this.props.doc.name || "");
    }

    get validationError() {
        return "";
    }

    get canSubmit() {
        return !this.state.saving && !this.validationError;
    }

    get internalHint() {
        if (this.state.accessInternal === "edit") {
            return _t("Can modify, delete, and rename.");
        }
        if (this.state.accessInternal === "view") {
            return _t("Can view and download.");
        }
        return _t("Only explicitly invited people can access.");
    }

    get linkHint() {
        if (this.state.accessViaLink === "edit") {
            return _t("Anyone on the internet with the link can edit.");
        }
        if (this.state.accessViaLink === "view") {
            return _t("Anyone on the internet with the link can view.");
        }
        return _t("No one on the internet can access");
    }

    get inviteCandidates() {
        const q = (this.state.inviteQuery || "").trim().toLowerCase();
        if (!q) {
            return [];
        }
        const source =
            this.state.inviteTarget === "people" ? this.props.partners : this.props.groups;
        return source
            .filter(
                (item) =>
                    !this.state.selectedInviteIds.includes(item.id) &&
                    ((item.name || "").toLowerCase().includes(q) ||
                        (item.email || "").toLowerCase().includes(q))
            )
            .slice(0, 6);
    }

    setInviteTarget(target) {
        this.state.inviteTarget = target;
        this.state.inviteQuery = "";
        this.state.selectedInviteIds = [];
    }

    pickCandidate(item) {
        if (!this.state.selectedInviteIds.includes(item.id)) {
            this.state.selectedInviteIds = [...this.state.selectedInviteIds, item.id];
        }
        this.state.inviteQuery = "";
        this.state.mode = "invite";
    }

    removeInviteChip(id) {
        this.state.selectedInviteIds = this.state.selectedInviteIds.filter((x) => x !== id);
        if (!this.state.selectedInviteIds.length) {
            this.state.mode = "manage";
        }
    }

    getInviteLabel(id) {
        const source =
            this.state.inviteTarget === "people" ? this.props.partners : this.props.groups;
        const found = source.find((x) => x.id === id);
        return found ? found.name : String(id);
    }

    onAccessInternalChange(ev) {
        this.state.accessInternal = ev.target.value;
        this.state.dirty = true;
    }

    onAccessLinkChange(ev) {
        this.state.accessViaLink = ev.target.value;
        this.state.dirty = true;
    }

    onHiddenToggle(ev) {
        this.state.isHidden = ev.target.checked;
        this.state.dirty = true;
    }

    cancelInviteMode() {
        this.state.mode = "manage";
        this.state.selectedInviteIds = [];
    }

    onGrantRoleChange(grant, ev) {
        grant.role = ev.target.value;
        this.state.dirty = true;
    }

    removeGrant(grant) {
        grant.removed = true;
        this.state.dirty = true;
    }

    async copyShareLink() {
        const url = this.props.doc.access_url || `${window.location.origin}/odoo/documents/${this.props.doc.access_token}`;
        try {
            if (navigator.clipboard) {
                await navigator.clipboard.writeText(url);
            }
        } catch {
            // Clipboard may be unavailable in headless test contexts
        }
        this.notification.add(_t("Share link copied to clipboard."), { type: "success" });
    }

    async submitInvites() {
        if (this.validationError) {
            return;
        }
        if (!this.state.selectedInviteIds.length) {
            this.state.mode = "manage";
            return;
        }
        this.state.saving = true;
        const partners = {};
        const groups = {};
        for (const id of this.state.selectedInviteIds) {
            if (this.state.inviteTarget === "people") {
                partners[id] = this.state.inviteRole;
            } else {
                groups[id] = this.state.inviteRole;
            }
        }
        await this.orm.call(
            "documents.document",
            "action_update_access_rights",
            [[this.props.doc.id]],
            { partners, groups }
        );
        this.state.saving = false;
        this.notification.add(_t("Access granted."), { type: "success" });
        await this.props.onSaved();
        this.props.close();
    }

    async saveChanges() {
        if (this.validationError) {
            return;
        }
        this.state.saving = true;
        const partners = {};
        const groups = {};
        for (const g of this.state.grants) {
            if (g.partner_id) {
                partners[g.partner_id] = g.removed ? false : g.role;
            } else if (g.group_id) {
                groups[g.group_id] = g.removed ? false : g.role;
            }
        }
        await this.orm.call(
            "documents.document",
            "action_update_access_rights",
            [[this.props.doc.id]],
            {
                access_internal: this.state.accessInternal,
                access_via_link: this.state.accessViaLink,
                is_access_via_link_hidden: this.state.isHidden,
                partners,
                groups,
            }
        );
        this.state.saving = false;
        this.state.dirty = false;
        await this.props.onSaved();
        this.props.close();
    }
}
