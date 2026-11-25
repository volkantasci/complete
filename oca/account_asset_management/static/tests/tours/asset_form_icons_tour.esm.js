/* License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl). */

import {registry} from "@web/core/registry";

// Odoo 20 draws a button icon from its name with a font ligature; a name the
// font does not know (such as an old Font Awesome "fa-...") draws only its
// "-" in a fallback font. A known name draws one glyph of 1em.
// The button may give its icon a fixed width, so the name is measured on a
// bare icon of the same font size.
async function checkIcon(icon) {
    await document.fonts.ready;
    const probe = document.createElement("i");
    probe.className = "oi";
    probe.dataset.icon = icon.dataset.icon;
    probe.style.cssText = `position: absolute; visibility: hidden; font-size: ${
        getComputedStyle(icon).fontSize
    }`;
    document.body.appendChild(probe);
    const fontSize = parseFloat(getComputedStyle(probe).fontSize);
    const width = probe.getBoundingClientRect().width;
    probe.remove();
    if (Math.abs(width - fontSize) > fontSize * 0.15) {
        throw new Error(
            `Icon "${icon.dataset.icon}" is ${width}px wide, not one ${fontSize}px glyph`
        );
    }
}

registry.category("web_tour.tours").add("account_asset_management_form_icons", {
    steps: () => [
        {
            content: "The Journal Entries button shows its icon",
            trigger: ".o_form_view button[name='open_entries'] .o_button_icon",
            async run() {
                await checkIcon(this.anchor);
            },
        },
        {
            content: "Open the Depreciation Board",
            trigger: ".o_notebook .nav-link:contains(Depreciation Board)",
            run: "click",
        },
        {
            content: "The Compute button shows its icon",
            trigger: ".o_form_view button[name='compute_depreciation_board'] .o_button_icon",
            async run() {
                await checkIcon(this.anchor);
            },
        },
    ],
});
