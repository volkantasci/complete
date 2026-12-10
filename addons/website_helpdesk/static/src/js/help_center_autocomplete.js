// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { rpc } from "@web/core/network/rpc";

const DEBOUNCE_DELAY_MS = 400;
const MIN_QUERY_LEN = 3;

function buildHighlightedNodes(text, needle) {
    const frag = document.createDocumentFragment();
    const raw = String(text || "");
    const lower = raw.toLowerCase();
    const q = needle.toLowerCase();
    if (!q) {
        frag.appendChild(document.createTextNode(raw));
        return frag;
    }
    let cursor = 0;
    while (cursor < raw.length) {
        const idx = lower.indexOf(q, cursor);
        if (idx === -1) {
            frag.appendChild(document.createTextNode(raw.slice(cursor)));
            break;
        }
        if (idx > cursor) {
            frag.appendChild(document.createTextNode(raw.slice(cursor, idx)));
        }
        const mark = document.createElement("strong");
        mark.textContent = raw.slice(idx, idx + q.length);
        frag.appendChild(mark);
        cursor = idx + q.length;
    }
    return frag;
}

export class KnowledgeBaseAutocomplete {
    constructor(formEl) {
        this.form = formEl;
        this.endpoint = formEl.dataset.autocompleteUrl;
        this.searchUrl = formEl.dataset.searchUrl || formEl.getAttribute("action") || "";
        this.input = formEl.querySelector("input[name='search']");
        this.menu = formEl.querySelector(".o_wh_ac_menu");
        this.clearBtn = formEl.querySelector(".o_wh_clear_btn");
        this.heroBadge = formEl.classList.contains("o_wh_hero_search")
            ? formEl.querySelector(".o_wh_count_badge")
            : null;
        this.submitBtn = formEl.querySelector(".o_wh_search_submit");
        this.timer = null;
        this.activeIndex = -1;
        if (this.input && this.menu && this.endpoint) {
            this._bindEvents();
        }
    }

    _bindEvents() {
        this.input.addEventListener("input", () => this._onInput());
        this.input.addEventListener("keydown", (ev) => this._onKeydown(ev));
        if (this.clearBtn) {
            this.clearBtn.addEventListener("click", () => {
                this.input.value = "";
                this._resetDropdown();
                this.input.focus();
            });
        }
        document.addEventListener("click", (ev) => {
            if (!this.form.contains(ev.target)) {
                this.menu.classList.add("d-none");
            }
        });
    }

    _resetDropdown() {
        this.menu.replaceChildren();
        this.menu.classList.add("d-none");
        this.activeIndex = -1;
        if (this.clearBtn) {
            this.clearBtn.classList.add("d-none");
        }
        if (this.heroBadge) {
            this.heroBadge.classList.add("d-none");
        }
        if (this.submitBtn) {
            this.submitBtn.classList.remove("d-none");
        }
    }

    _onInput() {
        const term = this.input.value.trim();
        if (this.clearBtn) {
            this.clearBtn.classList.toggle("d-none", term.length === 0);
        }
        clearTimeout(this.timer);
        if (term.length < MIN_QUERY_LEN) {
            this._resetDropdown();
            if (this.clearBtn && term.length > 0) {
                this.clearBtn.classList.remove("d-none");
            }
            return;
        }
        this.timer = setTimeout(() => this._fetch(term), DEBOUNCE_DELAY_MS);
    }

    async _fetch(term) {
        try {
            const payload = await rpc(this.endpoint, { term });
            if (this.input.value.trim() !== term) {
                return;
            }
            this._render(term, payload || { results: [], total: 0, showMore: false });
        } catch {
            this._resetDropdown();
        }
    }

    _render(term, payload) {
        const items = payload.results || [];
        const total = Number(payload.total || items.length);
        this.menu.replaceChildren();
        this.activeIndex = -1;

        if (this.heroBadge) {
            this.heroBadge.textContent = `${total} result(s)`;
            this.heroBadge.classList.remove("d-none");
        }
        if (this.submitBtn && this.heroBadge) {
            this.submitBtn.classList.add("d-none");
        }

        if (!items.length) {
            const empty = document.createElement("div");
            empty.className = "px-3 py-2 text-muted small";
            empty.textContent = `No instant suggestions for "${term}".`;
            this.menu.appendChild(empty);
            this.menu.classList.remove("d-none");
            return;
        }

        for (const entry of items) {
            const link = document.createElement("a");
            link.href = entry.url;
            link.className = "o_wh_ac_item";
            link.setAttribute("role", "option");

            const iconBox = document.createElement("span");
            iconBox.className = "o_wh_ac_icon";
            if (entry.avatar_url) {
                const img = document.createElement("img");
                img.src = entry.avatar_url;
                img.alt = "";
                iconBox.appendChild(img);
            } else {
                const glyph = document.createElement("i");
                glyph.className = "oi";
                glyph.dataset.icon = entry.icon || "description";
                iconBox.appendChild(glyph);
            }
            link.appendChild(iconBox);

            const body = document.createElement("div");
            body.className = "min-w-0 flex-grow-1";
            const titleDiv = document.createElement("div");
            titleDiv.appendChild(buildHighlightedNodes(entry.name, term));
            body.appendChild(titleDiv);

            if (Array.isArray(entry.tags) && entry.tags.length) {
                const tagRow = document.createElement("div");
                for (const tg of entry.tags) {
                    const pill = document.createElement("span");
                    pill.className = "o_wh_ac_tag";
                    pill.textContent = tg;
                    tagRow.appendChild(pill);
                }
                body.appendChild(tagRow);
            }
            link.appendChild(body);
            this.menu.appendChild(link);
        }

        if (payload.showMore) {
            const more = document.createElement("a");
            more.href = `${this.searchUrl}?search=${encodeURIComponent(term)}`;
            more.className = "o_wh_ac_item justify-content-center fw-semibold border-top o_wh_home_link";
            more.textContent = "All results";
            this.menu.appendChild(more);
        }
        this.menu.classList.remove("d-none");
    }

    _onKeydown(ev) {
        if (this.menu.classList.contains("d-none")) {
            return;
        }
        const anchors = [...this.menu.querySelectorAll("a.o_wh_ac_item")];
        if (ev.key === "Escape") {
            this.menu.classList.add("d-none");
            this.activeIndex = -1;
            return;
        }
        if (!anchors.length) {
            return;
        }
        if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
            ev.preventDefault();
            const delta = ev.key === "ArrowDown" ? 1 : -1;
            this.activeIndex = (this.activeIndex + delta + anchors.length) % anchors.length;
            anchors.forEach((el, idx) => el.classList.toggle("is-active", idx === this.activeIndex));
        } else if (ev.key === "Enter" && this.activeIndex >= 0 && anchors[this.activeIndex]) {
            ev.preventDefault();
            window.location.href = anchors[this.activeIndex].href;
        }
    }
}

function mountAll() {
    for (const formEl of document.querySelectorAll("form.o_helpdesk_knowledge_search")) {
        if (!formEl.dataset.whAcMounted) {
            formEl.dataset.whAcMounted = "1";
            new KnowledgeBaseAutocomplete(formEl);
        }
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mountAll);
} else {
    mountAll();
}
