// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { redirect } from "@web/core/utils/urls";

function blankHolder() {
    const today = new Date().toISOString().split("T")[0];
    return {
        id: false,
        holderId: false,
        name: "",
        email: "",
        phone: "",
        controlMethod: "co_1",
        ownership: 0,
        votingRights: 0,
        startDate: today,
        endDate: "",
        authRepRole: "",
        expirationDate: "",
        birthDate: "",
        birthPlace: "",
        nationalIdentifier: "",
        pep: false,
        attachments: [],
    };
}

class HolderEditDialog extends Component {
    static template = "equity." + "HolderEditDialog";
    props = useProps({
        holder: t.any().optional(),
        controlMethods: t.any().optional(),
        authRepRoles: t.any().optional(),
        onSave: t.any().optional(),
        onCancel: t.any().optional(),
    });

    setup() {
        const source = this.props.holder || blankHolder();
        this.state = proxy({
            draft: {
                ...source,
                attachments: [...(source.attachments || [])],
            },
            error: "",
        });
    }

    get showsPercentages() {
        return this.state.draft.controlMethod === "co_1";
    }

    get showsAuthRepRole() {
        return (
            this.state.draft.controlMethod === "co_3" ||
            this.state.draft.controlMethod === "ngo_2"
        );
    }

    async onFilesSelected(ev) {
        const files = Array.from(ev.target.files || []);
        for (const file of files) {
            const dataUrl = await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result);
                reader.onerror = () => reject(reader.error);
                reader.readAsDataURL(file);
            });
            const datas = String(dataUrl).split(",")[1] || "";
            this.state.draft.attachments.push({
                name: file.name,
                mimetype: file.type || "application/octet-stream",
                datas,
                isNew: true,
            });
        }
        ev.target.value = "";
    }

    removeAttachment(index) {
        this.state.draft.attachments.splice(index, 1);
    }

    buildHolder() {
        const draft = this.state.draft;
        return {
            id: draft.id || false,
            holderId: draft.holderId || false,
            name: (draft.name || "").trim(),
            email: draft.email || "",
            phone: draft.phone || "",
            controlMethod: draft.controlMethod || "co_1",
            ownership: Number(draft.ownership || 0),
            votingRights: Number(draft.votingRights || 0),
            startDate: draft.startDate || "",
            endDate: draft.endDate || "",
            authRepRole: draft.authRepRole || "",
            expirationDate: draft.expirationDate || "",
            birthDate: draft.birthDate || "",
            birthPlace: draft.birthPlace || "",
            nationalIdentifier: draft.nationalIdentifier || "",
            pep: Boolean(draft.pep),
            attachments: [...(draft.attachments || [])],
        };
    }

    save() {
        if (!this.state.draft.name && !this.state.draft.holderId) {
            this.state.error = "Enter the name of the beneficial owner.";
            return;
        }
        this.props.onSave?.(this.buildHolder());
    }

    cancel() {
        this.props.onCancel?.();
    }
}

class HolderEndDialog extends Component {
    static template = "equity." + "HolderEndDialog";
    props = useProps({
        holder: t.any().optional(),
        onConfirm: t.any().optional(),
        onCancel: t.any().optional(),
    });

    setup() {
        this.state = proxy({
            date: this.props.holder?.endDate || new Date().toISOString().slice(0, 10),
            error: "",
        });
    }

    confirm() {
        if (!this.state.date) {
            this.state.error = "Choose an end date.";
            return;
        }
        this.props.onConfirm?.(this.state.date);
    }

    cancel() {
        this.props.onCancel?.();
    }
}

class UboForm extends Component {
    static template = "equity." + "UboForm";
    static components = { HolderEditDialog, HolderEndDialog };

    props = useProps({
        partnerId: t.any().optional(),
        accessToken: t.string().optional(),
        company: t.any().optional(),
        holders: t.any().optional(),
        controlMethods: t.any().optional(),
        authRepRoles: t.any().optional(),
        submitUrl: t.string().optional(),
    });

    setup() {
        this.nextKey = 1;
        const holders = (this.props.holders || []).map((holder, index) => ({
            ...holder,
            _key: holder.id ? "h" + holder.id : "new" + index,
        }));
        this.state = proxy({
            holders,
            representativeName: "",
            representativePosition: "",
            editing: null,
            editingIndex: -1,
            ending: null,
            submitting: false,
            error: "",
            message: "",
        });
    }

    controlMethodLabel(value) {
        const entry = (this.props.controlMethods || []).find((item) => item.value === value);
        return entry ? entry.label : value || "";
    }

    roleLabel(value) {
        const entry = (this.props.authRepRoles || []).find((item) => item.value === value);
        return entry ? entry.label : value || "";
    }

    formatDate(value) {
        return value || "-";
    }

    addHolder() {
        this.state.editing = blankHolder();
        this.state.editingIndex = -1;
    }

    editHolder(holder, index) {
        this.state.editing = {
            ...holder,
            attachments: [...(holder.attachments || [])],
        };
        this.state.editingIndex = index;
    }

    cancelEdit() {
        this.state.editing = null;
        this.state.editingIndex = -1;
    }

    saveHolder(holder) {
        if (this.state.editingIndex >= 0) {
            const existing = this.state.holders[this.state.editingIndex];
            holder._key = existing._key;
            this.state.holders[this.state.editingIndex] = holder;
        } else {
            holder._key = "new" + this.nextKey++;
            this.state.holders.push(holder);
        }
        this.state.editing = null;
        this.state.editingIndex = -1;
    }

    startEndHolder(holder, index) {
        this.state.ending = { holder, index };
    }

    cancelEnd() {
        this.state.ending = null;
    }

    confirmEnd(date) {
        if (this.state.ending) {
            const { index } = this.state.ending;
            this.state.holders[index].endDate = date;
        }
        this.state.ending = null;
    }

    setSubmitting(value) {
        this.state.submitting = Boolean(value);
    }

    async submit() {
        this.setSubmitting(true);
        this.state.error = "";
        this.state.message = "";
        try {
            const holdersPayload = this.state.holders.map((holder) => {
                const { _key, ...payload } = holder;
                return payload;
            });
            const response = await rpc(this.props.submitUrl || "/my/ubo/submit/data", {
                partner_id: this.props.partnerId,
                access_token: this.props.accessToken,
                data: {
                    representative_name: (this.state.representativeName || "").trim(),
                    representative_position: (this.state.representativePosition || "").trim(),
                    holders: holdersPayload,
                },
            });
            if (response && response.error) {
                this.state.error = String(response.error.message || response.error);
            } else if (response && response.redirect_url) {
                redirect(response.redirect_url);
            } else {
                this.state.message = "The beneficial ownership form was submitted.";
            }
        } catch (error) {
            this.state.error = String(error?.data?.message || error?.message || error);
        } finally {
            this.setSubmitting(false);
        }
    }
}

export { HolderEditDialog, HolderEndDialog, UboForm };

const uboComponentRegistry = registry.category("public_components");
uboComponentRegistry.add("equity.UboForm", UboForm);
