/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

export class AddStreamDialog extends Component {
    static template = "social.AddStreamDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        isSocialManager: t.boolean().optional(false),
        onSelectExistingAccount: t.function().optional(),
        onAccountsChanged: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");

        const userCompanies = session.user_companies || {};
        this.state = proxy({
            medias: [],
            accounts: [],
            companies: Object.values(userCompanies.allowed_companies || {}),
            selectedCompanyId: userCompanies.current_company || 0,
            loading: true,
        });

        onWillStart(async () => {
            await this.loadData();
        });
    }

    get dialogTitle() {
        return this.props.isSocialManager
            ? _t("Connect a new Account")
            : _t("Add a Stream from an existing account");
    }

    get hasMultiCompany() {
        return this.state.companies.length > 1;
    }

    getMediaId(account) {
        return Array.isArray(account.media_id) ? account.media_id[0] : account.media_id;
    }

    async loadData() {
        this.state.loading = true;
        try {
            const [medias, accounts] = await Promise.all([
                this.orm.searchRead(
                    "social.media",
                    [["has_streams", "=", true]],
                    ["id", "name", "media_type", "can_link_accounts"]
                ),
                this.orm.searchRead(
                    "social.account",
                    [],
                    ["id", "name", "media_id", "media_type", "image"]
                ),
            ]);
            this.state.medias = medias;
            this.state.accounts = accounts;
        } finally {
            this.state.loading = false;
        }
    }

    onCompanyChange(ev) {
        this.state.selectedCompanyId = Number(ev.target.value) || 0;
    }

    async onSelectMedia(media) {
        const companyId = this.state.selectedCompanyId || false;
        const action = await this.orm.call("social.media", "action_add_account", [
            [media.id],
            companyId,
        ]);
        this.props.close();
        if (action) {
            await this.action.doAction(action);
        }
    }

    onSelectAccount(account) {
        this.props.close();
        if (this.props.onSelectExistingAccount) {
            this.props.onSelectExistingAccount(account);
        }
    }

    onDeleteAccount(ev, account) {
        ev.stopPropagation();
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remove Social Account"),
            body: _t(
                "Are you sure you want to remove %(name)s and its associated streams?",
                { name: account.name }
            ),
            confirmLabel: _t("Remove"),
            confirm: async () => {
                await this.orm.unlink("social.account", [account.id]);
                await this.loadData();
                if (this.props.onAccountsChanged) {
                    await this.props.onAccountsChanged();
                }
            },
            cancel: () => {},
        });
    }
}
