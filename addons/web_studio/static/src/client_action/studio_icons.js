// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

export const STUDIO_NEW_FIELDS = [
    { type: "char", label: "Text", badge: "Ab" },
    { type: "text", label: "Multiline Text", badge: "≡" },
    { type: "integer", label: "Integer", badge: "N°" },
    { type: "float", label: "Decimal", badge: "1.5" },
    { type: "html", label: "HTML", badge: "</>" },
    { type: "monetary", label: "Monetary", badge: "€" },
    { type: "date", label: "Date", badge: "21" },
    { type: "datetime", label: "Datetime", badge: "⏱" },
    { type: "boolean", label: "CheckBox", badge: "☑" },
    { type: "selection", label: "Selection", badge: "▾" },
    { type: "binary", label: "File", badge: "📄" },
    { type: "one2many_lines", label: "Lines", badge: "▤", ttype: "one2many" },
    { type: "one2many", label: "One2Many", badge: "⑂" },
    { type: "many2one", label: "Many2One", badge: "⑃" },
    { type: "many2many", label: "Many2Many", badge: "⇄" },
    { type: "binary_image", label: "Image", badge: "🖼", ttype: "binary", widget: "image" },
    { type: "many2many_tags", label: "Tags", badge: "🏷", ttype: "many2many", widget: "many2many_tags" },
    { type: "selection_priority", label: "Priority", badge: "★", ttype: "selection", widget: "priority" },
    { type: "binary_signature", label: "Signature", badge: "✍", ttype: "binary", widget: "signature" },
    { type: "related", label: "Related Field", badge: "🔗" },
];

export const STUDIO_BG_SWATCHES = [
    "#FFFFFF",
    "#00CEB3",
    "#017E84",
    "#714B67",
    "#E6586C",
    "#F0AD4E",
    "#3B82F6",
    "#6366F1",
    "#10B981",
    "#14B8A6",
    "#F97316",
    "#EC4899",
    "#64748B",
    "#334155",
    "#1E293B",
];

export const STUDIO_ICON_SWATCHES = [
    "#00CEB3",
    "#FFFFFF",
    "#262C34",
    "#714B67",
    "#017E84",
    "#E6586C",
    "#F59E0B",
    "#3B82F6",
    "#10B981",
    "#F97316",
    "#EC4899",
    "#6366F1",
];

export const STUDIO_GLYPH_CHOICES = [
    { name: "home", label: "Home" },
    { name: "briefcase", label: "Briefcase" },
    { name: "dashboard", label: "Dashboard" },
    { name: "groups", label: "People" },
    { name: "inventory_2", label: "Inventory" },
    { name: "local_shipping", label: "Fleet" },
    { name: "build", label: "Tools" },
    { name: "calendar_today", label: "Calendar" },
    { name: "receipt_long", label: "Invoices" },
    { name: "shopping_cart", label: "Orders" },
    { name: "task_alt", label: "Tasks" },
    { name: "description", label: "Documents" },
    { name: "support_agent", label: "Helpdesk" },
    { name: "analytics", label: "Analytics" },
    { name: "star", label: "Star" },
    { name: "folder", label: "Folder" },
    { name: "storefront", label: "Store" },
    { name: "factory", label: "Factory" },
    { name: "campaign", label: "Marketing" },
    { name: "verified", label: "Quality" },
];

export const VIEW_TYPE_META = {
    form: { label: "Form", oi: "article", category: "general" },
    search: { label: "Search", oi: "search", category: "general" },
    activity: { label: "Activity", oi: "schedule", category: "general" },
    list: { label: "List", oi: "view_list", category: "multiple" },
    kanban: { label: "Kanban", oi: "view_kanban", category: "multiple" },
    map: { label: "Map", oi: "location_on", category: "multiple" },
    calendar: { label: "Calendar", oi: "calendar_month", category: "timeline" },
    gantt: { label: "Gantt", oi: "stacked_bar_chart", category: "timeline" },
    graph: { label: "Graph", oi: "show_chart", category: "reporting" },
    pivot: { label: "Pivot", oi: "pivot_table_chart", category: "reporting" },
    cohort: { label: "Cohort", oi: "grid_view", category: "reporting" },
};

export const APP_CREATOR_FEATURES = [
    {
        key: "use_partner",
        title: "Contact details",
        desc: "Add customer, phone, and email fields to records",
        defaultOn: false,
    },
    {
        key: "use_responsible",
        title: "User assignment",
        desc: "Assign an owner or responsible user to each record",
        defaultOn: false,
    },
    {
        key: "use_date",
        title: "Date & Calendar",
        desc: "Track a record date and view items on a calendar",
        defaultOn: false,
    },
    {
        key: "use_double_dates",
        title: "Date range & Gantt",
        desc: "Define start and end timestamps with a Gantt timeline",
        defaultOn: false,
    },
    {
        key: "use_stages",
        title: "Pipeline stages",
        desc: "Organize workflow stages in a Kanban pipeline",
        defaultOn: false,
    },
    {
        key: "use_tags",
        title: "Tags",
        desc: "Classify records with colored multi-select tags",
        defaultOn: false,
    },
    {
        key: "use_image",
        title: "Picture",
        desc: "Attach a cover image or avatar to each record",
        defaultOn: false,
    },
    {
        key: "lines",
        title: "Lines",
        desc: "Include an inline editable detail lines tab",
        defaultOn: false,
    },
    {
        key: "use_notes",
        title: "Notes",
        desc: "Add a rich HTML notes area to the record form",
        defaultOn: false,
    },
    {
        key: "use_value",
        title: "Monetary value",
        desc: "Track a currency-aware monetary amount with totals",
        defaultOn: false,
    },
    {
        key: "use_company",
        title: "Company",
        desc: "Restrict each record to a specific company",
        defaultOn: false,
        multiCompanyOnly: true,
    },
    {
        key: "use_sequence",
        title: "Custom Sorting",
        desc: "Drag to manually sort records in List and Kanban views",
        defaultOn: true,
    },
    {
        key: "use_mail",
        title: "Chatter",
        desc: "Enable messages, internal notes, and scheduled activities",
        defaultOn: true,
    },
    {
        key: "use_active",
        title: "Archiving",
        desc: "Archive older records without permanently deleting them",
        defaultOn: true,
    },
];

export function fieldBadgeForType(ttype) {
    const map = {
        char: "Ab",
        text: "≡",
        integer: "N°",
        float: "1.5",
        html: "</>",
        monetary: "€",
        date: "21",
        datetime: "⏱",
        boolean: "☑",
        selection: "▾",
        binary: "📄",
        one2many: "⑂",
        many2one: "⑃",
        many2many: "⇄",
    };
    return map[ttype] || "Ab";
}
