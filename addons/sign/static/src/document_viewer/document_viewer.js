// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

import { AdoptSignatureModal, ThankYouModal } from "@sign/dialogs/sign_dialogs";
import { SignPdfCanvas } from "@sign/pdf_canvas/pdf_canvas";

export class SignDocumentViewer extends Component {
    static template = "sign.DocumentViewer";
    static components = { Dropdown, DropdownItem, SignPdfCanvas, AdoptSignatureModal, ThankYouModal };

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        const act = this.props.action || {};
        const ctx = act.context || {};
        this.requestId = ctx.id || ctx.active_id || act.res_id;
        this.token = ctx.token || ctx.sign_token || "";
        this.isSignMode = act.tag === "sign.SignableDocument";

        this.state = proxy({
            doc: { documents: [], signers: [], tag_ids: [] },
            docIdx: 0,
            values: {},
            frameValues: {},
            activeItemId: null,
            invalidItemIds: [],
            started: false,
            arrowTop: 190,
            sigModalItem: null,
            thankYou: null,
            otherDocuments: [],
        });

        onWillStart(async () => {
            await this.loadDocument();
        });
    }

    async loadDocument() {
        if (!this.requestId) {
            return;
        }
        const data = await rpc(`/sign/get_document/${this.requestId}/${this.token || "0"}`);
        this.state.doc = data || { documents: [], signers: [], tag_ids: [] };
        this.token = this.state.doc.token || this.token;
        const valuePool = this.state.doc.value_pool || [];
        const vals = {};
        const fvals = {};
        for (const d of this.state.doc.documents || []) {
            for (const it of d.items || []) {
                if (it.value_ref !== undefined && it.value_ref !== null) {
                    vals[it.id] = valuePool[parseInt(it.value_ref, 10)] || "";
                    delete it.value_ref;
                } else {
                    vals[it.id] = it.value || "";
                }
                let frameValue = it.frame_value || "";
                if (it.frame_value_ref !== undefined && it.frame_value_ref !== null) {
                    frameValue = valuePool[parseInt(it.frame_value_ref, 10)] || "";
                    delete it.frame_value_ref;
                }
                if (frameValue) {
                    fvals[it.id] = {
                        frame_value: frameValue,
                        frame_has_hash: Boolean(it.frame_has_hash),
                    };
                }
            }
        }
        this.state.values = vals;
        this.state.frameValues = fvals;
    }

    get activeDocument() {
        const docs = this.state.doc.documents || [];
        return docs[this.state.docIdx] || null;
    }

    get editableRequiredItems() {
        const out = [];
        for (const d of this.state.doc.documents || []) {
            for (const it of d.items || []) {
                if (it.editable && it.required) {
                    out.push(it);
                }
            }
        }
        return out;
    }

    get missingRequiredItems() {
        const doneRadioSets = new Set();
        for (const d of this.state.doc.documents || []) {
            for (const it of d.items || []) {
                if (it.item_type === "radio" && it.radio_set_id && this.state.values[it.id]) {
                    doneRadioSets.add(it.radio_set_id);
                }
            }
        }
        return this.editableRequiredItems.filter((it) => {
            if (it.item_type === "radio" && it.radio_set_id) {
                return !doneRadioSets.has(it.radio_set_id);
            }
            return !String(this.state.values[it.id] || "").trim();
        });
    }

    get allRequiredFilled() {
        return this.missingRequiredItems.length === 0;
    }

    get guidedLabel() {
        if (!this.state.started) {
            return "Click to start";
        }
        const next = this.missingRequiredItems[0];
        if (!next) {
            return "Send it";
        }
        return next.tip || "Next";
    }

    stepDoc(delta) {
        const maxIdx = (this.state.doc.documents || []).length - 1;
        this.state.docIdx = Math.max(0, Math.min(maxIdx, this.state.docIdx + delta));
    }

    onValueChange(item, val) {
        this.state.values[item.id] = val;
        this.state.invalidItemIds = this.state.invalidItemIds.filter((id) => id !== item.id);
    }

    openSignatureModal(item) {
        this.state.activeItemId = item.id;
        this.state.sigModalItem = item;
    }

    async onAdoptSignature({ signature, frame_value, frame_has_hash, signAll }) {
        const target = this.state.sigModalItem;
        if (!target) {
            return;
        }
        const matches = signAll
            ? (this.state.doc.documents || []).flatMap((d) =>
                  (d.items || []).filter((i) => i.editable && i.item_type === target.item_type)
              )
            : [target];
        for (const it of matches) {
            this.state.values[it.id] = signature;
            this.state.frameValues[it.id] = { frame_value, frame_has_hash };
            this.state.invalidItemIds = this.state.invalidItemIds.filter((id) => id !== it.id);
        }
        this.state.sigModalItem = null;
        try {
            await rpc("/sign/update_user_signature", {
                sign_type: target.item_type,
                signature,
                frame: frame_value,
            });
        } catch {
            // non-blocking stored signature update
        }
    }

    onGuidedNext() {
        this.state.started = true;
        const missing = this.missingRequiredItems;
        if (!missing.length) {
            this.onValidateAndSend();
            return;
        }
        const target = missing[0];
        const docIdx = (this.state.doc.documents || []).findIndex((d) => d.id === target.document_id);
        if (docIdx >= 0 && docIdx !== this.state.docIdx) {
            this.state.docIdx = docIdx;
        }
        this.state.activeItemId = target.id;
        const el = document.querySelector(`[data-sign-item-id='${target.id}']`);
        if (el) {
            el.scrollIntoView({ behavior: "smooth", block: "center" });
            const r = el.getBoundingClientRect();
            this.state.arrowTop = Math.max(120, Math.min(window.innerHeight - 100, Math.round(r.top)));
            if (target.item_type === "signature" || target.item_type === "initial") {
                this.openSignatureModal(target);
            } else {
                const inp = el.querySelector("input, textarea, select");
                if (inp) {
                    inp.focus();
                }
            }
        }
    }

    async onValidateAndSend() {
        const missing = this.missingRequiredItems;
        if (missing.length) {
            this.state.invalidItemIds = missing.map((i) => i.id);
            this.onGuidedNext();
            return;
        }
        const res = await rpc(`/sign/sign/${this.requestId}/${this.token}`, {
            signature: this.state.values,
            frame: this.state.frameValues,
        });
        if (!res || !res.success) {
            this.notification.add((res && res.error) || "Unable to complete signature.", {
                type: "danger",
            });
            return;
        }
        this.state.otherDocuments = await rpc("/sign/sign_request_items", {
            request_id: this.requestId,
            token: this.token,
        });
        this.state.thankYou = res;
    }

    async onAfterSignClose() {
        this.state.thankYou = null;
        await this.action.doAction("sign.sign_request_action_all_documents");
    }

    async onSignNow() {
        const act = await this.orm.call("sign.request", "go_to_signable_document", [[this.requestId]]);
        await this.action.doAction(act);
    }

    onDownload(kind) {
        window.open(`/sign/download/${this.requestId}/${this.token}/${kind}`, "_blank");
    }

    async onOpenDetails() {
        const act = await this.orm.call("sign.request", "action_open_details", [[this.requestId]]);
        await this.action.doAction(act);
    }

    async onSaveAsTemplate() {
        const act = await this.orm.call("sign.request", "action_save_as_template", [[this.requestId]]);
        await this.action.doAction(act);
    }

    async onCancelRequest() {
        await this.orm.call("sign.request", "cancel", [[this.requestId]]);
        await this.loadDocument();
        this.notification.add("Signature request cancelled.", { type: "info" });
    }

    async onResendSigner(itemId) {
        await this.orm.call("sign.request.item", "action_resend", [[itemId]]);
        this.notification.add("Reminder email sent.", { type: "success" });
    }

    async onBackToDocuments() {
        await this.action.doAction("sign.sign_request_action_all_documents");
    }
}

registry.category("actions").add("sign.Document", SignDocumentViewer);
registry.category("actions").add("sign.SignableDocument", SignDocumentViewer);
