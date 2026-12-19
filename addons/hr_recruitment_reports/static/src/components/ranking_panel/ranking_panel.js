// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";

export class RankingPanel extends Component {
    static template = "hr_recruitment_reports." + "RankingPanel";

    props = useProps({
        ranked_list: t.object(),
    });

    get sections() {
        const source = this.props.ranked_list || {};
        let baseSections = [];
        if (Array.isArray(source)) {
            baseSections = [{ key: "ranking", title: "", items: source }];
        } else if (Array.isArray(source.items || source.entries || source.records)) {
            baseSections = [
                {
                    key: "ranking",
                    title: source.name || source.title || "",
                    items: source.items || source.entries || source.records,
                },
            ];
        } else {
            baseSections = Object.entries(source).map(([title, items]) => ({
                key: title,
                title,
                items: Array.isArray(items) ? items : [],
            }));
        }
        return baseSections.map((section) => ({
            ...section,
            items: section.items.map((item, index) => this.normalizeItem(item, index)),
        }));
    }

    normalizeItem(item, index) {
        if (Array.isArray(item)) {
            return {
                key: item[0] ?? index,
                rank: index + 1,
                name: item[1] ?? item[0] ?? "",
                value: item[item.length - 1] ?? "",
            };
        }
        const entry = item || {};
        const recruiter = Array.isArray(entry.recruiter_id)
            ? entry.recruiter_id[1]
            : entry.recruiter_id;
        const name =
            entry.name ?? entry.recruiter_name ?? recruiter ?? entry.label ?? "";
        return {
            key: entry.id ?? entry.recruiter_id ?? name ?? index,
            rank: entry.rank ?? index + 1,
            name,
            value: entry.value ?? entry.count ?? entry.total ?? "",
        };
    }
}
