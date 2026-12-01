// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { onMounted, onWillUnmount, signal } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

function readBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
            const raw = String(reader.result || "");
            resolve(raw.includes(",") ? raw.split(",")[1] : raw);
        };
        reader.onerror = reject;
        reader.readAsDataURL(file);
    });
}

function attachPdfUploadMixin(ControllerClass, saveAsTemplate) {
    return class SignUploadController extends ControllerClass {
        pdfInputRef = signal(null);

        setup() {
            super.setup();
            this.signOrm = useService("orm");
            this.signAction = useService("action");
            this.signNotification = useService("notification");
            this._dropOverlay = null;
            this._dragDepth = 0;

            this._onDragEnter = (ev) => {
                if (ev.dataTransfer && Array.from(ev.dataTransfer.types || []).includes("Files")) {
                    ev.preventDefault();
                    this._dragDepth++;
                    this._showDropOverlay();
                }
            };
            this._onDragOver = (ev) => {
                if (ev.dataTransfer && Array.from(ev.dataTransfer.types || []).includes("Files")) {
                    ev.preventDefault();
                }
            };
            this._onDragLeave = () => {
                this._dragDepth = Math.max(0, this._dragDepth - 1);
                if (this._dragDepth === 0) {
                    this._hideDropOverlay();
                }
            };
            this._onDrop = async (ev) => {
                this._dragDepth = 0;
                this._hideDropOverlay();
                const files = Array.from((ev.dataTransfer && ev.dataTransfer.files) || []).filter(
                    (f) => f.type === "application/pdf" || f.name.toLowerCase().endsWith(".pdf")
                );
                if (files.length) {
                    ev.preventDefault();
                    await this._uploadPdfFiles(files);
                }
            };
            this._onSampleClick = async (ev) => {
                const btn = ev.target && ev.target.closest(".o_sign_try_sample_btn");
                if (!btn) {
                    return;
                }
                ev.preventDefault();
                const act = await this.signOrm.call("sign.template", "trigger_template_tour", []);
                if (act) {
                    await this.signAction.doAction(act);
                }
            };

            onMounted(() => {
                window.addEventListener("dragenter", this._onDragEnter);
                window.addEventListener("dragover", this._onDragOver);
                window.addEventListener("dragleave", this._onDragLeave);
                window.addEventListener("drop", this._onDrop);
                if (saveAsTemplate) {
                    document.addEventListener("click", this._onSampleClick);
                }
            });

            onWillUnmount(() => {
                this._hideDropOverlay();
                window.removeEventListener("dragenter", this._onDragEnter);
                window.removeEventListener("dragover", this._onDragOver);
                window.removeEventListener("dragleave", this._onDragLeave);
                window.removeEventListener("drop", this._onDrop);
                if (saveAsTemplate) {
                    document.removeEventListener("click", this._onSampleClick);
                }
            });
        }

        _showDropOverlay() {
            if (this._dropOverlay) {
                return;
            }
            const div = document.createElement("div");
            div.className = "o_sign_drop_overlay";
            div.innerHTML =
                '<div class="o_sign_drop_badge"><i class="oi" data-icon="upload"></i><span>Drop PDF to upload into Sign</span></div>';
            document.body.appendChild(div);
            this._dropOverlay = div;
        }

        _hideDropOverlay() {
            if (this._dropOverlay) {
                this._dropOverlay.remove();
                this._dropOverlay = null;
            }
        }

        onClickUploadPdf() {
            const el = this.pdfInputRef();
            if (el) {
                el.value = "";
                el.click();
            }
        }

        async onPdfFilesSelected(ev) {
            const files = Array.from(ev.target.files || []);
            if (files.length) {
                await this._uploadPdfFiles(files);
            }
        }

        async _uploadPdfFiles(files) {
            try {
                const payload = [];
                for (const f of files) {
                    payload.push({ name: f.name, datas: await readBase64(f) });
                }
                const created = await this.signOrm.call(
                    "sign.template",
                    "create_from_attachment_data",
                    [payload],
                    { active: Boolean(saveAsTemplate) }
                );
                if (created && created.id) {
                    const act = await this.signOrm.call("sign.template", "go_to_custom_template", [
                        [created.id],
                    ]);
                    await this.signAction.doAction(act);
                }
            } catch (err) {
                this.signNotification.add(
                    (err && err.data && err.data.message) || "Unable to upload PDF file.",
                    { type: "danger" }
                );
            }
        }
    };
}

class SignRequestListController extends attachPdfUploadMixin(ListController, false) {
    static template = "web.ListView";

    async openRecord(record) {
        const act = await this.signOrm.call("sign.request", "go_to_document", [[record.resId]]);
        if (act) {
            await this.signAction.doAction(act);
        }
    }
}

class SignRequestKanbanController extends attachPdfUploadMixin(KanbanController, false) {
    static template = "web.KanbanView";

    async openRecord(record) {
        const act = await this.signOrm.call("sign.request", "go_to_document", [[record.resId]]);
        if (act) {
            await this.signAction.doAction(act);
        }
    }
}

class SignTemplateKanbanController extends attachPdfUploadMixin(KanbanController, true) {
    static template = "web.KanbanView";

    async openRecord(record) {
        const act = await this.signOrm.call("sign.template", "go_to_custom_template", [
            [record.resId],
        ]);
        if (act) {
            await this.signAction.doAction(act);
        }
    }
}

class SignTemplateListController extends attachPdfUploadMixin(ListController, true) {
    static template = "web.ListView";

    async openRecord(record) {
        const act = await this.signOrm.call("sign.template", "go_to_custom_template", [
            [record.resId],
        ]);
        if (act) {
            await this.signAction.doAction(act);
        }
    }
}

registry.category("views").add("sign_request_list", {
    ...listView,
    Controller: SignRequestListController,
    buttonTemplate: "sign.SignRequestListView.Buttons",
});

registry.category("views").add("sign_request_kanban", {
    ...kanbanView,
    Controller: SignRequestKanbanController,
    buttonTemplate: "sign.SignRequestKanbanView.Buttons",
});

registry.category("views").add("sign_template_kanban", {
    ...kanbanView,
    Controller: SignTemplateKanbanController,
    buttonTemplate: "sign.SignTemplateKanbanView.Buttons",
});

registry.category("views").add("sign_template_list", {
    ...listView,
    Controller: SignTemplateListController,
    buttonTemplate: "sign.SignTemplateListView.Buttons",
});
