// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { describe, expect, test } from "@odoo/hoot";

import {
    applyShowInvisibleMarker,
    consumeAutoClick,
    defineFieldLabel,
    dropPositionForEvent,
    extractPresentFieldNames,
    findLanguageLabel,
    getFieldLabel,
    isReportBlacklisted,
    isSharedLayoutContext,
    isStandardLayoutView,
    isTemplateOnlyNode,
    locateUniqueNode,
    normalizeActionViews,
    refreshSelectedNode,
    REPORT_EDITOR_OVERLAY_CSS,
    reportFieldPath,
    reportSelectionFromElement,
    reportSourceViewForSelection,
    rendersElement,
    scheduleAutoClick,
    sectionModelFacet,
    shouldShowTrackingOption,
    SHOW_INVISIBLE_CLASS,
} from "../src/editor/studio_helpers";

describe.current.tags("headless");

function xmlNode(tagName, attrs = {}) {
    const doc = new DOMParser().parseFromString(
        `<${tagName} ${Object.entries(attrs)
            .map(([k, v]) => `${k}="${v}"`)
            .join(" ")}/>`,
        "application/xml"
    );
    return doc.documentElement;
}

describe("R25.1 show-invisible marker on template-only nodes", () => {
    test("a t template-only node receives no class for dynamic or static invisible", () => {
        const dynamicT = xmlNode("t", { "t-if": "state == 'draft'" });
        const staticT = xmlNode("t", { invisible: "1" });
        expect(isTemplateOnlyNode(dynamicT)).toBe(true);
        expect(isTemplateOnlyNode(staticT)).toBe(true);
        expect(rendersElement(dynamicT)).toBe(false);
        expect(rendersElement(staticT)).toBe(false);
        applyShowInvisibleMarker(dynamicT, "state == 'draft'");
        applyShowInvisibleMarker(staticT, "1");
        expect(dynamicT.classList.contains(SHOW_INVISIBLE_CLASS)).toBe(false);
        expect(staticT.classList.contains(SHOW_INVISIBLE_CLASS)).toBe(false);
    });

    test("a component node is not treated as template-only", () => {
        const comp = xmlNode("Field", {});
        expect(isTemplateOnlyNode(comp)).toBe(false);
        expect(rendersElement(comp)).toBe(false);
        applyShowInvisibleMarker(comp, "state == 'draft'");
        expect(comp.classList.contains(SHOW_INVISIBLE_CLASS)).toBe(false);
    });

    test("an element node gets the class for an active invisible and loses it otherwise", () => {
        const div = xmlNode("div", {});
        expect(rendersElement(div)).toBe(true);
        applyShowInvisibleMarker(div, "state == 'draft'");
        expect(div.classList.contains(SHOW_INVISIBLE_CLASS)).toBe(true);
        applyShowInvisibleMarker(div, "0");
        expect(div.classList.contains(SHOW_INVISIBLE_CLASS)).toBe(false);
        applyShowInvisibleMarker(div, "1");
        expect(div.classList.contains(SHOW_INVISIBLE_CLASS)).toBe(true);
        applyShowInvisibleMarker(div, "");
        expect(div.classList.contains(SHOW_INVISIBLE_CLASS)).toBe(false);
    });
});

describe("R25.3 shared field label getter", () => {
    test("returns the field display string from attrs.string, meta.string or name", () => {
        expect(getFieldLabel.call({ attrs: { string: "Partner" }, meta: {} })).toBe("Partner");
        expect(getFieldLabel.call({ attrs: {}, meta: { string: "Customer" } })).toBe("Customer");
        expect(getFieldLabel.call({ attrs: { name: "x_studio_note" }, meta: {} })).toBe(
            "x_studio_note"
        );
        expect(getFieldLabel.call({ attrs: {}, meta: { name: "note" } })).toBe("note");
    });

    test("defineFieldLabel installs the shared accessor per proxy", () => {
        const proxy = defineFieldLabel({ attrs: { string: "Total" }, meta: {} });
        expect(proxy.label).toBe("Total");
        expect(Object.getOwnPropertyDescriptor(proxy, "label").get).toBe(getFieldLabel);
    });
});

describe("R26 report editor shared layout detection", () => {
    test("elements inside header/footer or a web.* template are in the shared layout", () => {
        expect(isSharedLayoutContext({ inHeaderFooter: true })).toBe(true);
        expect(isSharedLayoutContext({ view: { key: "web.external_layout" } })).toBe(true);
        expect(isSharedLayoutContext({ view: { name: "web.external_layout_lines" } })).toBe(true);
        expect(isSharedLayoutContext({ view: { key: "studio_customization.report" } })).toBe(false);
        expect(isSharedLayoutContext({})).toBe(false);
    });

    test("field path resolves against the company model in the shared layout", () => {
        expect(reportFieldPath(true, "name")).toBe("company.name");
        expect(reportFieldPath(false, "partner_id")).toBe("doc.partner_id");
        expect(reportFieldPath(false, "partner_id", "name")).toBe("doc.partner_id.name");
    });

    test("standard layout view prefix detection", () => {
        expect(isStandardLayoutView({ key: "web.basic_layout" })).toBe(true);
        expect(isStandardLayoutView({ name: "sales.report_order" })).toBe(false);
        expect(isStandardLayoutView(null)).toBe(false);
    });
});

describe("R27.1 auto-click cleared before locating the node", () => {
    const arch = "<form><sheet><field name='name'/></sheet></form>";
    test("a missing node drops the pending click once and is not replayed", () => {
        const state = { pendingAutoClickXpath: "//field[@name='missing']" };
        const first = consumeAutoClick(state, arch);
        expect(first.pending).toBe("//field[@name='missing']");
        expect(first.node).toBe(null);
        expect(first.replay).toBe(false);
        expect(state.pendingAutoClickXpath).toBe(null);
        const second = consumeAutoClick(state, arch);
        expect(second.pending).toBe(null);
    });

    test("an ambiguous node is dropped", () => {
        const dup = "<form><field name='x'/><field name='x'/></form>";
        const state = {};
        scheduleAutoClick(state, "//field[@name='x']");
        const out = consumeAutoClick(state, dup);
        expect(out.node).toBe(null);
        expect(state.pendingAutoClickXpath).toBe(null);
    });

    test("a unique node is located and replayed", () => {
        const state = { pendingAutoClickXpath: "//field[@name='name']" };
        const out = consumeAutoClick(state, arch);
        expect(out.replay).toBe(true);
        expect(out.node.getAttribute("name")).toBe("name");
    });
});


describe("R25.2 tracking option for manual HTML fields", () => {
    test("a manual HTML field offers tracking only when already tracked", () => {
        expect(shouldShowTrackingOption({ manual: true, ttype: "html", tracked: false })).toBe(false);
        expect(shouldShowTrackingOption({ manual: true, ttype: "html", tracked: true })).toBe(true);
    });

    test("a manual character field keeps the tracking option", () => {
        expect(shouldShowTrackingOption({ manual: true, ttype: "char", tracked: false })).toBe(true);
    });

    test("one-to-many, binary, image and non-manual fields offer no tracking option", () => {
        for (const ttype of ["one2many", "binary", "image"]) {
            expect(shouldShowTrackingOption({ manual: true, ttype, tracked: true })).toBe(false);
        }
        expect(shouldShowTrackingOption({ manual: false, ttype: "char", tracked: true })).toBe(false);
    });
});

describe("R23.3 Studio report gallery blacklist", () => {
    test("delivery shipping reports use the stock_delivery module and stay excluded", () => {
        expect(isReportBlacklisted("stock_delivery.report_shipping_labels")).toBe(true);
        expect(isReportBlacklisted("stock_delivery.report_shipping_docs")).toBe(true);
        expect(isReportBlacklisted("stock.report_deliveryslip")).toBe(true);
        expect(isReportBlacklisted("stock.report_reception_report_label")).toBe(true);
        expect(isReportBlacklisted("product.report_product_label_pdf")).toBe(true);
        expect(isReportBlacklisted("sale.report_saleorder")).toBe(false);
    });
});

describe("R27.2 bilingual language labels", () => {
    const languages = [
        { code: "en_US", name: "English (US)" },
        { code: "fr_FR", name: "French / Français" },
        { code: "es_ES", name: "Spanish / Español" },
    ];
    test("match by the bilingual language name text", () => {
        expect(findLanguageLabel(languages, "French / Français").code).toBe("fr_FR");
        expect(findLanguageLabel(languages, "French").code).toBe("fr_FR");
        expect(findLanguageLabel(languages, "Spanish / Español").code).toBe("es_ES");
        expect(findLanguageLabel(languages, "German")).toBe(null);
    });
});

describe("Issue #2 item 2 selected node refresh after edit", () => {
    const arch = "<form><sheet><field name='name' invisible='1' required='1'/></sheet></form>";
    test("new arch attrs replace stale selected attrs", () => {
        const selected = {
            tag: "field",
            attrs: { name: "name" },
            xpath: "//field[@name='name']",
        };
        const refreshed = refreshSelectedNode(arch, selected);
        expect(refreshed.attrs.invisible).toBe("1");
        expect(refreshed.attrs.required).toBe("1");
        expect(refreshed.xpath).toBe("//field[@name='name']");
    });

    test("a missing node keeps the previous selection instead of crashing", () => {
        const selected = { tag: "field", attrs: { name: "gone" }, xpath: "//field[@name='gone']" };
        expect(refreshSelectedNode(arch, selected)).toBe(selected);
        expect(refreshSelectedNode(arch, null)).toBe(null);
    });

    test("readonly state is re-read after save", () => {
        const ro = "<form><field name='name' readonly='1' force_save='1'/></form>";
        const refreshed = refreshSelectedNode(ro, {
            tag: "field",
            attrs: { name: "name" },
            xpath: "//field[@name='name']",
        });
        expect(refreshed.attrs.readonly).toBe("1");
    });
});

describe("Issue #2 item 8/9 existing fields catalog and nested fields", () => {
    test("nested order-line fields are not counted as present on the form itself", () => {
        const arch = `<form><sheet>
            <field name="partner_id"/>
            <field name="order_line"><list><field name="name"/><field name="product_id"/><field name="company_id"/></list></field>
        </sheet></form>`;
        const present = extractPresentFieldNames(arch);
        expect(present).toInclude("partner_id");
        expect(present).toInclude("order_line");
        expect(present).not.toInclude("product_id");
        expect(present).not.toInclude("company_id");
        // `name` only appears nested: it must stay available for the order itself
        expect(present).not.toInclude("name");
    });

    test("top-level fields at every nesting level are preserved", () => {
        const arch = `<form><sheet><group><field name="name"/></group>
            <notebook><page><field name="note"/></page></notebook></sheet></form>`;
        const present = extractPresentFieldNames(arch);
        expect(present).toEqual(["name", "note"]);
    });
});

describe("Issue #2 item 5 report preview selection", () => {
    const arch = `<div class="page"><div class="header"><h1 data-oe-id="7" data-oe-xpath="/t/div/h1" data-oe-model="ir.ui.view" data-oe-field="arch">Report</h1></div>
        <p data-oe-id="7" data-oe-xpath="/t/div/p[1]"><span data-oe-id="7" data-oe-xpath="/t/div/p[1]/span[1]" data-oe-field="arch">x</span></p><table class="table"><tr><td class="row">a</td></tr></table></div>`;

    test("selection reads data-oe-id/xpath/model from the clicked element", () => {
        const container = document.createElement("div");
        container.innerHTML = arch;
        const h1 = container.querySelector("h1");
        const sel = reportSelectionFromElement(h1);
        expect(sel.oeId).toBe(7);
        expect(sel.oeXpath).toBe("/t/div/h1");
        expect(sel.oeModel).toBe("ir.ui.view");
        expect(sel.inHeaderFooter).toBe(true);
        expect(sel.inReportBody).toBe(true);
    });

    test("clicking a nested field uses the nearest branded ancestor and a non-branded click still yields a selection", () => {
        const container = document.createElement("div");
        container.innerHTML = arch;
        expect(reportSelectionFromElement(container.querySelector("h1 span")).oeXpath).toBe("/t/div/h1");
        const table = container.querySelector("table");
        const sel = reportSelectionFromElement(table);
        expect(sel).toBeTruthy();
        expect(sel.oeXpath).toBe("");
        expect(reportSelectionFromElement(null)).toBe(null);
    });

    test("selection maps to the source view by id, then by xpath tag fallback", () => {
        const views = [
            { id: 3, name: "Layout", key: "web.external_layout", arch: "<t><div class=\"header\"/></t>" },
            { id: 7, name: "Report Document", key: "studio_customization.report", arch: "<t><div class=page><h1/></div></t>" },
        ];
        expect(reportSourceViewForSelection(views, { oeId: 7 }).id).toBe(7);
        expect(reportSourceViewForSelection(views, { oeId: 99, oeXpath: "/t/div[1]/h1[1]" }).id).toBe(7);
        expect(reportSourceViewForSelection(views, { oeId: "" })).toBe(null);
        expect(reportSourceViewForSelection(null, { oeId: 7 })).toBe(null);
    });

    test("overlay CSS has no permanent outlines or blue field backgrounds and highlights only hover/selection", () => {
        expect(REPORT_EDITOR_OVERLAY_CSS).not.toInclude(".header, .article, .page, table, .row");
        expect(REPORT_EDITOR_OVERLAY_CSS).not.toInclude("rgba(147, 197, 253, 0.35)");
        expect(REPORT_EDITOR_OVERLAY_CSS).toInclude(".o_studio_re_hover");
        expect(REPORT_EDITOR_OVERLAY_CSS).toInclude(".o_studio_re_selected");
        expect(REPORT_EDITOR_OVERLAY_CSS).toInclude(".header svg, .footer svg");
    });
});

describe("Issue #2 item 4 section action helpers", () => {
    test("missing views are derived from view_mode", () => {
        expect(normalizeActionViews({ view_mode: "kanban,list,form" }).views).toEqual([
            [false, "kanban"],
            [false, "list"],
            [false, "form"],
        ]);
        const withViews = { view_mode: "list,form", views: [[5, "list"], [6, "form"]] };
        expect(normalizeActionViews(withViews).views).toEqual([[5, "list"], [6, "form"]]);
        expect(normalizeActionViews(null)).toBe(null);
    });

    test("model facet maps each section model to its model column", () => {
        expect(sectionModelFacet("base.automation", "sale.order", 42)).toEqual({
            field: "model_id",
            value: 42,
            label: "Model: sale.order",
            domainFields: ["model_id", "model"],
        });
        expect(sectionModelFacet("ir.filters", "sale.order", false).value).toBe("sale.order");
        expect(sectionModelFacet("ir.actions.report", "sale.order", false).field).toBe("model");
        expect(sectionModelFacet("base.automation", "sale.order", false)).toBe(null);
        expect(sectionModelFacet("ir.model", "ir.model", 1)).toBe(null);
    });
});

describe("Issue #2 item 10 wide drop targets", () => {
    test("drop position uses the midpoint along the row/column axis", () => {
        const el = { getBoundingClientRect: () => ({ left: 100, top: 200, width: 80, height: 40 }) };
        expect(dropPositionForEvent({ clientY: 205 }, el, "y")).toBe("before");
        expect(dropPositionForEvent({ clientY: 235 }, el, "y")).toBe("after");
        expect(dropPositionForEvent({ clientX: 110 }, el, "x")).toBe("before");
        expect(dropPositionForEvent({ clientX: 170 }, el, "x")).toBe("after");
        expect(dropPositionForEvent(null, el)).toBe("after");
    });
});
