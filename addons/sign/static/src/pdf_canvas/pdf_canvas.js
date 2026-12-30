// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onWillUnmount, onWillUpdateProps, proxy, signal, t, useProps } from "@odoo/owl";
import { loadJS } from "@web/core/assets";

let pdfJsPromise = null;

async function ensurePdfJs() {
    if (globalThis.pdfjsLib) {
        return globalThis.pdfjsLib;
    }
    if (!pdfJsPromise) {
        pdfJsPromise = (async () => {
            await Promise.all([
                loadJS("/web/static/lib/pdfjs/build/pdf.js", { type: "module" }),
                loadJS("/web/static/lib/pdfjs/build/pdf.worker.js", { type: "module" }),
            ]);
            if (globalThis.pdfjsLib && globalThis.pdfjsLib.GlobalWorkerOptions) {
                globalThis.pdfjsLib.GlobalWorkerOptions.workerSrc =
                    "/web/static/lib/pdfjs/build/pdf.worker.js";
            }
            return globalThis.pdfjsLib;
        })();
    }
    return pdfJsPromise;
}

export class SignPdfCanvas extends Component {
    static template = "sign.SignPdfCanvas";

    props = useProps({
        pdfUrl: t.string(),
        mode: t.string(), // "edit" | "preview" | "sign"
        items: t.array().optional(),
        roles: t.array().optional(),
        values: t.object().optional(),
        frameValues: t.object().optional(),
        selectedItemId: t.any().optional(),
        activeItemId: t.any().optional(),
        invalidItemIds: t.array().optional(),
        readonly: t.boolean().optional(),
        onSelectItem: t.function().optional(),
        onDropNewItem: t.function().optional(),
        onMoveItem: t.function().optional(),
        onResizeItem: t.function().optional(),
        onValueChange: t.function().optional(),
        onClickSignatureField: t.function().optional(),
        onBackgroundClick: t.function().optional(),
    });

    scrollRef = signal(null);

    setup() {
        this.pdfDoc = null;
        this.renderNonce = 0;
        this.activeRenderTasks = [];
        this.dragState = null;

        this.state = proxy({
            loading: true,
            error: "",
            numPages: 1,
            currentPage: 1,
            zoomMode: "auto",
            scale: 1.0,
            pages: [],
            thumbsOpen: false,
            searchOpen: false,
            searchQuery: "",
            searchMatchInfo: "",
        });

        this._onWindowMouseMove = (ev) => this._handleDragMove(ev);
        this._onWindowMouseUp = () => this._handleDragEnd();
        this._onWindowResize = () => {
            if (this.state.zoomMode === "auto" || this.state.zoomMode === "page-fit") {
                this._renderAllPages();
            }
        };

        onMounted(async () => {
            window.addEventListener("mousemove", this._onWindowMouseMove);
            window.addEventListener("mouseup", this._onWindowMouseUp);
            window.addEventListener("resize", this._onWindowResize);
            await this._loadPdf(this.props.pdfUrl);
        });

        onWillUpdateProps(async (nextProps) => {
            if (nextProps.pdfUrl !== this.props.pdfUrl) {
                await this._loadPdf(nextProps.pdfUrl);
            }
        });

        onWillUnmount(() => {
            this._cancelActiveRenders();
            window.removeEventListener("mousemove", this._onWindowMouseMove);
            window.removeEventListener("mouseup", this._onWindowMouseUp);
            window.removeEventListener("resize", this._onWindowResize);
        });
    }

    _cancelActiveRenders() {
        for (const task of this.activeRenderTasks) {
            try {
                task.cancel();
            } catch {
                // Ignore cancellation errors on completed tasks
            }
        }
        this.activeRenderTasks = [];
    }

    async _loadPdf(url) {
        if (!url) {
            this.state.loading = false;
            this.state.pages = [];
            return;
        }
        this.state.loading = true;
        this.state.error = "";
        try {
            const pdfjsLib = await ensurePdfJs();
            // Supply the PDF.js resource directories explicitly: without
            // CMaps and standard font data Arabic/CID and non-embedded-font
            // PDFs render scrambled (or fail to open) in the canvas viewer.
            const loadingTask = pdfjsLib.getDocument({
                url,
                cMapUrl: "/web/static/lib/pdfjs/web/cmaps/",
                cMapPacked: true,
                standardFontDataUrl: "/web/static/lib/pdfjs/web/standard_fonts/",
                wasmUrl: "/web/static/lib/pdfjs/web/wasm/",
                useSystemFonts: true,
            });
            this.pdfDoc = await loadingTask.promise;
            this.state.numPages = this.pdfDoc.numPages || 1;
            this.state.currentPage = 1;
            // Clear loading flag BEFORE painting so Owl mounts the <canvas> elements
            this.state.loading = false;
            await this._renderAllPages();
        } catch (err) {
            console.error("SignPdfCanvas failed to load PDF:", err);
            this.state.error = "Unable to render this PDF document.";
            this.state.loading = false;
        }
    }

    _getScrollGeometry() {
        const scroller = this.scrollRef();
        if (!scroller) {
            return { availW: 820, availH: 760 };
        }
        // Use the actual computed paddings of the pages column (responsive:
        // 24px desktop, 12px mobile, plus the mobile bottom-sheet clearance)
        // instead of a hard-coded 48px so the PDF fits the real available width
        // and centers in both LTR and RTL at 390px (issue #3).
        const col = scroller.querySelector(".o_sign_pdf_pages_col");
        const isMobile = window.matchMedia("(max-width: 767.98px)").matches;
        let padX = 48;
        // Keep the desktop page-fit height calculation unchanged; on mobile
        // include the responsive top/bottom padding (bottom-sheet clearance).
        let padY = 40;
        if (col) {
            const cs = window.getComputedStyle(col);
            padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
            if (isMobile) {
                padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
            }
        } else if (isMobile) {
            // Initial render before the pages column is mounted: mirror the
            // mobile responsive padding from sign_editor.scss.
            padX = 24;
            padY = 126;
        }
        return {
            availW: Math.max(280, scroller.clientWidth - padX),
            availH: Math.max(360, scroller.clientHeight - padY),
        };
    }

    _computeScaleForPage(baseViewport) {
        const { availW, availH } = this._getScrollGeometry();
        if (this.state.zoomMode === "auto") {
            const fitW = Math.min(availW, 900) / baseViewport.width;
            return Math.max(0.45, Math.min(1.5, fitW));
        }
        if (this.state.zoomMode === "page-fit") {
            return Math.max(0.4, Math.min(availW / baseViewport.width, availH / baseViewport.height));
        }
        const numeric = parseFloat(this.state.zoomMode);
        return Number.isFinite(numeric) ? numeric : 1.0;
    }

    async _renderAllPages() {
        if (!this.pdfDoc) {
            return;
        }
        this._cancelActiveRenders();
        const nonce = ++this.renderNonce;
        const pagesMeta = [];
        for (let num = 1; num <= this.pdfDoc.numPages; num++) {
            const page = await this.pdfDoc.getPage(num);
            const baseVp = page.getViewport({ scale: 1.0 });
            const scale = this._computeScaleForPage(baseVp);
            const vp = page.getViewport({ scale });
            pagesMeta.push({
                pageNum: num,
                width: Math.round(vp.width),
                height: Math.round(vp.height),
                scale,
                page,
            });
        }
        if (nonce !== this.renderNonce) {
            return;
        }
        this.state.loading = false;
        this.state.scale = pagesMeta.length ? pagesMeta[0].scale : 1.0;
        this.state.pages = pagesMeta.map((p) => ({
            pageNum: p.pageNum,
            width: p.width,
            height: p.height,
        }));

        // Wait until Owl commits the <canvas> elements to the DOM
        let rootEl = null;
        for (let attempt = 0; attempt < 10; attempt++) {
            await new Promise((resolve) =>
                requestAnimationFrame(() => requestAnimationFrame(resolve))
            );
            if (nonce !== this.renderNonce) {
                return;
            }
            rootEl = this.scrollRef();
            if (rootEl && rootEl.querySelector("canvas[data-page-canvas='1']")) {
                break;
            }
        }
        if (!rootEl) {
            return;
        }
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        for (const meta of pagesMeta) {
            if (nonce !== this.renderNonce) {
                return;
            }
            const canvas = rootEl.querySelector(`canvas[data-page-canvas='${meta.pageNum}']`);
            if (!canvas) {
                continue;
            }
            // PDF page coordinates are always laid out left-to-right, regardless
            // of the UI language. A canvas 2D context inherits CSS `direction`
            // from its element ("inherit" by default); under an RTL page (Arabic
            // UI, `.o_web_client`/html dir=rtl) every per-glyph `fillText` call
            // then anchors the glyph's right edge at x instead of its left edge,
            // scattering letters ("INVOICE" -> "NVO CE"). Pin the canvas and its
            // context to LTR before painting; also reset after each resize since
            // changing canvas.width/height resets the context state.
            canvas.style.direction = "ltr";
            const vp = meta.page.getViewport({ scale: meta.scale * dpr });
            canvas.width = Math.round(vp.width);
            canvas.height = Math.round(vp.height);
            canvas.style.width = `${meta.width}px`;
            canvas.style.height = `${meta.height}px`;
            const ctx = canvas.getContext("2d");
            if (ctx) {
                ctx.direction = "ltr";
                ctx.fillStyle = "#ffffff";
                ctx.fillRect(0, 0, canvas.width, canvas.height);
                const renderTask = meta.page.render({ canvasContext: ctx, viewport: vp });
                this.activeRenderTasks.push(renderTask);
                try {
                    await renderTask.promise;
                } catch (err) {
                    if (err && err.name !== "RenderingCancelledException") {
                        console.error("SignPdfCanvas page render error:", err);
                    }
                }
            }
        }
    }

    itemsForPage(pageNum) {
        return (this.props.items || []).filter((it) => Number(it.page) === Number(pageNum));
    }

    roleNameFor(item) {
        const roles = this.props.roles || [];
        const found = roles.find((r) => r.id === item.responsible_id);
        return (found && found.name) || item.role_name || item.name || "Signature";
    }

    getValue(item) {
        const vals = this.props.values || {};
        if (vals[item.id] !== undefined) {
            return vals[item.id];
        }
        return item.value || "";
    }

    getDisplayImage(item) {
        const fvals = this.props.frameValues || {};
        const fv = fvals[item.id];
        if (fv && fv.frame_value) {
            return fv.frame_value;
        }
        if (item.frame_value) {
            return item.frame_value;
        }
        return this.getValue(item) || "";
    }

    isTruthy(val) {
        const s = String(val || "").toLowerCase();
        return s === "on" || s === "true" || s === "1" || s === "yes";
    }

    overlayClasses(item) {
        const cls = ["o_sign_field_overlay", `o_color_responsible_${item.color_idx || 0}`];
        if (this.props.mode === "edit") {
            cls.push("o_mode_editor");
            if (this.props.selectedItemId === item.id) {
                cls.push("o_selected");
            }
        } else if (this.props.mode === "sign" && item.editable) {
            cls.push("o_mode_sign");
            if (this.getValue(item)) {
                cls.push("o_filled");
            }
            if (this.props.activeItemId === item.id) {
                cls.push("o_active_field");
            }
            if ((this.props.invalidItemIds || []).includes(item.id)) {
                cls.push("o_invalid_field");
            }
        } else {
            cls.push("o_mode_preview");
        }
        if (item.item_type === "stamp") {
            cls.push("o_type_stamp");
        }
        return cls.join(" ");
    }

    overlayStyle(item) {
        const left = (Number(item.posX || 0) * 100).toFixed(3);
        const top = (Number(item.posY || 0) * 100).toFixed(3);
        const width = (Number(item.width || 0.15) * 100).toFixed(3);
        const height = (Number(item.height || 0.025) * 100).toFixed(3);
        return `left:${left}%; top:${top}%; width:${width}%; height:${height}%;`;
    }

    onStageBackgroundClick() {
        if (this.props.onBackgroundClick) {
            this.props.onBackgroundClick();
        }
    }

    onItemClick(item, ev) {
        if (this.props.mode === "edit") {
            if (this.props.onSelectItem) {
                this.props.onSelectItem(item, ev.currentTarget.getBoundingClientRect());
            }
            return;
        }
        if (
            this.props.mode === "sign" &&
            item.editable &&
            (item.item_type === "signature" || item.item_type === "initial")
        ) {
            if (this.props.onClickSignatureField) {
                this.props.onClickSignatureField(item);
            }
        }
    }

    onValueChange(item, val) {
        if (this.props.onValueChange) {
            this.props.onValueChange(item, val);
        }
    }

    onRadioSelect(item) {
        if (!this.props.onValueChange) {
            return;
        }
        const rset = item.radio_set_id;
        if (rset) {
            for (const sib of this.props.items || []) {
                if (sib.radio_set_id === rset) {
                    this.props.onValueChange(sib, sib.id === item.id ? "on" : "");
                }
            }
        } else {
            this.props.onValueChange(item, "on");
        }
    }

    onPageDragOver(ev) {
        if (this.props.mode === "edit" && !this.props.readonly) {
            ev.dataTransfer.dropEffect = "copy";
        }
    }

    onPageDrop(pageNum, ev) {
        if (this.props.mode !== "edit" || this.props.readonly || !this.props.onDropNewItem) {
            return;
        }
        const raw = ev.dataTransfer && ev.dataTransfer.getData("application/x-sign-field");
        if (!raw) {
            return;
        }
        let payload;
        try {
            payload = JSON.parse(raw);
        } catch {
            return;
        }
        const rect = ev.currentTarget.getBoundingClientRect();
        const posX = Math.max(0.01, Math.min(0.88, (ev.clientX - rect.left) / rect.width));
        const posY = Math.max(0.01, Math.min(0.95, (ev.clientY - rect.top) / rect.height));
        this.props.onDropNewItem({ ...payload, page: pageNum, posX, posY });
    }

    onItemMouseDown(item, ev) {
        if (this.props.mode !== "edit" || this.props.readonly) {
            return;
        }
        const pageEl = ev.currentTarget.closest(".o_sign_pdf_page_wrap");
        if (!pageEl) {
            return;
        }
        const rect = pageEl.getBoundingClientRect();
        this.dragState = {
            kind: "move",
            item,
            startX: ev.clientX,
            startY: ev.clientY,
            origX: Number(item.posX || 0),
            origY: Number(item.posY || 0),
            pageW: rect.width,
            pageH: rect.height,
        };
    }

    onResizeMouseDown(item, ev) {
        if (this.props.mode !== "edit" || this.props.readonly) {
            return;
        }
        const pageEl = ev.currentTarget.closest(".o_sign_pdf_page_wrap");
        if (!pageEl) {
            return;
        }
        const rect = pageEl.getBoundingClientRect();
        this.dragState = {
            kind: "resize",
            item,
            startX: ev.clientX,
            startY: ev.clientY,
            origW: Number(item.width || 0.15),
            origH: Number(item.height || 0.025),
            pageW: rect.width,
            pageH: rect.height,
        };
    }

    _handleDragMove(ev) {
        if (!this.dragState) {
            return;
        }
        const st = this.dragState;
        const dx = (ev.clientX - st.startX) / st.pageW;
        const dy = (ev.clientY - st.startY) / st.pageH;
        if (st.kind === "move" && this.props.onMoveItem) {
            const nx = Math.max(0.0, Math.min(1.0 - Number(st.item.width || 0.05), st.origX + dx));
            const ny = Math.max(0.0, Math.min(1.0 - Number(st.item.height || 0.02), st.origY + dy));
            this.props.onMoveItem(st.item.id, Number(nx.toFixed(3)), Number(ny.toFixed(3)));
        } else if (st.kind === "resize" && this.props.onResizeItem) {
            const nw = Math.max(0.015, Math.min(1.0 - Number(st.item.posX || 0), st.origW + dx));
            const nh = Math.max(0.012, Math.min(1.0 - Number(st.item.posY || 0), st.origH + dy));
            this.props.onResizeItem(st.item.id, Number(nw.toFixed(3)), Number(nh.toFixed(3)));
        }
    }

    _handleDragEnd() {
        this.dragState = null;
    }

    prevPage() {
        if (this.state.currentPage > 1) {
            this.scrollToPage(this.state.currentPage - 1);
        }
    }

    nextPage() {
        if (this.state.currentPage < this.state.numPages) {
            this.scrollToPage(this.state.currentPage + 1);
        }
    }

    onPageInputChange(ev) {
        const num = Math.max(1, Math.min(this.state.numPages, parseInt(ev.target.value, 10) || 1));
        this.scrollToPage(num);
    }

    scrollToPage(pageNum) {
        this.state.currentPage = pageNum;
        const scroller = this.scrollRef();
        if (!scroller) {
            return;
        }
        const target = scroller.querySelector(`.o_sign_pdf_page_wrap[data-page-number='${pageNum}']`);
        if (target) {
            target.scrollIntoView({ behavior: "smooth", block: "start" });
        }
    }

    onViewportScroll() {
        const scroller = this.scrollRef();
        if (!scroller) {
            return;
        }
        const wraps = scroller.querySelectorAll(".o_sign_pdf_page_wrap");
        const topEdge = scroller.getBoundingClientRect().top + 80;
        for (const el of wraps) {
            const r = el.getBoundingClientRect();
            if (r.top <= topEdge && r.bottom >= topEdge) {
                this.state.currentPage = Number(el.dataset.pageNumber) || 1;
                break;
            }
        }
    }

    zoomIn() {
        const next = Math.min(2.0, Number((this.state.scale + 0.15).toFixed(2)));
        this.state.zoomMode = String(next);
        this._renderAllPages();
    }

    zoomOut() {
        const next = Math.max(0.5, Number((this.state.scale - 0.15).toFixed(2)));
        this.state.zoomMode = String(next);
        this._renderAllPages();
    }

    onZoomSelect(ev) {
        this.state.zoomMode = ev.target.value;
        this._renderAllPages();
    }

    toggleThumbs() {
        this.state.thumbsOpen = !this.state.thumbsOpen;
    }

    toggleSearchBar() {
        this.state.searchOpen = !this.state.searchOpen;
        if (!this.state.searchOpen) {
            this.state.searchQuery = "";
            this.state.searchMatchInfo = "";
        }
    }

    async onSearchText(ev) {
        const q = (ev.target.value || "").trim().toLowerCase();
        this.state.searchQuery = q;
        if (!q || !this.pdfDoc) {
            this.state.searchMatchInfo = "";
            return;
        }
        for (let p = 1; p <= this.pdfDoc.numPages; p++) {
            const page = await this.pdfDoc.getPage(p);
            const txtContent = await page.getTextContent();
            const joined = txtContent.items.map((i) => i.str).join(" ").toLowerCase();
            if (joined.includes(q)) {
                this.state.searchMatchInfo = `Match on page ${p}`;
                this.scrollToPage(p);
                return;
            }
        }
        this.state.searchMatchInfo = "No match";
    }
}
