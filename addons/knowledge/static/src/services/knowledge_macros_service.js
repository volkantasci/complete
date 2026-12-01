// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

const PREFERRED_HTML_FIELDS = [
    "description",
    "note",
    "notes",
    "memo",
    "comment",
    "narration",
    "internal_notes",
    "additional_note",
];

export const knowledgeMacrosService = {
    dependencies: ["action", "orm", "notification"],

    start(env, { action, orm, notification }) {
        let targetRecord = null;
        let pendingMacro = null;

        function resolveBestHtmlField(fieldsMap) {
            if (!fieldsMap) {
                return null;
            }
            const writableHtml = Object.entries(fieldsMap).filter(
                ([, info]) => info && info.type === "html" && !info.readonly
            );
            if (!writableHtml.length) {
                return null;
            }
            for (const preferred of PREFERRED_HTML_FIELDS) {
                const hit = writableHtml.find(([fname]) => fname === preferred);
                if (hit) {
                    return { name: hit[0], label: hit[1].string || hit[0] };
                }
            }
            const [firstName, firstInfo] = writableHtml[0];
            return { name: firstName, label: firstInfo.string || firstName };
        }

        return {
            registerFormTarget({ resModel, resId, displayName, fields, hasChatter }) {
                if (!resModel || !resId || resModel === "knowledge.article") {
                    return;
                }
                const htmlField = resolveBestHtmlField(fields);
                targetRecord = {
                    resModel,
                    resId,
                    displayName: displayName || "",
                    htmlField,
                    hasChatter: Boolean(hasChatter),
                };
            },

            clearTarget() {
                targetRecord = null;
                pendingMacro = null;
            },

            getTarget() {
                return targetRecord;
            },

            consumePendingMacro(resModel, resId) {
                if (
                    pendingMacro &&
                    pendingMacro.resModel === resModel &&
                    pendingMacro.resId === resId
                ) {
                    const macro = pendingMacro;
                    pendingMacro = null;
                    return macro;
                }
                return null;
            },

            async runClipboardMacro(mode, htmlContent) {
                if (!targetRecord) {
                    return;
                }
                const { resModel, resId, htmlField } = targetRecord;
                if (mode === "useAsDescription" && htmlField) {
                    const [current] = await orm.read(resModel, [resId], [htmlField.name]);
                    const existing = (current && current[htmlField.name]) || "";
                    const combined = existing ? `${existing}<p><br></p>${htmlContent}` : htmlContent;
                    await orm.write(resModel, [resId], { [htmlField.name]: combined });
                    notification.add(
                        _t("Inserted snippet into %s.", htmlField.label),
                        { type: "success" }
                    );
                } else if (mode === "sendMessage") {
                    await orm.call(resModel, "message_post", [[resId]], {
                        body: htmlContent,
                        message_type: "comment",
                        subtype_xmlid: "mail.mt_comment",
                    });
                    notification.add(_t("Posted snippet to Chatter."), { type: "success" });
                }
                pendingMacro = { resModel, resId, mode, htmlContent };
                await action.doAction({
                    type: "ir.actions.act_window",
                    res_model: resModel,
                    res_id: resId,
                    views: [[false, "form"]],
                    target: "current",
                });
            },

            async runFileMacro(mode, fileData) {
                if (!targetRecord || !fileData?.id) {
                    return;
                }
                const { resModel, resId } = targetRecord;
                const [copiedId] = await orm.call("ir.attachment", "copy", [[fileData.id]], {
                    default: { res_model: resModel, res_id: resId },
                });
                if (mode === "sendFile") {
                    await orm.call(resModel, "message_post", [[resId]], {
                        body: "",
                        attachment_ids: [copiedId || fileData.id],
                        subtype_xmlid: "mail.mt_comment",
                    });
                    notification.add(_t("File shared in Chatter."), { type: "success" });
                } else {
                    notification.add(_t("File attached to record."), { type: "success" });
                }
                await action.doAction({
                    type: "ir.actions.act_window",
                    res_model: resModel,
                    res_id: resId,
                    views: [[false, "form"]],
                    target: "current",
                });
            },
        };
    },
};

registry.category("services").add("knowledge_macros", knowledgeMacrosService);
