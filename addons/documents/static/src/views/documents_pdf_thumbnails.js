// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { loadJS } from "@web/core/assets";
import { rpc } from "@web/core/network/rpc";

const PDFJS_ROOT = "/web/static/lib/pdfjs";
const THUMB_WIDTH = 400;
const THUMB_HEIGHT = 280;
let pdfjsPromise = null;

async function ensurePdfJs() {
    if (globalThis.pdfjsLib) {
        return globalThis.pdfjsLib;
    }
    if (!pdfjsPromise) {
        pdfjsPromise = (async () => {
            await Promise.all([
                loadJS(`${PDFJS_ROOT}/build/pdf.js`, { type: "module" }),
                loadJS(`${PDFJS_ROOT}/build/pdf.worker.js`, { type: "module" }),
            ]);
            if (globalThis.pdfjsLib?.GlobalWorkerOptions) {
                globalThis.pdfjsLib.GlobalWorkerOptions.workerSrc = `${PDFJS_ROOT}/build/pdf.worker.js`;
            }
            return globalThis.pdfjsLib;
        })();
    }
    return pdfjsPromise;
}

/** Render the first page of a PDF URL to a small PNG data URL for the document card. */
export async function renderPdfFirstPageThumbnail(url, { width = THUMB_WIDTH, height = THUMB_HEIGHT } = {}) {
    const pdfjsLib = await ensurePdfJs();
    if (!pdfjsLib) {
        return null;
    }
    const loadingTask = pdfjsLib.getDocument({
        url,
        cMapUrl: `${PDFJS_ROOT}/web/cmaps/`,
        cMapPacked: true,
        standardFontDataUrl: `${PDFJS_ROOT}/web/standard_fonts/`,
        wasmUrl: `${PDFJS_ROOT}/web/wasm/`,
        useSystemFonts: true,
    });
    const pdf = await loadingTask.promise;
    try {
        const page = await pdf.getPage(1);
        const baseViewport = page.getViewport({ scale: 1 });
        const scale = Math.min(width / baseViewport.width, height / baseViewport.height);
        const viewport = page.getViewport({ scale });
        const canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(viewport.width));
        canvas.height = Math.max(1, Math.round(viewport.height));
        const ctx = canvas.getContext("2d");
        if (!ctx) {
            return null;
        }
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        await page.render({ canvasContext: ctx, viewport }).promise;
        return canvas.toDataURL("image/png");
    } finally {
        await pdf.destroy();
    }
}

/**
 * Generate and persist the card thumbnail of one PDF document that has none (issue #3:
 * uploaded PDFs showed the generic icon while the seeded sample documents had previews).
 */
export async function generateDocumentThumbnail(doc) {
    if (!doc || doc.has_thumbnail || doc.thumbnail_status === "client_generated" || !doc.access_token) {
        return false;
    }
    const dataUrl = await renderPdfFirstPageThumbnail(`/documents/content/${doc.access_token}`);
    if (!dataUrl) {
        return false;
    }
    // Binary fields receive base64 without the data-URL prefix.
    const base64 = dataUrl.includes(",") ? dataUrl.split(",", 2)[1] : dataUrl;
    await rpc(`/documents/document/${doc.id}/update_thumbnail`, { thumbnail: base64 });
    doc.has_thumbnail = true;
    doc.thumbnail_status = "client_generated";
    return true;
}
