// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";
import { NameAndSignature } from "@web/core/signature/name_and_signature";

export class SignNameAndSignature extends NameAndSignature {
    static template = "sign.NameAndSignature";
}

export class AdoptSignatureModal extends Component {
    static template = "sign.AdoptSignatureModal";
    static components = { SignNameAndSignature };

    props = useProps({
        defaultName: t.string().optional(),
        signatureType: t.string().optional(),
        frameHash: t.string().optional(),
        onAdopt: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.signature = proxy({
            name: this.props.defaultName || "",
            isSignatureEmpty: false,
            useFrame: true,
            shortHash: this.shortHash,
        });
        this.state = proxy({
            error: "",
        });
    }

    get modalTitle() {
        return this.props.signatureType === "initial"
            ? "Adopt Your Initials"
            : "Adopt Your Signature";
    }

    get shortHash() {
        const h = this.props.frameHash || "";
        return h ? `${h.slice(0, 10)}...` : "";
    }

    _buildFramedDataUrl(rawDataUrl) {
        if (!this.signature.useFrame) {
            return Promise.resolve("");
        }
        return new Promise((resolve) => {
            const img = new Image();
            img.onload = () => {
                const w = Math.max(360, img.width + 60);
                const h = Math.max(130, img.height + 44);
                const canvas = document.createElement("canvas");
                canvas.width = w;
                canvas.height = h;
                const ctx = canvas.getContext("2d");
                if (!ctx) {
                    resolve(rawDataUrl);
                    return;
                }
                ctx.strokeStyle = "#17a2b8";
                ctx.lineWidth = 3;
                ctx.beginPath();
                ctx.moveTo(46, 14);
                ctx.lineTo(14, 14);
                ctx.lineTo(14, h - 14);
                ctx.lineTo(46, h - 14);
                ctx.stroke();

                ctx.fillStyle = "#17a2b8";
                ctx.font = "600 13px sans-serif";
                ctx.fillText("Signed with Complete Sign", 54, 20);
                if (this.shortHash) {
                    ctx.font = "12px monospace";
                    ctx.fillText(this.shortHash, 54, h - 8);
                }
                ctx.drawImage(img, 30, 22, w - 60, h - 44);
                resolve(canvas.toDataURL("image/png"));
            };
            img.onerror = () => resolve(rawDataUrl);
            img.src = rawDataUrl;
        });
    }

    async onConfirm(signAll) {
        if (this.signature.isSignatureEmpty || !this.signature.getSignatureImage) {
            this.state.error = "Please enter or draw your signature before continuing.";
            return;
        }
        const rawImg = this.signature.getSignatureImage();
        if (!rawImg) {
            this.state.error = "Please enter or draw your signature before continuing.";
            return;
        }
        const frameImg = await this._buildFramedDataUrl(rawImg);
        this.props.onAdopt({
            signature: rawImg,
            frame_value: frameImg,
            frame_has_hash: !!this.signature.useFrame,
            signAll: Boolean(signAll),
        });
    }
}

export const thankYouDialogProps = {
    completed: t.boolean().optional(),
    downloadUrl: t.string().optional(),
    certificateUrl: t.string().optional(),
    otherDocuments: t.array().optional(),
    closeValues: t.object().optional(),
    onClose: t.function(),
};

export class ThankYouModal extends Component {
    static template = "sign.ThankYouModal";

    props = useProps(thankYouDialogProps);

    onCloseAction() {
        const url = this.props.closeValues && this.props.closeValues.url;
        if (url && /^https?:\/\//i.test(url)) {
            window.location.href = url;
            return;
        }
        this.props.onClose();
    }
}

export class RefusedModal extends ThankYouModal {
    static template = "sign.RefusedModal";

    props = useProps({
        ...thankYouDialogProps,
        refused: t.boolean().optional(true),
    });
}

export class DeclineModal extends Component {
    static template = "sign.DeclineModal";

    props = useProps({
        isShared: t.boolean().optional(),
        onSubmit: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.state = proxy({ name: "", email: "", reason: "", error: "" });
    }

    onSubmit() {
        if (!this.state.reason.trim()) {
            this.state.error = "Please provide a reason for declining.";
            return;
        }
        if (this.props.isShared && (!this.state.email.trim() || !this.state.email.includes("@"))) {
            this.state.error = "Please enter a valid email address.";
            return;
        }
        this.props.onSubmit({
            reason: this.state.reason.trim(),
            name: this.state.name.trim(),
            email: this.state.email.trim(),
        });
    }
}

export class DelegateModal extends Component {
    static template = "sign.DelegateModal";

    props = useProps({
        onSubmit: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.state = proxy({ name: "", email: "", error: "" });
    }

    onSubmit() {
        if (!this.state.name.trim() || !this.state.email.includes("@")) {
            this.state.error = "Enter both a name and valid email address for the delegate.";
            return;
        }
        this.props.onSubmit({
            name: this.state.name.trim(),
            email: this.state.email.trim(),
        });
    }
}

export class PublicIdentifyModal extends Component {
    static template = "sign.PublicIdentifyModal";

    props = useProps({
        onSubmit: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.state = proxy({ name: "", mail: "", error: "" });
    }

    onSubmit() {
        if (!this.state.name.trim() || !this.state.mail.includes("@")) {
            this.state.error = "Please enter your full name and a valid email address.";
            return;
        }
        this.props.onSubmit({
            name: this.state.name.trim(),
            mail: this.state.mail.trim(),
        });
    }
}

export class SmsVerifyModal extends Component {
    static template = "sign.SmsVerifyModal";

    props = useProps({
        defaultPhone: t.string().optional(),
        onSendSms: t.function(),
        onVerify: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.state = proxy({
            phone: this.props.defaultPhone || "",
            code: "",
            sent: false,
            error: "",
        });
    }

    async onSendCode() {
        if (!this.state.phone.trim()) {
            this.state.error = "Enter a phone number first.";
            return;
        }
        this.state.error = "";
        const ok = await this.props.onSendSms(this.state.phone.trim());
        if (ok) {
            this.state.sent = true;
        } else {
            this.state.error = "Unable to send verification code.";
        }
    }

    async onVerify() {
        if (!this.state.code.trim()) {
            this.state.error = "Enter the 6-digit verification code.";
            return;
        }
        this.state.error = "";
        const err = await this.props.onVerify(this.state.code.trim());
        if (err) {
            this.state.error = err;
        }
    }
}
