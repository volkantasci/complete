/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { CharField, charField, charFieldProps } from "@web/views/fields/char/char_field";
import { formView } from "@web/views/form/form_view";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

// 1. Dynamic Placeholder Char Field for WhatsApp Composer Free-Text Inputs
export class WhatsAppPlaceholderCharField extends CharField {
    static template = "whatsapp.PlaceholderCharField";
    props = useProps({
        ...charFieldProps,
        placeholderField: t.string().optional(""),
    });

    get dynamicPlaceholder() {
        const fname = this.props.placeholderField;
        if (fname && this.props.record?.data?.[fname]) {
            return this.props.record.data[fname];
        }
        return this.props.placeholder || "";
    }
}

export const whatsappPlaceholderCharField = {
    ...charField,
    component: WhatsAppPlaceholderCharField,
    extractProps(fieldInfo, dynamicInfo) {
        const base = charField.extractProps ? charField.extractProps(fieldInfo, dynamicInfo) : {};
        return {
            ...base,
            placeholderField: fieldInfo.options?.placeholder_field || "",
        };
    },
};

registry.category("fields").add("whatsapp_placeholder_char", whatsappPlaceholderCharField);

// 2. WhatsApp Composer Form View alias
registry.category("views").add("whatsapp_composer_form", Object.assign({}, formView));

// 3. Dedicated WhatsApp Chats List View -> Opens Selected Thread in Discuss
export class WhatsAppDiscussListController extends ListController {
    setup() {
        super.setup();
        this.actionService = useService("action");
    }

    async openRecord(record) {
        const channelId = record.resId;
        if (!channelId) {
            return super.openRecord(record);
        }
        await this.actionService.doAction("mail.action_discuss", {
            additionalContext: {
                active_id: `discuss.channel_${channelId}`,
            },
        });
    }
}

export const whatsappDiscussListView = Object.assign({}, listView, {
    Controller: WhatsAppDiscussListController,
});

registry.category("views").add("whatsapp_discuss_channel_list", whatsappDiscussListView);
