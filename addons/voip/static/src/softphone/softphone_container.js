// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Softphone } from "./softphone";

export class SoftphoneContainer extends Component {
    static template = "voip.SoftphoneContainer";
    static components = { Softphone };

    setup() {
        this.voip = useService("voip");
        this.ui = useService("ui");
    }
}

registry.category("main_components").add("SoftphoneContainer", {
    Component: SoftphoneContainer,
});
