// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

import { isReportBlacklisted } from "@web_studio/editor/studio_helpers";

export const REPORT_GALLERY_BLACKLIST = [
    "stock.report_picking",
    "stock.report_deliveryslip",
    "stock.report_reception_report_label",
    "product.report_product_label_pdf",
    "product.report_product_template_label_zpl",
    "stock_delivery.report_shipping_labels",
    "stock_delivery.report_shipping_docs",
];

export class NewReportLayoutDialog extends Component {
    static template = "web_studio.NewReportLayoutDialog";
    static components = { Dialog };

    props = useProps({
        onSelectLayout: t.function(),
        close: t.function(),
    });

    onPick(layout) {
        this.props.onSelectLayout(layout);
        this.props.close();
    }
}

export class ReportsKanban extends Component {
    static template = "web_studio.ReportsKanban";

    props = useProps({
        resModel: t.string(),
        onOpenReport: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.state = proxy({ reports: [] });

        onWillStart(async () => {
            await this.loadReports();
        });
    }

    async loadReports() {
        const reports = await this.orm.searchRead(
            "ir.actions.report",
            [
                ["model", "=", this.props.resModel],
                ["report_type", "in", ["qweb-pdf", "qweb-html"]],
            ],
            ["id", "name", "report_name", "report_type"],
            { order: "name asc" }
        );
        this.state.reports = (reports || []).filter((rep) => !isReportBlacklisted(rep.report_name));
    }

    onNewReport() {
        this.dialog.add(NewReportLayoutDialog, {
            onSelectLayout: async (layout) => {
                const created = await rpc("/web_studio/create_new_report", {
                    model_name: this.props.resModel,
                    layout,
                });
                await this.loadReports();
                if (created && created.id) {
                    this.props.onOpenReport(created);
                }
            },
        });
    }

    async onDuplicateReport(rep) {
        await this.orm.call("ir.actions.report", "copy_report_and_template", [[rep.id]]);
        await this.loadReports();
    }
}
