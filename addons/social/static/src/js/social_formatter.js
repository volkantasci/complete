/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { htmlEscape, markup } from "@odoo/owl";

const URL_RE = /(https?:\/\/[^\s<>"']+)/gi;
const HASHTAG_RE = /(^|[\s(>])(#[A-Za-z0-9_\u00C0-\u024F]+)/g;
const MENTION_RE = /(^|[\s(>])(@[A-Za-z0-9_.\u00C0-\u024F]+)/g;

/**
 * Format plain text into safe HTML markup with clickable URLs, #hashtags, and @mentions.
 *
 * @param {string} text
 * @returns {ReturnType<typeof markup>}
 */
export function formatSocialPostText(text) {
    if (!text) {
        return markup("");
    }
    let escaped = htmlEscape(String(text));
    // Protect URLs with placeholders so hashtags inside URL fragments aren't double-wrapped
    const urls = [];
    escaped = escaped.replace(URL_RE, (match) => {
        const idx = urls.length;
        const cleanUrl = match.replace(/[.,;:!?)]+$/, "");
        const trailing = match.slice(cleanUrl.length);
        urls.push(
            `<a href="${cleanUrl}" target="_blank" rel="noreferrer noopener" ` +
                `class="o_social_formatted_link">${cleanUrl}</a>${trailing}`
        );
        return `@@SOCIAL_URL_${idx}@@`;
    });
    escaped = escaped.replace(
        HASHTAG_RE,
        '$1<span class="o_social_formatted_hashtag">$2</span>'
    );
    escaped = escaped.replace(
        MENTION_RE,
        '$1<span class="o_social_formatted_mention">$2</span>'
    );
    escaped = escaped.replace(/@@SOCIAL_URL_(\d+)@@/g, (_m, idx) => urls[Number(idx)] || "");
    escaped = escaped.replace(/\r?\n/g, "<br/>");
    return markup(escaped);
}

/**
 * Apply link/hashtag/mention formatting in-place on preview message containers.
 *
 * @param {HTMLElement | null} rootEl
 */
export function formatSocialPreviewElement(rootEl) {
    if (!rootEl) {
        return;
    }
    const targets = rootEl.querySelectorAll(".o_social_preview_message");
    for (const el of targets) {
        if (el.dataset.socialFormatted === "1") {
            continue;
        }
        const raw = el.innerText || el.textContent || "";
        el.innerHTML = formatSocialPostText(raw);
        el.dataset.socialFormatted = "1";
    }
}
