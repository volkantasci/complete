// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { exprToBoolean } from "@web/core/utils/strings";
import { visitXML } from "@web/core/utils/xml";
import { getActiveActions } from "@web/views/utils";

export class CompleteMapArchParser {
    parse(xmlDoc, fields = {}) {
        const result = {
            title: _t("Map"),
            resPartnerField: "",
            defaultOrder: "",
            defaultGroupBy: "",
            routing: "",
            hideName: false,
            hideAddress: false,
            hideTitle: false,
            panelTitle: "",
            limit: 80,
            activeActions: getActiveActions(xmlDoc),
            fieldNames: [],
            fieldLabels: {},
            popoverNode: null,
            popoverFieldNames: [],
            useSampleModel: false,
        };

        visitXML(xmlDoc, (node) => {
            if (node.tagName === "map") {
                result.resPartnerField = node.getAttribute("res_partner") || "";
                result.title = node.getAttribute("string") || result.title;
                result.defaultOrder = node.getAttribute("default_order") || "";
                result.defaultGroupBy = node.getAttribute("default_group_by") || "";
                result.routing = node.getAttribute("routing") || "";
                result.hideName = exprToBoolean(node.getAttribute("hide_name"));
                result.hideAddress = exprToBoolean(node.getAttribute("hide_address"));
                result.hideTitle = exprToBoolean(node.getAttribute("hide_title"));
                result.panelTitle = node.getAttribute("panel_title") || "";
                result.useSampleModel = exprToBoolean(node.getAttribute("sample"));
                const rawLim = parseInt(node.getAttribute("limit"), 10);
                if (Number.isFinite(rawLim) && rawLim > 0) {
                    result.limit = rawLim;
                }
            } else if (node.tagName === "popover") {
                result.popoverNode = node;
                for (const child of node.querySelectorAll("field[name]")) {
                    const fname = child.getAttribute("name");
                    if (fname && !result.popoverFieldNames.includes(fname)) {
                        result.popoverFieldNames.push(fname);
                    }
                    const lbl = child.getAttribute("string");
                    if (fname && lbl) {
                        result.fieldLabels[fname] = lbl;
                    }
                }
                return false;
            } else if (node.tagName === "field") {
                const fname = node.getAttribute("name");
                if (fname) {
                    if (!result.fieldNames.includes(fname)) {
                        result.fieldNames.push(fname);
                    }
                    const lbl = node.getAttribute("string");
                    if (lbl) {
                        result.fieldLabels[fname] = lbl;
                    } else if (fields[fname] && fields[fname].string) {
                        result.fieldLabels[fname] = fields[fname].string;
                    }
                }
            }
        });

        return result;
    }
}
