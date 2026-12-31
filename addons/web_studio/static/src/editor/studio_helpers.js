// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

/** Class added to a rendered element that is invisible in the view, when shown in the editor. */
export const SHOW_INVISIBLE_CLASS = "o_studio_invisible_preview";

/** Prefix of the standard web layout templates (external/internal/basic layouts and parts). */
export const STANDARD_LAYOUT_VIEW_PREFIX = "web.";

/** Reports excluded from the Studio report gallery (stock, delivery and label reports). */
export const REPORT_GALLERY_BLACKLIST = [
    "stock.report_picking",
    "stock.report_deliveryslip",
    "stock.report_reception_report_label",
    "product.report_product_label_pdf",
    "product.report_product_template_label_zpl",
    "stock_delivery.report_shipping_labels",
    "stock_delivery.report_shipping_docs",
];

/** True when the report external identifier is excluded from the Studio report gallery. */
export function isReportBlacklisted(reportName) {
    return REPORT_GALLERY_BLACKLIST.includes(reportName);
}

/**
 * Whether the "Track in chatter" option is offered for a manual field.  Manual fields offer
 * tracking except one-to-many, binary and image fields; a manual HTML field offers it only
 * when it is already tracked.
 */
export function shouldShowTrackingOption({ manual, ttype, tracked } = {}) {
    if (!manual) {
        return false;
    }
    if (["one2many", "binary", "image"].includes(ttype)) {
        return false;
    }
    if (ttype === "html" && !tracked) {
        return false;
    }
    return true;
}

/** Tag names that render no element of their own in a view. */
const TEMPLATE_ONLY_TAGS = new Set(["t"]);

function nodeNameOf(node) {
    return String((node && (node.nodeName || node.tagName)) || "");
}

/** True when ``node`` is a component node (capitalised tag or ``t t-component``). */
export function isComponentNode(node) {
    if (!node) {
        return false;
    }
    const raw = nodeNameOf(node);
    if (!raw) {
        return false;
    }
    if (/^[A-Z]/.test(raw)) {
        return true;
    }
    return raw.toLowerCase() === "t" && Boolean(node.attributes && node.attributes["t-component"]);
}

/** True when ``node`` is a template-only node (the QWeb ``t`` element without component). */
export function isTemplateOnlyNode(node) {
    return TEMPLATE_ONLY_TAGS.has(nodeNameOf(node).toLowerCase()) && !isComponentNode(node);
}

/** True when ``node`` renders its own element (not template-only, not a component marker). */
export function rendersElement(node) {
    return Boolean(node) && !isTemplateOnlyNode(node) && !isComponentNode(node);
}

/** True when the expression is a non-false invisible value (dynamic expression or ``1``/``True``). */
export function isInvisibleExpression(expr) {
    const trimmed = String(expr == null ? "" : expr).trim();
    if (!trimmed) {
        return false;
    }
    return !["0", "False", "false"].includes(trimmed);
}

/**
 * Test-only helper: exercise the R25.1 DOM class rule (only element-rendering nodes get the
 * marker; template-only and component nodes never do).  The Studio canvas applies
 * ``o_studio_invisible_preview`` through its QWeb class bindings on rendered elements and
 * never calls this function.
 */
export function applyShowInvisibleMarker(node, invisibleExpr) {
    if (!node || !node.classList) {
        return false;
    }
    if (!isInvisibleExpression(invisibleExpr)) {
        node.classList.remove(SHOW_INVISIBLE_CLASS);
        return false;
    }
    if (!rendersElement(node)) {
        return false;
    }
    node.classList.add(SHOW_INVISIBLE_CLASS);
    return true;
}

/** Shared field-label accessor: bound per field proxy, ``this`` carries the proxy data. */
export function getFieldLabel() {
    const proxy = this || {};
    const attrs = proxy.attrs || {};
    const meta = proxy.meta || proxy.fieldMeta || {};
    return attrs.string || meta.string || attrs.name || meta.name || "";
}

/** Define the shared label getter on a field proxy without creating a new closure per proxy. */
export function defineFieldLabel(proxy) {
    Object.defineProperty(proxy, "label", {
        get: getFieldLabel,
        configurable: true,
        enumerable: true,
    });
    return proxy;
}

/** True when the report template view belongs to the standard web layout (``web.*``). */
export function isStandardLayoutView(view) {
    if (!view) {
        return false;
    }
    const key = String(view.key || "");
    const name = String(view.name || "");
    return key.startsWith(STANDARD_LAYOUT_VIEW_PREFIX) || name.startsWith(STANDARD_LAYOUT_VIEW_PREFIX);
}

/**
 * True when a report-editor element lies in the shared layout context: inside the
 * header/footer blocks or inside a template whose view name starts with ``web.``.
 */
export function isSharedLayoutContext({ inHeaderFooter = false, view = null } = {}) {
    return Boolean(inHeaderFooter) || isStandardLayoutView(view);
}

/** Model/path prefix used when inserting a report field in the shared layout context. */
export function reportFieldModel(isShared) {
    return isShared ? "res.company" : "doc";
}

/** Field path for ``field`` (and optional sub-field) using the context prefix. */
export function reportFieldPath(isShared, field, subField = "") {
    const prefix = isShared ? "company" : "doc";
    return subField ? `${prefix}.${field}.${subField}` : `${prefix}.${field}`;
}

/** Bilingual language label from a ``res.lang`` record (``name`` holds English / native). */
export function getLanguageLabel(lang) {
    if (!lang) {
        return "";
    }
    return String(lang.name || lang.code || "");
}

/**
 * Match the language button by its bilingual label text (case-insensitive contains).
 * Returns the matching language or null.
 */
export function findLanguageLabel(languages, label) {
    const needle = String(label || "").trim().toLowerCase();
    if (!needle) {
        return null;
    }
    return (languages || []).find((lang) => getLanguageLabel(lang).toLowerCase() === needle)
        || (languages || []).find((lang) => getLanguageLabel(lang).toLowerCase().includes(needle))
        || null;
}

/**
 * Locate the node targeted by ``xpath`` in a recompiled architecture.  Returns the single
 * matching node, or null when missing or ambiguous.
 */
export function locateUniqueNode(archXml, xpath) {
    if (!archXml || !xpath) {
        return null;
    }
    let doc;
    try {
        doc = new DOMParser().parseFromString(archXml, "application/xml");
    } catch {
        return null;
    }
    if (!doc || doc.querySelector("parsererror")) {
        return null;
    }
    let matches;
    try {
        matches = doc.evaluate(
            xpath,
            doc.documentElement,
            null,
            XPathResult.ORDERED_NODE_SNAPSHOT_TYPE,
            null
        );
    } catch {
        return null;
    }
    if (!matches || matches.snapshotLength !== 1) {
        return null;
    }
    return matches.snapshotItem(0);
}

/**
 * Consume a pending auto-click after a view remount: the pending target is cleared
 * **before** locating the node, so a missing or ambiguous node is dropped once and never
 * replayed on later remounts.  Returns ``{ pending, node, replay }``.
 */
export function consumeAutoClick(state, archXml) {
    const xpath = state && state.pendingAutoClickXpath;
    if (!xpath) {
        return { pending: null, node: null, replay: false };
    }
    state.pendingAutoClickXpath = null;
    const node = locateUniqueNode(archXml, xpath);
    return { pending: xpath, node, replay: Boolean(node) };
}

/** Schedule a pending auto-click on ``xpath`` (stored on the editor state). */
export function scheduleAutoClick(state, xpath) {
    if (state && xpath) {
        state.pendingAutoClickXpath = xpath;
    }
}

/**
 * Field names present in the view itself: fields nested inside another field
 * (embedded one2many/many2many sub-lists such as order_line lines) are ignored
 * so that model fields with the same name stay available in Existing Fields.
 */
export function extractPresentFieldNames(archXml) {
    if (!archXml) {
        return [];
    }
    let doc;
    try {
        doc = new DOMParser().parseFromString(archXml, "application/xml");
    } catch {
        return [];
    }
    if (!doc || doc.querySelector("parsererror")) {
        return [];
    }
    return Array.from(doc.querySelectorAll("field"))
        .filter((f) => !(f.parentElement && f.parentElement.closest("field")))
        .map((f) => f.getAttribute("name"))
        .filter(Boolean);
}

/**
 * Re-resolve the selected node from a freshly reloaded architecture so the
 * properties sidebar reflects the saved attributes (invisible/required/readonly).
 * Looks up the node by its xpath first, then by tag+name. When the node cannot
 * be located the previous selection is preserved.
 */
export function refreshSelectedNode(archXml, selectedNode) {
    if (!selectedNode) {
        return null;
    }
    let el = null;
    if (archXml) {
        if (selectedNode.xpath) {
            el = locateUniqueNode(archXml, selectedNode.xpath);
        }
        if (!el && selectedNode.tag && selectedNode.attrs && selectedNode.attrs.name) {
            el = locateUniqueNode(
                archXml,
                `//${selectedNode.tag}[@name='${selectedNode.attrs.name}']`
            );
        }
    }
    if (!el) {
        return selectedNode;
    }
    const attrs = {};
    for (const attr of el.attributes || []) {
        attrs[attr.name] = attr.value;
    }
    const node = {
        ...selectedNode,
        tag: el.tagName,
        attrs,
        xpath: selectedNode.xpath || `//${el.tagName}[@name='${attrs.name || ""}']`,
    };
    defineFieldLabel(node);
    return node;
}

/**
 * Drop position (before/after) for a dragover/drop event on a row/column,
 * using the element midpoint along the given axis ("x" for columns, "y" for rows).
 */
export function dropPositionForEvent(ev, el, axis = "y") {
    if (!el || !ev) {
        return "after";
    }
    const rect = el.getBoundingClientRect ? el.getBoundingClientRect() : null;
    if (!rect) {
        return "after";
    }
    if (axis === "x") {
        return ev.clientX < rect.left + rect.width / 2 ? "before" : "after";
    }
    return ev.clientY < rect.top + rect.height / 2 ? "before" : "after";
}

/** CSS injected in the report editor iframe: hover/selection highlights only (no permanent outlines). */
export const REPORT_EDITOR_OVERLAY_CSS = `
    body { padding: 20px 28px !important; }
    .header svg, .footer svg {
        display: none !important;
    }
    .o_studio_re_hover {
        outline: 1px dashed rgba(37, 99, 235, 0.85) !important;
        outline-offset: 2px !important;
        cursor: pointer !important;
    }
    .o_studio_re_selected {
        outline: 2px solid rgba(37, 99, 235, 0.95) !important;
        outline-offset: 2px !important;
    }
    .o_studio_slash_hint {
        color: #adb5bd;
        font-size: 13px;
        margin: 10px 0;
        padding: 4px 2px;
        outline: none;
    }
`;

/**
 * Read the branding data-oe-* attributes and layout context of the clicked
 * report preview element.
 */
export function reportSelectionFromElement(target) {
    if (!target || !target.closest) {
        return null;
    }
    const branded = target.closest(
        "[data-oe-id], [data-oe-xpath], [data-oe-model], [data-oe-field]"
    ) || target;
    const attr = (name) => (branded.getAttribute ? branded.getAttribute(name) || "" : "");
    const oeIdRaw = attr("data-oe-id");
    const oeId = oeIdRaw && /^\d+$/.test(oeIdRaw) ? Number(oeIdRaw) : oeIdRaw;
    return {
        oeId,
        oeXpath: attr("data-oe-xpath"),
        oeModel: attr("data-oe-model"),
        oeField: attr("data-oe-field"),
        inHeaderFooter: Boolean(target.closest(".header, .footer")),
        inArticle: Boolean(target.closest(".article")),
        inReportBody: Boolean(target.closest(".page")),
    };
}

/** Source view matching a report selection by its data-oe-id (or null). */
export function reportSourceViewForSelection(sourceViews, selection) {
    if (!selection || !Array.isArray(sourceViews)) {
        return null;
    }
    const oeId = selection.oeId;
    if (oeId === "" || oeId === null || oeId === undefined) {
        return null;
    }
    const byId = sourceViews.find((v) => String(v.id) === String(oeId));
    if (byId) {
        return byId;
    }
    const xpath = String(selection.oeXpath || "").toLowerCase();
    if (!xpath) {
        return null;
    }
    const tokens = xpath.split("/").filter(Boolean);
    const tag = tokens.length ? tokens[tokens.length - 1].replace(/\[\d+\]$/, "") : "";
    const score = (view) => {
        const arch = String(view.arch || "").toLowerCase();
        const key = String(view.key || "").toLowerCase();
        let value = 0;
        if (tag && arch.includes(`<${tag}`)) {
            value += 1;
        }
        for (const token of tokens.slice(0, -1)) {
            const cls = token.replace(/^[a-z0-9_-]+\[\d+\]$/i, "");
            if (cls && (arch.includes(cls) || key.includes(cls))) {
                value += 1;
            }
        }
        return value;
    };
    const best = sourceViews
        .map((v) => ({ view: v, score: score(v) }))
        .sort((a, b) => b.score - a.score)[0];
    return best && best.score > 0 ? best.view : null;
}

/** Add `views` derived from view_mode when an action lacks them (defensive fallback). */
export function normalizeActionViews(action) {
    if (!action) {
        return action;
    }
    if (Array.isArray(action.views) && action.views.length) {
        return action;
    }
    const mode = action.view_mode || "list,form";
    const views = String(mode)
        .split(",")
        .map((m) => m.trim())
        .filter(Boolean)
        .map((type) => [false, type]);
    return { ...action, views };
}

/**
 * Model pre-filter facet for a Studio section action: which field carries the
 * model, the value to compare, the facet label and the domain fields to strip
 * from the action domain so removing the facet widens the section.
 */
export function sectionModelFacet(resModel, modelName, modelId) {
    if (!resModel || !modelName || resModel === "ir.model") {
        return null;
    }
    if (resModel === "ir.filters") {
        return { field: "model_id", value: modelName, label: `Model: ${modelName}`, domainFields: ["model_id"] };
    }
    if (resModel === "ir.actions.report") {
        return { field: "model", value: modelName, label: `Model: ${modelName}`, domainFields: ["model"] };
    }
    if (!modelId) {
        return null;
    }
    return {
        field: "model_id",
        value: modelId,
        label: `Model: ${modelName}`,
        domainFields: ["model_id", "model"],
    };
}
