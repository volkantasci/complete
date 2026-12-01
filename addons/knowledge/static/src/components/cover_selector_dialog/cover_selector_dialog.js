// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { rpc } from "@web/core/network/rpc";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class KnowledgeCoverSelectorDialog extends Component {
    static template = "knowledge.CoverSelectorDialog";
    static components = { Dialog };

    props = useProps({
        articleId: t.number(),
        articleName: t.string().optional(""),
        onCoverSelected: t.function(),
        close: t.function(),
    });

    fileInputRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({
            query: this.props.articleName || "",
            urlInputOpen: false,
            imageUrl: "",
            uploadedCovers: [],
            unsplashResults: [],
            searching: false,
            uploading: false,
            unsplashError: false,
        });
        this._searchTimer = null;
        onWillStart(() => this.loadUploadedCovers());
    }

    async loadUploadedCovers() {
        const covers = await this.orm.searchRead(
            "knowledge.cover",
            [],
            ["id", "attachment_id", "attachment_url"],
            { order: "id desc", limit: 40 }
        );
        this.state.uploadedCovers = covers.filter((c) => Boolean(c.attachment_url));
    }

    onSearchInput(ev) {
        const value = ev.target.value;
        this.state.query = value;
        clearTimeout(this._searchTimer);
        if (value.trim().length >= 2) {
            this._searchTimer = setTimeout(() => this.searchUnsplash(value.trim()), 300);
        } else {
            this.state.unsplashResults = [];
        }
    }

    async searchUnsplash(query) {
        this.state.searching = true;
        this.state.unsplashError = false;
        try {
            const res = await rpc("/web_unsplash/fetch_images", {
                query,
                orientation: "landscape",
                per_page: 12,
                page: 1,
            });
            if (res && !res.error) {
                this.state.unsplashResults = res.list || res.results || [];
            } else {
                this.state.unsplashResults = [];
                this.state.unsplashError = true;
            }
        } catch {
            this.state.unsplashResults = [];
            this.state.unsplashError = true;
        } finally {
            this.state.searching = false;
        }
    }

    toggleUrlInput() {
        this.state.urlInputOpen = !this.state.urlInputOpen;
    }

    onTriggerUpload() {
        this.fileInputRef()?.click();
    }

    async onFileChange(ev) {
        const file = ev.target.files?.[0];
        if (!file) {
            return;
        }
        this.state.uploading = true;
        try {
            const base64 = await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => {
                    const str = String(reader.result || "");
                    resolve(str.includes(",") ? str.split(",")[1] : str);
                };
                reader.onerror = reject;
                reader.readAsDataURL(file);
            });
            const [attId] = await this.orm.create("ir.attachment", [
                {
                    name: file.name,
                    datas: base64,
                    mimetype: file.type || "image/png",
                    res_model: "knowledge.cover",
                    res_id: 0,
                },
            ]);
            const [coverId] = await this.orm.create("knowledge.cover", [
                { attachment_id: attId },
            ]);
            await this.selectCover(coverId);
        } catch {
            this.notification.add(_t("Unable to upload cover image."), { type: "danger" });
        } finally {
            this.state.uploading = false;
            if (ev.target) {
                ev.target.value = "";
            }
        }
    }

    async onSubmitUrl() {
        const url = this.state.imageUrl.trim();
        if (!url) {
            return;
        }
        this.state.uploading = true;
        try {
            const [attId] = await this.orm.create("ir.attachment", [
                {
                    name: url.split("/").pop() || "cover",
                    type: "url",
                    url,
                    res_model: "knowledge.cover",
                    res_id: 0,
                },
            ]);
            const [coverId] = await this.orm.create("knowledge.cover", [
                { attachment_id: attId },
            ]);
            await this.selectCover(coverId);
        } catch {
            this.notification.add(_t("Could not save the provided image URL."), { type: "danger" });
        } finally {
            this.state.uploading = false;
        }
    }

    async onPickUnsplash(photo) {
        const imgUrl = photo.urls?.regular || photo.urls?.full || photo.url;
        if (!imgUrl) {
            return;
        }
        this.state.uploading = true;
        try {
            const uploaded = await rpc("/web_unsplash/attachment/add", {
                unsplashurls: {
                    [photo.id || "cover"]: {
                        url: imgUrl,
                        download_url: photo.links?.download_location || photo.download_url,
                        description: photo.alt_description || photo.description || "",
                    },
                },
                query: this.state.query || "cover",
                res_model: "knowledge.cover",
            });
            if (uploaded?.length) {
                const [coverId] = await this.orm.create("knowledge.cover", [
                    { attachment_id: uploaded[0].id },
                ]);
                await this.selectCover(coverId);
            }
        } finally {
            this.state.uploading = false;
        }
    }

    async selectCover(coverId) {
        await this.props.onCoverSelected(coverId);
        this.props.close();
    }

    async onDeleteCover(ev, cover) {
        ev.stopPropagation();
        await this.orm.unlink("knowledge.cover", [cover.id]);
        this.state.uploadedCovers = this.state.uploadedCovers.filter((c) => c.id !== cover.id);
    }
}
