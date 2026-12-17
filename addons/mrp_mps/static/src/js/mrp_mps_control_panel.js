// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, signal, t, useProps } from "@odoo/owl";  // mps-clean
import { _t } from "@web/core/l10n/translation";  // mps-clean
import { Dropdown } from "@web/core/dropdown/dropdown";  // mps-clean
import { DropdownItem } from "@web/core/dropdown/dropdown_item";  // mps-clean
import { SearchBar } from "@web/search/search_bar/search_bar";  // mps-clean
import { MrpMpsGroupMenu } from "./mrp_mps_group_menu";  // mps-clean

const DEFAULT_DISPLAY = { actions: true, buttons: true };  // mps-clean

/** Control panel hosting actions, period scale, search bar and pager. */
export class MrpMpsControlPanel extends Component {  // mps-clean
    static template = "mrp_mps.ControlPanel";  // mps-clean
    static components = { Dropdown, DropdownItem, SearchBar, MrpMpsGroupMenu };  // mps-clean
    props = useProps({
        display: t.object().optional(DEFAULT_DISPLAY),  // mps-clean
        title: t.string().optional("Master Production Schedule"),  // mps-clean
        periodScale: t.string().optional("month"),  // mps-clean
        periodChoices: t.array().optional([]),  // mps-clean
        pagination: t.object().optional({}),  // mps-clean
        selectionCount: t.number().optional(0),  // mps-clean
        groups: t.object().optional({}),  // mps-clean
        editable: t.boolean().optional(true),  // mps-clean
        onOrderAll: t.function().optional(() => {}),  // mps-clean
        onAddProduct: t.function().optional(() => {}),  // mps-clean
        onScaleChange: t.function().optional(() => {}),  // mps-clean
        onToggleGroup: t.function().optional(() => {}),  // mps-clean
        onSelectionAction: t.function().optional(() => {}),  // mps-clean
        onPagerChange: t.function().optional(() => {}),  // mps-clean
    });

    setup() {
        this.searchBarToggler = { state: proxy({ showSearchBar: true }) };  // mps-clean
        this.root = signal.ref();
        this.state = proxy({ actionsOpen: false });  // mps-clean
    }

    get display() {
        return { ...DEFAULT_DISPLAY, ...(this.props.display || {}) };  // mps-clean
    }

    get hasSelection() {
        return this.props.selectionCount > 0;  // mps-clean
    }

    get selectionActions() {
        return [
            { key: "export", label: _t("Export") },  // mps-clean
            { key: "delete", label: _t("Delete") },  // mps-clean
            { key: "order", label: _t("Order") },  // mps-clean
            { key: "update", label: _t("Update forecast") },  // mps-clean
        ];
    }

    get pagerInfo() {
        const page = this.props.pagination || {};  // mps-clean
        return {
            start: page.start || 1,
            end: page.end || 0,
            total: page.total || 0,
        };
    }

    onScaleSelect(value) {
        this.props.onScaleChange(value);  // mps-clean
    }

    onActionSelected(key) {
        this.props.onSelectionAction(key);  // mps-clean
    }

    onGroupToggle(key, checked) {  // mps-clean
        this.props.onToggleGroup(key, checked);  // mps-clean
    }

    onPager(direction) {
        this.props.onPagerChange(direction);  // mps-clean
    }
}
