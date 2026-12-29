/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, onMounted, onPatched, proxy, signal, t, useProps } from "@odoo/owl";
import { NavigableList } from "@mail/core/common/navigable_list";
import { EmojisTextField, emojisTextField } from "@mail/views/web/fields/emojis_text_field/emojis_text_field";
import { HtmlField, htmlField } from "@html_editor/fields/html_field";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import {
    Many2ManyCheckboxesField,
    many2ManyCheckboxesField,
} from "@web/views/fields/many2many_checkboxes/many2many_checkboxes_field";
import { textFieldProps } from "@web/views/fields/text/text_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

import { MediaCarouselDialog } from "../dialogs/media_carousel_dialog";
import { formatSocialPostText, formatSocialPreviewElement } from "../social_formatter";

// -----------------------------------------------------------------------------
// 1. Social Account Many2Many Checkboxes (with 14x14 network icons)
// -----------------------------------------------------------------------------

export class SocialAccountMany2ManyField extends Many2ManyCheckboxesField {
    static template = "social.SocialAccountMany2ManyField";

    get webNameSearchSpecification() {
        return {
            display_name: {},
            name: {},
            media_id: { fields: { id: {}, name: {} } },
        };
    }

    getMediaId(item) {
        if (!item?.media_id) {
            return 0;
        }
        return typeof item.media_id === "object" ? item.media_id.id : item.media_id;
    }

    getAccountLabel(item) {
        return item.name || item.display_name || "";
    }
}

export const socialAccountMany2ManyField = {
    ...many2ManyCheckboxesField,
    component: SocialAccountMany2ManyField,
};

registry.category("fields").add("social_account_many2many_field", socialAccountMany2ManyField);

// -----------------------------------------------------------------------------
// 2. Social Post Split Per Media ("Show all options" button)
// -----------------------------------------------------------------------------

export class SocialPostSplitPerMediaField extends Component {
    static template = "social.SocialPostSplitPerMediaField";
    props = useProps({
        ...standardFieldProps,
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ busy: false });
    }

    get isVisible() {
        if (this.props.readonly) {
            return false;
        }
        return !this.props.record.data[this.props.name];
    }

    async onSplitPerMedia() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const record = this.props.record;
            const unifiedMessage = record.data.message || "";
            const unifiedFirstComment = record.data.first_comment || "";
            const unifiedScheduled = record.data.scheduled_date || false;
            const sourceImageIds = record.data.image_ids?.currentIds || [];

            const updates = {
                is_split_per_media: true,
            };
            const mediaKeys = [
                "sandbox_community",
                "sandbox_microblog",
                "sandbox_network",
                "sandbox_gallery",
            ];
            for (const key of mediaKeys) {
                const msgField = `${key}_message`;
                const commentField = `${key}_first_comment`;
                const schedField = `${key}_scheduled_date`;
                if (msgField in record.fields && !record.data[msgField] && unifiedMessage) {
                    updates[msgField] = unifiedMessage;
                }
                if (
                    commentField in record.fields &&
                    !record.data[commentField] &&
                    unifiedFirstComment
                ) {
                    updates[commentField] = unifiedFirstComment;
                }
                if (schedField in record.fields && !record.data[schedField] && unifiedScheduled) {
                    updates[schedField] = unifiedScheduled;
                }
            }

            if (sourceImageIds.length > 0) {
                for (const key of mediaKeys) {
                    const imgField = `${key}_image_ids`;
                    if (
                        imgField in record.fields &&
                        !(record.data[imgField]?.currentIds || []).length
                    ) {
                        const copiedIds = await this.orm.call(
                            "social.post.template",
                            "action_copy_images",
                            [sourceImageIds]
                        );
                        if (copiedIds?.length) {
                            await record.data[imgField].addAndRemove({ add: copiedIds });
                        }
                    }
                }
            }

            await record.update(updates);
        } finally {
            this.state.busy = false;
        }
    }
}

export const socialPostSplitPerMediaField = {
    component: SocialPostSplitPerMediaField,
    supportedTypes: ["boolean"],
};

registry.category("fields").add("social_post_split_per_media", socialPostSplitPerMediaField);

// -----------------------------------------------------------------------------
// 3. Social Post Message Field (remaining-char counters + Emoji + @ mention)
// -----------------------------------------------------------------------------

export class CompletePostMessageField extends EmojisTextField {
    static template = "social.CompletePostMessageField";
    static components = Object.assign({}, EmojisTextField.components, {
        NavigableList,
    });

    props = useProps({
        ...textFieldProps,
        mediaType: t.string().optional(""),
    });

    mentionAnchorRef = signal.ref();

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.mentionState = proxy({
            showUnifiedSplitHint: false,
            suggestions: [],
            loading: false,
            mentionStart: -1,
            mentionQuery: "",
            liveText: null,
        });
        this.debouncedSearchMentions = debounce(this._searchMentions.bind(this), 220);
    }

    get isSplitMode() {
        return !!this.props.record.data.is_split_per_media || !!this.props.mediaType;
    }

    get currentText() {
        if (this.mentionState.liveText !== null) {
            return this.mentionState.liveText;
        }
        return this.props.record.data[this.props.name] || "";
    }

    get remainingCounters() {
        const rawLimits = this.props.record.data.max_post_length_per_media || [];
        const list = Array.isArray(rawLimits) ? rawLimits : [];
        const filtered = this.props.mediaType
            ? list.filter((item) => item.mediaType === this.props.mediaType)
            : list;
        const currentLen = this.currentText.length;
        return filtered.map((item) => ({
            ...item,
            remaining: item.maxPostLength - currentLen,
            isOverLimit: item.maxPostLength - currentLen < 0,
        }));
    }

    get mentionNavOptions() {
        return this.mentionState.suggestions.map((item) => ({
            label: `${item.name} (${item.handle})`,
            handle: item.handle,
            payload: item,
        }));
    }

    onMessageInput(ev) {
        const value = ev.target.value || "";
        this.mentionState.liveText = value;
        const caret = ev.target.selectionStart ?? value.length;
        const beforeCaret = value.slice(0, caret);
        const match = beforeCaret.match(/(^|\s)@([A-Za-z0-9_.-]*)$/);
        if (!match) {
            this.closeMentionOverlay();
            return;
        }
        const query = match[2] || "";
        const atPos = caret - query.length - 1;
        this.mentionState.mentionStart = atPos;
        this.mentionState.mentionQuery = query;

        if (!this.isSplitMode) {
            this.mentionState.showUnifiedSplitHint = true;
            this.mentionState.suggestions = [];
            return;
        }
        this.mentionState.showUnifiedSplitHint = false;
        if (query.length >= 2) {
            this.debouncedSearchMentions(query);
        } else {
            this.mentionState.suggestions = [];
        }
    }

    async _searchMentions(query) {
        this.mentionState.loading = true;
        try {
            const accountList = this.props.record.data.account_ids;
            const selectedAccountIds = accountList?.currentIds || [];
            const results = await this.orm.call(
                "social.account",
                "search_mention_suggestions",
                [query, this.props.mediaType || null],
                { context: { selected_social_account_ids: selectedAccountIds } }
            );
            this.mentionState.suggestions = results || [];
        } finally {
            this.mentionState.loading = false;
        }
    }

    onClickMentionButton() {
        const el = this.textareaRef?.() || this.textareaRef?.el;
        if (!el) {
            return;
        }
        const value = el.value || "";
        const pos = el.selectionStart ?? value.length;
        const prefix = pos > 0 && !/\s/.test(value[pos - 1]) ? " @" : "@";
        const next = value.slice(0, pos) + prefix + value.slice(pos);
        el.value = next;
        const newPos = pos + prefix.length;
        el.focus();
        el.setSelectionRange(newPos, newPos);
        this.props.record.update({ [this.props.name]: next });
        this.onMessageInput({ target: el });
    }

    onSelectMention(_ev, option) {
        const el = this.textareaRef?.() || this.textareaRef?.el;
        if (!el || !option?.handle) {
            this.closeMentionOverlay();
            return;
        }
        const value = el.value || "";
        const start = this.mentionState.mentionStart >= 0 ? this.mentionState.mentionStart : value.length;
        const end = start + 1 + (this.mentionState.mentionQuery || "").length;
        const replacement = `${option.handle} `;
        const next = value.slice(0, start) + replacement + value.slice(end);
        el.value = next;
        const caret = start + replacement.length;
        el.focus();
        el.setSelectionRange(caret, caret);
        this.props.record.update({ [this.props.name]: next });
        this.closeMentionOverlay();
    }

    async onSplitForMentions() {
        this.closeMentionOverlay();
        await this.props.record.update({ is_split_per_media: true });
    }

    closeMentionOverlay() {
        this.mentionState.showUnifiedSplitHint = false;
        this.mentionState.suggestions = [];
        this.mentionState.mentionStart = -1;
        this.mentionState.mentionQuery = "";
    }
}

export const completePostMessageFieldDef = Object.assign({}, emojisTextField, {
    component: CompletePostMessageField,
    extractProps(fieldInfo, dynamicInfo) {
        const baseProps = emojisTextField.extractProps
            ? emojisTextField.extractProps(fieldInfo, dynamicInfo)
            : {};
        return {
            ...baseProps,
            mediaType: fieldInfo.options?.media_type || "",
        };
    },
});

registry.category("fields").add("social_post_message_field", completePostMessageFieldDef);

// -----------------------------------------------------------------------------
// 4. Social Post Preview (extends html_editor HtmlField, formats preview copy)
// -----------------------------------------------------------------------------

export class SocialPostPreviewField extends HtmlField {
    setup() {
        super.setup();
        this.previewWrapperRef = signal.ref();
        onMounted(() => this._applyPreviewFormatting());
        onPatched(() => this._applyPreviewFormatting());
    }

    _applyPreviewFormatting() {
        const root = this.previewWrapperRef?.() || document;
        formatSocialPreviewElement(root);
    }
}

export const socialPostPreviewField = {
    ...htmlField,
    component: SocialPostPreviewField,
};

registry.category("fields").add("social_post_preview", socialPostPreviewField);

// -----------------------------------------------------------------------------
// 5. Social Post Formatter (read-only formatted text field)
// -----------------------------------------------------------------------------

export class SocialPostFormatterField extends Component {
    static template = "social.SocialPostFormatterField";
    props = useProps({
        ...standardFieldProps,
    });

    get formattedValue() {
        return formatSocialPostText(this.props.record.data[this.props.name] || "");
    }
}

export const socialPostFormatterField = {
    component: SocialPostFormatterField,
    supportedTypes: ["char", "text"],
};

registry.category("fields").add("social_post_formatter", socialPostFormatterField);

// -----------------------------------------------------------------------------
// 6. Social Many2Many Images (compact 1 or 2+ image strip on Live Post cards)
// -----------------------------------------------------------------------------

export class SocialMany2ManyImagesField extends Component {
    static template = "social.SocialMany2ManyImagesField";
    props = useProps({
        ...standardFieldProps,
    });

    setup() {
        this.dialog = useService("dialog");
    }

    get imageUrls() {
        const list = this.props.record.data[this.props.name];
        const ids = list?.currentIds || [];
        if (ids.length) {
            return ids.map((id) => `/web/image/social.post.image/${id}/raw`);
        }
        const rawJson = this.props.record.data.image_urls;
        if (rawJson && rawJson !== "[]") {
            try {
                const parsed = JSON.parse(rawJson);
                if (Array.isArray(parsed)) {
                    return parsed;
                }
            } catch {
                // ignore malformed JSON
            }
        }
        return [];
    }

    get visibleUrls() {
        return this.imageUrls.slice(0, 2);
    }

    get overflowCount() {
        return Math.max(0, this.imageUrls.length - 2);
    }

    onOpenLightbox(ev, index) {
        ev.stopPropagation();
        ev.preventDefault();
        const items = this.imageUrls.map((url) => ({
            contentType: "image",
            contentUrl: url,
            thumbnailUrl: url,
        }));
        if (!items.length) {
            return;
        }
        this.dialog.add(MediaCarouselDialog, {
            title: _t("Post Images"),
            items,
            activeIndex: index,
        });
    }
}

export const socialMany2ManyImagesField = {
    component: SocialMany2ManyImagesField,
    supportedTypes: ["many2many"],
};

registry.category("fields").add("social_many2many_images", socialMany2ManyImagesField);
