// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { CardMany2OneAvatarUserField } from "@mail/views/web/fields/many2one_avatar_user_field/kanban_many2one_avatar_user_field";
import {
    buildM2OFieldDescription,
    extractM2OFieldProps,
    many2OneFieldProps,
} from "@web/views/fields/many2one/many2one_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { user } from "@web/core/user";

export class AvatarClickableImage extends Component {
    static template = "hr_referral.AvatarClickable" + "Image";
    props = useProps({ ...standardFieldProps });

    setup() {
        this.action = useService("action");
    }

    get imageSrc() {
        const { record, name } = this.props;
        if (!record.data[name]) {
            return "";
        }
        return `/web/image/${record.resModel}/${record.resId}/${name}`;
    }

    openAvatarPicker() {
        const { record } = this.props;
        if (!record.resId) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.client",
            tag: "hr_referral_welcome",
            params: { choose_avatar: true, applicant_id: record.resId },
        });
    }
}

export const avatarClickableImage =
    {
        displayName: _t("Clickable Avatar"),
        supportedTypes: ["binary"], component: AvatarClickableImage,
    };

registry
    .category("fields")
    .add("avatarClickableImage", avatarClickableImage);

export class CopyClipboardReferralButton extends Component {
    static template = "hr_referral.CopyClipboardReferralButton";
    props = useProps({ ...standardFieldProps });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
    }

    async copyReferralLink() {
        const jobId = this.props.record.resId;
        if (!jobId) {
            return;
        }
        const url = await this.orm.call("hr.job", "get_referral_link", [[jobId], "direct"]);
        if (!url) {
            return;
        }
        try {
            if (!navigator.clipboard || !navigator.clipboard.writeText) {
                throw new Error("Clipboard unavailable");
            }
            await navigator.clipboard.writeText(url);
            this.notification.add(_t("Referral link copied to the clipboard."), {
                type: "success",
            });
        } catch {
            this.notification.add(
                _t("Could not copy automatically. Copy this link manually: %s", url),
                { type: "danger", sticky: true }
            );
        }
    }
}

export const copyClipboardReferralButton =
    {
        displayName: _t("Copy Referral Link"),
        supportedTypes: ["char"],
        component: CopyClipboardReferralButton,
        relatedFields: [{ name: "direct_clicks", type: "integer" }],
    };

registry
    .category("fields")
    .add("CopyClipboardReferralButton", copyClipboardReferralButton);

export class ReferralCardMany2OneAvatarUserField extends CardMany2OneAvatarUserField {
    props = useProps({
        ...many2OneFieldProps,
        displayAvatarName: t.boolean().optional(),
    });
}

const referralCardDescription = buildM2OFieldDescription(ReferralCardMany2OneAvatarUserField);

const referralCardAvatarField = {
    ...referralCardDescription,
    additionalClasses: ["o_field_many2one_avatar", "o_hr_referral_recruiter_avatar"],
    relatedFields: user.isInternalUser ? [{ name: "write_date", type: "datetime" }] : [],
    extractProps(staticInfo, dynamicInfo) {
        return {
            ...extractM2OFieldProps(staticInfo, dynamicInfo),
            displayAvatarName: staticInfo.options.display_avatar_name || false,
            readonly: dynamicInfo.readonly,
        };
    },
};

registry.category("fields").add("card.referral_many2one_avatar_user", referralCardAvatarField);
