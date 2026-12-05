// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

export class MobileCallMethodDialog extends Component {
    static template = "voip.MobileCallMethodDialog";
    static components = { Dialog };

    props = useProps({
        phoneNumber: t.string(),
        onChoose: t.function(),
        close: t.function(),
    });

    setup() {
        this.state = proxy({
            remember: false,
        });
    }

    async choose(method) {
        const remember = this.state.remember;
        this.props.close();
        await this.props.onChoose(method, remember);
    }
}
