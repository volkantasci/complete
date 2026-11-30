// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";

export const studioApprovalService = {
    dependencies: ["action", "notification", "orm"],
    start(env, { action, notification, orm }) {
        const cache = new Map();
        const modelFlagCache = new Map();

        function keyOf(model, method, actionId, resId) {
            return `${model || ""}|${method || ""}|${actionId || ""}|${resId || ""}`;
        }

        async function modelHasAnyRules(model) {
            if (modelFlagCache.has(model)) {
                return modelFlagCache.get(model);
            }
            const promise = orm
                .searchCount("studio.approval.rule", [
                    ["active", "=", true],
                    ["model_name", "=", model],
                ])
                .then((cnt) => cnt > 0)
                .catch(() => false);
            modelFlagCache.set(model, promise);
            return promise;
        }

        async function getSpec(model, method, actionId, resId, force = false) {
            const k = keyOf(model, method, actionId, resId);
            if (!force && cache.has(k)) {
                return cache.get(k);
            }
            if (!force) {
                const anyRules = await modelHasAnyRules(model);
                if (!anyRules) {
                    const empty = { items: [], allRules: {}, group: { rules: [], entries: [] } };
                    cache.set(k, empty);
                    return empty;
                }
            }
            const res = await orm.call("studio.approval.rule", "get_approval_spec", [
                [[model, method || false, actionId ? Number(actionId) : false, resId || false]],
            ]);
            const group = (res && res.groups && res.groups[0]) || { rules: [], entries: [] };
            const allRules = (res && res.all_rules) || {};
            const entryByRule = new Map(
                (group.entries || []).map((e) => [e.rule_id, e])
            );
            const items = (group.rules || [])
                .map((rid) => ({
                    rule: allRules[rid],
                    entry: entryByRule.get(rid) || null,
                }))
                .filter((x) => Boolean(x.rule));
            const payload = { items, allRules, group };
            cache.set(k, payload);
            return payload;
        }

        function invalidate(model) {
            if (!model) {
                modelFlagCache.clear();
            } else {
                modelFlagCache.delete(model);
            }
            for (const k of Array.from(cache.keys())) {
                if (!model || k.startsWith(`${model}|`)) {
                    cache.delete(k);
                }
            }
            env.bus.trigger("STUDIO:APPROVAL-UPDATED", { model });
        }

        async function decide(ruleId, resId, approved, model) {
            try {
                await orm.call("studio.approval.rule", "set_approval", [[ruleId], resId, approved]);
                invalidate(model);
                return true;
            } catch (err) {
                notification.add(
                    (err && err.data && err.data.message) || err.message || "Could not record decision.",
                    { type: "warning" }
                );
                return false;
            }
        }

        async function revoke(ruleId, resId, model) {
            try {
                await orm.call("studio.approval.rule", "delete_approval", [[ruleId], resId]);
                invalidate(model);
                return true;
            } catch (err) {
                notification.add(
                    (err && err.data && err.data.message) || err.message || "Could not revoke decision.",
                    { type: "warning" }
                );
                return false;
            }
        }

        async function openKanban(model, method, actionId) {
            const act = await orm.call("studio.approval.rule", "open_kanban_rules", [
                model,
                method || false,
                actionId ? Number(actionId) : false,
            ]);
            if (act) {
                await action.doAction(act);
            }
        }

        return { getSpec, invalidate, decide, revoke, openKanban };
    },
};

registry.category("services").add("studio_approval", studioApprovalService);
