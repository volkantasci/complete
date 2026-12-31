// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { loadJS } from "@web/core/assets";
import { rpc } from "@web/core/network/rpc";

const PDFJS_ROOT = "/web/static/lib/pdfjs";
const THUMB_WIDTH = 400;
const THUMB_HEIGHT = 280;
const THUMB_BACKGROUND = "#ffffff";
// Raster image extensions that can be decoded and drawn to a canvas in the browser.
// SVG is intentionally excluded: an SVG can reference external resources/scripts and is
// better kept as a plain file-type tile.
const IMAGE_EXTENSIONS = new Set([".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff"]);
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

/** Normalized extension ("png", "pdf", ...) of a document card payload. */
export function documentExtension(doc) {
    const raw = (doc?.file_extension || "").trim();
    if (raw) {
        return raw.toLowerCase().replace(/^\./, "");
    }
    const name = (doc?.name || "").trim();
    const dot = name.lastIndexOf(".");
    return dot >= 0 ? name.slice(dot + 1).toLowerCase() : "";
}

/** True when a binary document can get a client-rendered raster image thumbnail. */
export function isImageDocument(doc) {
    if (!doc || doc.type !== "binary") {
        return false;
    }
    if (IMAGE_EXTENSIONS.has(`.${documentExtension(doc)}`)) {
        return true;
    }
    const mimetype = (doc.mimetype || "").toLowerCase();
    return mimetype.startsWith("image/") && !mimetype.includes("svg");
}

/** True when the document card gets a client-generated card thumbnail (PDF or image). */
export function supportsThumbnailGeneration(doc) {
    if (!doc || doc.type !== "binary") {
        return false;
    }
    return documentExtension(doc) === "pdf" || isImageDocument(doc);
}

function drawThumbnailCanvas(img, width, height) {
    // Shrink the largest edge to the thumbnail box while keeping the aspect ratio; never upscale.
    const naturalWidth = img.naturalWidth || img.width;
    const naturalHeight = img.naturalHeight || img.height;
    if (!naturalWidth || !naturalHeight) {
        return null;
    }
    const scale = Math.min(1, width / naturalWidth, height / naturalHeight);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(naturalHeight * scale));
    const ctx = canvas.getContext("2d");
    if (!ctx) {
        return null;
    }
    ctx.fillStyle = THUMB_BACKGROUND;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/png");
}

function loadImageForCanvas(url) {
    return new Promise((resolve, reject) => {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => resolve(img);
        img.onerror = () => reject(new Error("Image could not be loaded for thumbnail"));
        img.src = url;
    });
}

/** Render a raster image URL to a small PNG data URL for the document card. */
export async function renderImageThumbnail(url, { width = THUMB_WIDTH, height = THUMB_HEIGHT } = {}) {
    const img = await loadImageForCanvas(url);
    return drawThumbnailCanvas(img, width, height);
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
        ctx.fillStyle = THUMB_BACKGROUND;
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        await page.render({ canvasContext: ctx, viewport }).promise;
        return canvas.toDataURL("image/png");
    } finally {
        await pdf.destroy();
    }
}

/**
 * Generate and persist the card thumbnail of one PDF or image document that has none
 * (issue #3: uploaded PDFs showed the generic icon while the seeded sample documents had
 * previews; the follow-up extends the same pipeline to raster images).
 */
export async function generateDocumentThumbnail(doc) {
    if (!doc || doc.has_thumbnail || doc.thumbnail_status === "client_generated" || !doc.access_token) {
        return false;
    }
    if (!supportsThumbnailGeneration(doc)) {
        return false;
    }
    const url = `/documents/content/${doc.access_token}`;
    const dataUrl = isImageDocument(doc)
        ? await renderImageThumbnail(url)
        : await renderPdfFirstPageThumbnail(url);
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
