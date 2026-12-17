// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { MrpMpsGroupMenu } from "./mrp_mps_group_menu";

const DEFAULT_DISPLAY = { actions: true, buttons: true };

/**
 * Control panel of the Master Production Schedule workspace.
 *
 * Hosts the Order / Add a Product / period selector / bulk actions menu,
 * the search bar with the persistent Rows menu, the title, and the pager.
 */
export class MrpMpsControlPanel extends Component {
    static template = "mrp_mps.ControlPanel";
    static components = { Dropdown, DropdownItem, SearchBar, MrpMpsGroupMenu };
    props = useProps({
        display: t.object().optional(DEFAULT_DISPLAY),
        title: t.string().optional("Master Production Schedule"),
        periodScale: t.string().optional("month"),
        periodChoices: t.array().optional([]),
        pagination: t.object().optional({}),
        selectionCount: t.number().optional(0),
        groups: t.object().optional({}),
        onOrderAll: t.function().optional(() => {}),
        onAddProduct: t.function().optional(() => {}),
        onScaleChange: t.function().optional(() => {}),
        onToggleGroup: t.function().optional(() => {}),
        onSelectionAction: t.function().optional(() => {}),
        onPagerChange: t.function().optional(() => {}),
    });

    setup() {
        this.searchBarToggler = useSearchBarToggler();
        this.root = signal.ref();
        this.state = proxy({ actionsOpen: false });
    }

    get display() {
        return { ...DEFAULT_DISPLAY, ...(this.props.display || {}) };
    }

    get hasSelection() {
        return this.props.selectionCount > 0;
    }

    get selectionActions() {
        return [
            { key: "export", label: _t("Export") },
            { key: "delete", label: _t("Delete") },
            { key: "order", label: _t("Order") },
            { key: "update", label: _t("Update forecast") },
        ];
    }

    get pagerInfo() {
        const page = this.props.pagination || {};
        return {
            start: page.start || 1,
            end: page.end || 0,
            total: page.total || 0,
        };
    }

    onScaleSelect(value) {
        this.props.onScaleChange(value);
    }

    onActionSelected(key) {
        this.props.onSelectionAction(key);
    }

    onGroupToggle(key, checked) {
        this.props.onToggleGroup(key, checked);
    }

    onPager(direction) {
        this.props.onPagerChange(direction);
    }
}

