// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, proxy, whenReady } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { rpc } from "@web/core/network/rpc";
import { mountComponent } from "@web/env";

import {
    AdoptSignatureModal,
    DeclineModal,
    DelegateModal,
    PublicIdentifyModal,
    RefusedModal,
    SmsVerifyModal,
    ThankYouModal,
} from "@sign/dialogs/sign_dialogs";
import { SignPdfCanvas } from "@sign/pdf_canvas/pdf_canvas";

export class PublicSignApp extends Component {
    static template = "sign.PublicSignApp";
    static components = {
        Dropdown,
        DropdownItem,
        MainComponentsContainer,
        SignPdfCanvas,
        AdoptSignatureModal,
        ThankYouModal,
        DeclineModal,
        DelegateModal,
        PublicIdentifyModal,
        RefusedModal,
        SmsVerifyModal,
    };

    setup() {
        const payload = window.__SIGN_PUBLIC_PAYLOAD__ || { documents: [], signers: [] };
        const domPool = Array.from(
            document.querySelectorAll(".o_sign_value_pool_input_info")
        ).map((el) => el.dataset.value || "");
        const valuePool = domPool.length ? domPool : payload.value_pool || [];
        const initialVals = {};
        const initialFrames = {};
        for (const d of payload.documents || []) {
            for (const it of d.items || []) {
                if (it.value_ref !== undefined && it.value_ref !== null) {
                    initialVals[it.id] = valuePool[parseInt(it.value_ref, 10)] || "";
                    delete it.value_ref;
                } else {
                    initialVals[it.id] = it.value || "";
                }
                let frameValue = it.frame_value || "";
                if (it.frame_value_ref !== undefined && it.frame_value_ref !== null) {
                    frameValue = valuePool[parseInt(it.frame_value_ref, 10)] || "";
                    delete it.frame_value_ref;
                }
                if (frameValue) {
                    initialFrames[it.id] = {
                        frame_value: frameValue,
                        frame_has_hash: Boolean(it.frame_has_hash),
                    };
                }
            }
        }

        this.state = proxy({
            doc: payload,
            docIdx: 0,
            values: initialVals,
            frameValues: initialFrames,
            activeItemId: null,
            invalidItemIds: [],
            started: false,
            arrowTop: 190,
            submitting: false,
            sigModalItem: null,
            identifyOpen: false,
            smsOpen: false,
            declineOpen: Boolean(payload.refuse_on_load && payload.is_signable),
            delegateOpen: false,
            thankYou: null,
            refused: null,
            otherDocuments: [],
            bannerMessage: "",
            errorMessage: "",
        });

        onMounted(() => {
            if (navigator.geolocation && this.state.doc.is_signable) {
                navigator.geolocation.getCurrentPosition(
                    (pos) => {
                        rpc(`/sign/save_location/${this.state.doc.request_id}/${this.state.doc.token}`, {
                            latitude: pos.coords.latitude,
                            longitude: pos.coords.longitude,
                        }).catch(() => {});
                    },
                    () => {},
                    { timeout: 3000 }
                );
            }
        });
    }

    get activeDocument() {
        const docs = this.state.doc.documents || [];
        return docs[this.state.docIdx] || null;
    }

    get defaultSignerName() {
        const cs = this.state.doc.current_signer;
        if (cs && cs.name) {
            return cs.name;
        }
        // Check if user already typed into a Name field on the document
        for (const d of this.state.doc.documents || []) {
            for (const it of d.items || []) {
                if ((it.type_name || "").toLowerCase() === "name" && this.state.values[it.id]) {
                    return String(this.state.values[it.id]);
                }
            }
        }
        return "";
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
        const doneRadios = new Set();
        for (const d of this.state.doc.documents || []) {
            for (const it of d.items || []) {
                if (it.item_type === "radio" && it.radio_set_id && this.state.values[it.id]) {
                    doneRadios.add(it.radio_set_id);
                }
            }
        }
        return this.editableRequiredItems.filter((it) => {
            if (it.item_type === "radio" && it.radio_set_id) {
                return !doneRadios.has(it.radio_set_id);
            }
            return !String(this.state.values[it.id] || "").trim();
        });
    }

    get allRequiredFilled() {
        return this.missingRequiredItems.length === 0;
    }

    get guidedLabel() {
        if (!this.state.started) {
            return "CLICK TO START";
        }
        const next = this.missingRequiredItems[0];
        if (!next) {
            return "SEND IT";
        }
        return (next.tip || "NEXT").toUpperCase();
    }

    stepDoc(delta) {
        const maxIdx = (this.state.doc.documents || []).length - 1;
        this.state.docIdx = Math.max(0, Math.min(maxIdx, this.state.docIdx + delta));
    }

    goUrl(url) {
        window.location.href = url;
    }

    onDownload() {
        const kind = this.state.doc.state === "signed" ? "completed" : "origin";
        window.open(
            `/sign/download/${this.state.doc.request_id}/${this.state.doc.token}/${kind}`,
            "_blank"
        );
    }

    onDownloadCertificate() {
        window.open(
            `/sign/download/${this.state.doc.request_id}/${this.state.doc.token}/log`,
            "_blank"
        );
    }

    onValueChange(item, val) {
        this.state.values[item.id] = val;
        this.state.invalidItemIds = this.state.invalidItemIds.filter((id) => id !== item.id);
    }

    openSignatureModal(item) {
        this.state.activeItemId = item.id;
        this.state.sigModalItem = item;
    }

    onAdoptSignature({ signature, frame_value, frame_has_hash, signAll }) {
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
    }

    onGuidedNext() {
        this.state.started = true;
        const missing = this.missingRequiredItems;
        if (!missing.length) {
            this.onClickValidate();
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
            this.state.arrowTop = Math.max(96, Math.min(window.innerHeight - 100, Math.round(r.top)));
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

    onClickValidate() {
        this.state.errorMessage = "";
        const missing = this.missingRequiredItems;
        if (missing.length) {
            this.state.invalidItemIds = missing.map((i) => i.id);
            this.onGuidedNext();
            return;
        }
        if (this.state.doc.is_shared) {
            this.state.identifyOpen = true;
            return;
        }
        if (
            this.state.doc.current_signer &&
            this.state.doc.current_signer.auth_method === "sms"
        ) {
            this.state.smsOpen = true;
            return;
        }
        this._submitSignature(this.state.doc.request_id, this.state.doc.token, null);
    }

    async onIdentifyAndSign({ name, mail }) {
        this.state.identifyOpen = false;
        this.state.submitting = true;
        try {
            const created = await rpc(
                `/sign/send_public/${this.state.doc.request_id}/${this.state.doc.token}`,
                { name, mail }
            );
            this.state.doc.request_id = created.requestID;
            this.state.doc.token = created.requestToken;
            this.state.doc.is_shared = false;
            await this._submitSignature(created.requestID, created.requestToken, null);
        } catch (err) {
            this.state.errorMessage = (err && err.message) || "Unable to register signer identity.";
        } finally {
            this.state.submitting = false;
        }
    }

    async onSendSms(phone) {
        return rpc(
            `/sign/send-sms/${this.state.doc.request_id}/${this.state.doc.token}/${encodeURIComponent(phone)}`
        );
    }

    async onVerifySmsAndSign(code) {
        const res = await this._submitSignature(
            this.state.doc.request_id,
            this.state.doc.token,
            code
        );
        if (res && res.sms_error) {
            return res.error || "Invalid verification code.";
        }
        this.state.smsOpen = false;
        return null;
    }

    async _submitSignature(reqId, token, smsCode) {
        this.state.submitting = true;
        this.state.errorMessage = "";
        try {
            const url = smsCode
                ? `/sign/sign/${reqId}/${token}/${encodeURIComponent(smsCode)}`
                : `/sign/sign/${reqId}/${token}`;
            const res = await rpc(url, {
                signature: this.state.values,
                frame: this.state.frameValues,
            });
            if (!res || !res.success) {
                if (!res || !res.sms_error) {
                    this.state.errorMessage = (res && res.error) || "Unable to complete signing.";
                }
                return res;
            }
            this.state.doc.is_signable = false;
            this.state.doc.state = res.state;
            if (this.state.doc.current_signer) {
                this.state.doc.current_signer.state = "completed";
            }
            this.state.otherDocuments =
                (await rpc("/sign/sign_request_items", { request_id: reqId, token })) || [];
            this.state.thankYou = res;
            return res;
        } finally {
            this.state.submitting = false;
        }
    }

    onCloseThankYou() {
        this.state.thankYou = null;
        if (this.state.doc.portal_back) {
            window.location.href = "/my/signatures";
        }
    }

    async onSubmitDecline({ reason, name, email }) {
        this.state.declineOpen = false;
        const res = await rpc(
            `/sign/refuse/${this.state.doc.request_id}/${this.state.doc.token}`,
            { refusal_reason: reason, name, email }
        );
        if (res && res.success) {
            this.state.doc.is_signable = false;
            this.state.doc.state = "canceled";
            this.state.bannerMessage = "You have declined to sign this document.";
            this.state.refused = { refused: true };
        } else {
            this.state.errorMessage = (res && res.error) || "Unable to decline document.";
        }
    }

    async onSubmitDelegate({ name, email }) {
        const res = await rpc("/sign/delegate_signing/", {
            sign_request_id: this.state.doc.request_id,
            token: this.state.doc.token,
            name,
            email,
        });
        this.state.delegateOpen = false;
        if (res && res.success) {
            this.state.doc.is_signable = false;
            this.state.bannerMessage = `Signing responsibility has been delegated to ${name} (${email}).`;
        } else {
            this.state.errorMessage = (res && res.error) || "Unable to delegate signing.";
        }
    }
}

whenReady(async () => {
    const target = document.getElementById("o_sign_public_root");
    if (target) {
        await mountComponent(PublicSignApp, target, { name: "PublicSignApp" });
    }
});
