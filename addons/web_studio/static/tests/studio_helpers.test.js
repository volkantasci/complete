// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { describe, expect, test } from "@odoo/hoot";

import {
    applyShowInvisibleMarker,
    consumeAutoClick,
    defineFieldLabel,
    findLanguageLabel,
    getFieldLabel,
    isReportBlacklisted,
    isSharedLayoutContext,
    isStandardLayoutView,
    isTemplateOnlyNode,
    locateUniqueNode,
    reportFieldPath,
    rendersElement,
    scheduleAutoClick,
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
