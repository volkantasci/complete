// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class AccountImportGuide
    extends Component {
    static template = 'account_base_import.accountImportTemplate';
    props = useProps(standardActionServiceProps);

    setup() {
        this.action = useService("action");
        this.state = proxy({});
    }

    get companyId() {
        return user.activeCompany?.id;
    }

    get assetTemplateUrl() {
        return `/web/binary/download_asset_template/${this.companyId}`;
    }

    async openAction(xmlid) {
        await this.action.doAction(xmlid);
    }
}

registry
    .category('actions')
    .add('account_import_guide', AccountImportGuide);
