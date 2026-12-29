/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Composer } from "@mail/core/common/composer";
import { registerComposerAction } from "@mail/core/common/composer_actions";
import { Message } from "@mail/core/common/message_model";
import { ThreadIcon } from "@mail/core/common/thread_icon";
import { Thread } from "@mail/core/common/thread_model";
import {
    MENU_TABS,
    MessagingMenu,
} from "@mail/core/public_web/messaging_menu/messaging_menu_model";
import "@mail/discuss/core/public_web/messaging_menu_model_patch";
import { MEMBER_CATEGORIES } from "@mail/discuss/core/common/channel_member_list";
import { DiscussChannel } from "@mail/discuss/core/common/discuss_channel_model";
import { fields } from "@mail/model/export";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";

MENU_TABS.WHATSAPP = "whatsapp";

function isWhatsAppChannelRecord(channel) {
    return Boolean(channel && channel.channel_type === "whatsapp");
}

function isWhatsAppChannelRevivable(channel) {
    return (
        isWhatsAppChannelRecord(channel) &&
        !channel.whatsapp_channel_active &&
        !channel.whatsapp_channel_blocked
    );
}

// 1. Add Dedicated "WhatsApp" Rail Tab in Discuss & Messaging Menu
patch(MessagingMenu.prototype, {
    setup() {
        super.setup(...arguments);
        const buildWhatsAppTab = () => {
            if (user.isInternalUser && !user.isRegularUser) {
                return undefined;
            }
            return {
                id: MENU_TABS.WHATSAPP,
                icon: "oi_whatsapp",
                activeIcon: "oi_whatsapp",
                label: _t("WhatsApp"),
                sequence: 85,
                emptyState: {
                    title: _t("No WhatsApp Conversations"),
                    subtitle: _t(
                        "Inbound customer replies and active WhatsApp conversations appear here."
                    ),
                },
                filters: [
                    {
                        id: "whatsapp_unread",
                        text: _t("Unread"),
                        includesChannel: (ch) => Boolean(ch.isUnread),
                    },
                ],
                includesChannel: (ch) =>
                    isWhatsAppChannelRecord(ch) &&
                    Boolean(ch.self_member_id?.is_pinned || ch.isLocallyPinned),
                recordType: "discuss.channel",
            };
        };
        this.whatsappTab = fields.One("MessagingMenuTab", {
            compute: buildWhatsAppTab,
            eager: true,
        });
    },
    /** @override */
    get allTabChannelTypes() {
        if (!this.whatsappTab) {
            return super.allTabChannelTypes;
        }
        return [
            ...super.allTabChannelTypes,
            {
                id: "whatsapp",
                label: _t("WhatsApp"),
                icon: "oi_whatsapp",
            },
        ];
    },
});

function excludeWhatsAppContactMember(channel, members) {
    if (!isWhatsAppChannelRecord(channel) || !channel.whatsapp_partner_id) {
        return members;
    }
    const contactPartnerId = channel.whatsapp_partner_id.id;
    return members.filter((m) => !m.partner_id || m.partner_id.id !== contactPartnerId);
}

// 2. DiscussChannel WhatsApp Fields, Member List, Avatar & Badge Support
patch(DiscussChannel.prototype, {
    setup() {
        super.setup(...arguments);
        Object.assign(this, {
            whatsapp_number: undefined,
            whatsapp_channel_valid_until: fields.Datetime(),
            whatsapp_channel_active: false,
            whatsapp_channel_blocked: false,
            wa_account_name: "",
            whatsapp_partner_id: fields.One("res.partner"),
        });
    },
    get allowedToLeaveChannelTypes() {
        return super.allowedToLeaveChannelTypes.concat(["whatsapp"]);
    },
    get chatChannelTypes() {
        return super.chatChannelTypes.concat(["whatsapp"]);
    },
    get memberListTypes() {
        return super.memberListTypes.concat(["whatsapp"]);
    },
    showThreadIcon(opts) {
        if (isWhatsAppChannelRecord(this)) {
            return true;
        }
        return super.showThreadIcon(opts);
    },
    get avatarUrl() {
        if (isWhatsAppChannelRecord(this) && this.whatsapp_partner_id) {
            return this.whatsapp_partner_id.avatarUrl;
        }
        return super.avatarUrl;
    },
});

// 2b. Thread Preview Message: Include whatsapp_message so sidebar rows show excerpt & time
patch(Thread.prototype, {
    get newestPersistentCommentOfAllMessages() {
        return this.newestPersistentAllMessages.find(
            (msg) => msg.message_type === "comment" || msg.message_type === "whatsapp_message"
        );
    },
});

// 3. Message Model: WhatsApp Delivery Status & Mint-Green Outbound Bubble
const WA_STATUS_LABELS = {
    outgoing: _t("WhatsApp: In Queue"),
    sent: _t("WhatsApp: Sent"),
    delivered: _t("WhatsApp: Delivered"),
    read: _t("WhatsApp: Read"),
    replied: _t("WhatsApp: Replied"),
    received: _t("WhatsApp: Received"),
    error: _t("WhatsApp: Failed"),
    bounced: _t("WhatsApp: Bounced"),
    cancel: _t("WhatsApp: Cancelled"),
};

patch(Message.prototype, {
    setup() {
        super.setup(...arguments);
        this.whatsappStatus = undefined;
    },
    get whatsappStatusClass() {
        const st = this.whatsappStatus;
        if (!st) {
            return "";
        }
        if (st === "outgoing") {
            return "text-warning";
        }
        if (["error", "bounced", "cancel"].includes(st)) {
            return "text-danger";
        }
        return "text-success";
    },
    get whatsappStatusTitle() {
        return WA_STATUS_LABELS[this.whatsappStatus] || _t("WhatsApp Message");
    },
    get bubbleColor() {
        if (this.message_type === "whatsapp_message") {
            if (this.thread?.channel?.channel_type === "whatsapp") {
                return this.isSelfAuthored ? "green" : "blue";
            }
            return "green";
        }
        return super.bubbleColor;
    },
});

// 4. ThreadIcon: Green WhatsApp Indicator Badge
patch(ThreadIcon.prototype, {
    get defaultChatIcon() {
        if (this.channel?.channel_type === "whatsapp") {
            return {
                icon: "oi_whatsapp",
                class: "text-success o_whatsapp_thread_badge",
                title: _t("WhatsApp"),
            };
        }
        return super.defaultChatIcon;
    },
});

// 5. Right-hand MEMBERS Panel: Separate "WHATSAPP USER" Section without duplicating contact
for (const cat of MEMBER_CATEGORIES) {
    const baseGetMembers = cat.getMembers;
    cat.getMembers = (channel) => excludeWhatsAppContactMember(channel, baseGetMembers(channel));
}
MEMBER_CATEGORIES.push({
    sequence: 40,
    showCount: false,
    label: _t("WhatsApp User"),
    getMembers: (channel) => {
        if (!isWhatsAppChannelRecord(channel) || !channel.whatsapp_partner_id) {
            return [];
        }
        return channel.channel_member_ids.filter(
            (m) => m.partner_id && m.partner_id.id === channel.whatsapp_partner_id.id
        );
    },
});

// 6. Composer: 24h Window Lock, Single Attachment Guard, Custom Placeholder
patch(Composer.prototype, {
    get isWhatsAppChannel() {
        return this.thread?.channel?.channel_type === "whatsapp";
    },
    get isWhatsAppComposerLocked() {
        if (!this.isWhatsAppChannel) {
            return false;
        }
        const ch = this.thread.channel;
        return Boolean(ch.whatsapp_channel_blocked || !ch.whatsapp_channel_active);
    },
    get isMultiUpload() {
        if (this.isWhatsAppChannel) {
            return false;
        }
        return super.isMultiUpload;
    },
    get areAllActionsDisabled() {
        return this.isWhatsAppComposerLocked ? true : super.areAllActionsDisabled;
    },
    get isSendButtonDisabled() {
        return this.isWhatsAppComposerLocked ? true : super.isSendButtonDisabled;
    },
    get placeholder() {
        if (this.isWhatsAppChannel) {
            if (this.isWhatsAppComposerLocked) {
                return _t("Conversation closed.");
            }
            const accountLabel = this.thread.channel.wa_account_name;
            if (accountLabel) {
                return _t("Answer as %(account)s", { account: accountLabel });
            }
        }
        return super.placeholder;
    },
});

function launchWhatsAppWizardModal(store, modalTitle, modelName, contextMap) {
    store.env.services.action.doAction({
        type: "ir.actions.act_window",
        name: modalTitle,
        res_model: modelName,
        views: [[false, "form"]],
        target: "new",
        context: contextMap,
    });
}

// 7. Composer Quick Actions: Send Interactive Message (tune) & Revive Conversation
const INTERACTIVE_ACTION_LABEL = _t("Send Interactive Message");
const REVIVE_ACTION_LABEL = _t("Revive WhatsApp Conversation");

registerComposerAction("send-whatsapp-interactive", {
    condition: ({ composer }) => isWhatsAppChannelRecord(composer.targetThread?.channel),
    disabledCondition: ({ owner }) => Boolean(owner.areAllActionsDisabled),
    icon: "tune",
    name: INTERACTIVE_ACTION_LABEL,
    sequenceQuick: 15,
    onSelected: ({ composer, store }) => {
        const channel = composer.targetThread?.channel;
        if (!channel) {
            return;
        }
        launchWhatsAppWizardModal(store, INTERACTIVE_ACTION_LABEL, "whatsapp.interactive.composer", {
            default_discuss_channel_id: channel.id,
        });
    },
});

registerComposerAction("revive-whatsapp-conversation", {
    condition: ({ composer }) => isWhatsAppChannelRevivable(composer.targetThread?.channel),
    disabledCondition: () => false,
    btnClass: "text-success",
    icon: "oi_whatsapp",
    name: REVIVE_ACTION_LABEL,
    sequenceQuick: 12,
    onSelected: ({ composer, store }) => {
        const channel = composer.targetThread?.channel;
        if (!channel) {
            return;
        }
        const phonePrefill = channel.whatsapp_number ? `+${channel.whatsapp_number}` : "";
        launchWhatsAppWizardModal(store, REVIVE_ACTION_LABEL, "whatsapp.composer", {
            active_model: "discuss.channel",
            active_id: channel.id,
            active_ids: [channel.id],
            default_phone: phonePrefill,
        });
    },
});
