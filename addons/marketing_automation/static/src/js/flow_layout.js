// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { markup } from "@odoo/owl";

export const NODE_WIDTH = 250;
export const FLAG_WIDTH = 56;
export const FLAG_HEIGHT = 30;
export const X_STEP = 350;

const MAIL_TRIGGERS = new Set([
    "mail_open",
    "mail_not_open",
    "mail_reply",
    "mail_not_reply",
    "mail_click",
    "mail_not_click",
    "mail_bounce",
]);

const TRIGGER_VERBS = {
    mail_open: "Opened",
    mail_not_open: "Not opened",
    mail_reply: "Replied",
    mail_not_reply: "Not replied",
    mail_click: "Clicked in",
    mail_not_click: "Not clicked in",
    mail_bounce: "Bounced on",
};

const { DateTime } = luxon;

export function formatShortTimestamp(sqlDatetime) {
    if (!sqlDatetime) {
        return "";
    }
    try {
        const dt = DateTime.fromSQL(String(sqlDatetime), { zone: "utc" }).toLocal();
        if (dt.isValid) {
            return dt.toFormat("MMM d, h:mm a");
        }
    } catch {
        // Fallback to raw timestamp prefix
    }
    return String(sqlDatetime).slice(0, 16);
}

export function hasConditionDelay(act) {
    if (act.activity_type === "split") {
        return false;
    }
    return act.trigger_type === "wait_value" || MAIL_TRIGGERS.has(act.trigger_type);
}

export function activityVisualMeta(act) {
    switch (act.activity_type) {
        case "mail":
            return { icon: "mail", category: "cat_communicate", title: act.name || "Send Email" };
        case "log_note":
            return {
                icon: "edit_square",
                category: "cat_communicate",
                title: "Log Note",
            };
        case "split":
            return { icon: "signpost", category: "cat_flow", title: "If/Else Split" };
        case "subscribe_to_list":
            return {
                icon: "contact_mail",
                category: "cat_action",
                title: "Update Subscription",
            };
        case "action":
            if (act.server_action_state === "object_write") {
                return { icon: "edit", category: "cat_action", title: "Update Record" };
            }
            if (act.server_action_state === "next_activity") {
                return {
                    icon: "verified",
                    category: "cat_action",
                    title: "Create an Activity",
                };
            }
            return {
                icon: "settings",
                category: "cat_action",
                title: act.name || "Server Action",
            };
        default:
            return {
                icon: "hourglass_empty",
                category: "cat_flow",
                title: act.name || "Workflow Step",
            };
    }
}

function estimateNodeHeight(node, isTraceMode) {
    if (node.kind === "flag" || node.kind === "pending_fork") {
        return FLAG_HEIGHT;
    }
    if (isTraceMode) {
        if (node.showTraceActions) {
            return 108;
        }
        return node.traceStatus ? 78 : 68;
    }
    if (node.stepType === "mail") {
        return 94;
    }
    if (node.stepType === "split" || node.stepType === "trigger" || node.stepType === "subscribe_to_list") {
        return 78;
    }
    return 68;
}

function makeBezier(sx, sy, tx, ty) {
    const dx = Math.max(36, Math.abs(tx - sx) * 0.45);
    return `M ${sx} ${sy} C ${sx + dx} ${sy}, ${tx - dx} ${ty}, ${tx} ${ty}`;
}

function buildConditionSubtitle(act, actById) {
    if (act.trigger_type === "wait_value") {
        return "Wait until filter matches";
    }
    const verb = TRIGGER_VERBS[act.trigger_type] || "Matched";
    let refLabel = "";
    if (act.triggering_activity_id && actById.has(act.triggering_activity_id)) {
        const refAct = actById.get(act.triggering_activity_id);
        refLabel = refAct.mass_mailing_subject || refAct.name || "";
    }
    if (!refLabel) {
        refLabel = act.triggering_activity_name || "";
    }
    return refLabel ? `${verb} "${refLabel}"` : verb;
}

function normalizeStatusClass(state) {
    if (!state) {
        return "";
    }
    if (state === "processed") {
        return "status_processed";
    }
    if (state === "scheduled" || state === "waiting") {
        return "status_scheduled";
    }
    if (state === "canceled" || state === "error" || state === "rejected") {
        return "status_canceled";
    }
    return "";
}

/**
 * Build deterministic visual nodes, flags, badges, and SVG Bezier edges for either
 * the editable Campaign Flow or the read-only-layout Participant Trace Flow.
 */
export function buildFlowGraph({
    campaign,
    activities,
    pendingForks = [],
    tracesByActivityId = null,
    participant = null,
}) {
    const isTraceMode = Boolean(tracesByActivityId);
    const campCoords = campaign.view_coordinates || {};
    const actById = new Map(activities.map((a) => [a.id, a]));
    const childrenByParent = new Map();
    for (const act of activities) {
        if (act.parent_id) {
            if (!childrenByParent.has(act.parent_id)) {
                childrenByParent.set(act.parent_id, []);
            }
            childrenByParent.get(act.parent_id).push(act);
        }
    }

    const mainRoots = activities.filter(
        (a) => !a.parent_id && a.trigger_type !== "collect_reply"
    );
    const replyRoots = activities.filter(
        (a) => !a.parent_id && a.trigger_type === "collect_reply"
    );
    const hasReplyNode = replyRoots.length > 0 || Boolean(campCoords.reply_trigger);

    const nodes = [];
    const flags = [];
    const edges = [];
    const splitBadges = [];
    const nodeMap = new Map();

    const trigPos = campCoords.trigger || { x: 80, y: 240 };
    const startNode = {
        key: "campaign:trigger",
        kind: "campaign",
        coordOwner: "campaign",
        coordKey: "trigger",
        x: trigPos.x,
        y: trigPos.y,
        width: NODE_WIDTH,
        icon: "flash_on",
        category: "cat_flow",
        title: "Campaign Start",
        subtitle: `${campaign.model_label || "Contact"} · ${campaign.enroll_type_label || "Filter"}`,
        subtitleHtml: null,
        showReplyLauncher: !isTraceMode && !hasReplyNode,
        traceStatus: isTraceMode ? "processed" : "",
        traceStatusClass: isTraceMode ? "status_processed" : "",
        tracePillLabel: isTraceMode ? formatShortTimestamp(participant?.create_date) : "",
        tracePillIcon: "check",
        showTraceActions: false,
        traceId: null,
    };
    startNode.height = estimateNodeHeight(startNode, isTraceMode);
    nodes.push(startNode);
    nodeMap.set(startNode.key, startNode);

    if (mainRoots.length === 0) {
        const flagPos = campCoords.trigger_flag || { x: trigPos.x + X_STEP, y: trigPos.y + 19 };
        const endFlag = {
            key: "campaign:trigger_flag",
            kind: "flag",
            coordOwner: "campaign",
            coordKey: "trigger_flag",
            x: flagPos.x,
            y: flagPos.y,
            label: "END",
            pendingForkId: null,
        };
        flags.push(endFlag);
        const sx = startNode.x + startNode.width;
        const sy = startNode.y + startNode.height / 2;
        const tx = endFlag.x;
        const ty = endFlag.y + FLAG_HEIGHT / 2;
        edges.push({
            key: "edge:start->flag",
            d: makeBezier(sx, sy, tx, ty),
            midX: (sx + tx) / 2,
            midY: (sy + ty) / 2,
            dashed: false,
            statusClass: "",
            insertCtx: isTraceMode
                ? null
                : { mode: "after", activityId: false, isSplitNo: false, isReplyRoot: false },
        });
    }

    let replyStartNode = null;
    if (hasReplyNode) {
        const rPos = campCoords.reply_trigger || { x: trigPos.x, y: trigPos.y + 300 };
        const anyReplyTrace =
            isTraceMode && replyRoots.some((r) => tracesByActivityId.has(r.id));
        const replyTrace = anyReplyTrace
            ? tracesByActivityId.get(replyRoots.find((r) => tracesByActivityId.has(r.id)).id)
            : null;
        replyStartNode = {
            key: "campaign:reply_trigger",
            kind: "reply_trigger",
            coordOwner: "campaign",
            coordKey: "reply_trigger",
            x: rPos.x,
            y: rPos.y,
            width: NODE_WIDTH,
            icon: null,
            category: "cat_flow",
            title: "Global Reply Path",
            subtitle: campaign.collect_reply_early_end
                ? "Switch to this branch on replies"
                : "Run alongside flow on replies",
            subtitleHtml: null,
            showReplyLauncher: false,
            traceStatus: replyTrace ? replyTrace.state : "",
            traceStatusClass: replyTrace ? normalizeStatusClass(replyTrace.state) : "",
            tracePillLabel: replyTrace?.schedule_date
                ? formatShortTimestamp(replyTrace.schedule_date)
                : "",
            tracePillIcon: replyTrace?.state === "processed" ? "check" : "calendar_clock",
            showTraceActions: false,
            traceId: null,
        };
        replyStartNode.height = estimateNodeHeight(replyStartNode, isTraceMode);
        nodes.push(replyStartNode);
        nodeMap.set(replyStartNode.key, replyStartNode);

        // Vertical connector from Campaign Start bottom-center to Global Reply Path top-center
        const vx1 = startNode.x + startNode.width / 2;
        const vy1 = startNode.y + startNode.height;
        const vx2 = replyStartNode.x + replyStartNode.width / 2;
        const vy2 = replyStartNode.y;
        const vmid = (vy1 + vy2) / 2;
        edges.push({
            key: "edge:start->reply",
            d: `M ${vx1} ${vy1} C ${vx1} ${vmid}, ${vx2} ${vmid}, ${vx2} ${vy2}`,
            midX: (vx1 + vx2) / 2,
            midY: vmid,
            dashed: false,
            statusClass: replyTrace ? normalizeStatusClass(replyTrace.state) : "",
            insertCtx: null,
        });

        if (replyRoots.length === 0) {
            const rfPos = campCoords.reply_trigger_flag || {
                x: rPos.x + X_STEP,
                y: rPos.y + 19,
            };
            const rf = {
                key: "campaign:reply_trigger_flag",
                kind: "flag",
                coordOwner: "campaign",
                coordKey: "reply_trigger_flag",
                x: rfPos.x,
                y: rfPos.y,
                label: "END",
                pendingForkId: null,
            };
            flags.push(rf);
            const sx = replyStartNode.x + replyStartNode.width;
            const sy = replyStartNode.y + replyStartNode.height / 2;
            const tx = rf.x;
            const ty = rf.y + FLAG_HEIGHT / 2;
            edges.push({
                key: "edge:reply->flag",
                d: makeBezier(sx, sy, tx, ty),
                midX: (sx + tx) / 2,
                midY: (sy + ty) / 2,
                dashed: false,
                statusClass: "",
                insertCtx: isTraceMode
                    ? null
                    : { mode: "after", activityId: false, isSplitNo: false, isReplyRoot: true },
            });
        }
    }

    // Decompose each activity into visual sub-nodes: trigger -> delay -> activity
    const firstSubNode = new Map();
    const lastSubNode = new Map();

    for (let idx = 0; idx < activities.length; idx++) {
        const act = activities[idx];
        const coords = act.view_coordinates || {};
        const trace = isTraceMode ? tracesByActivityId.get(act.id) || null : null;
        const stClass = trace ? normalizeStatusClass(trace.state) : "";
        const isRunnable = Boolean(
            trace && (trace.state === "scheduled" || trace.state === "waiting")
        );
        const pillLabel = trace
            ? trace.schedule_date
                ? formatShortTimestamp(trace.schedule_date)
                : trace.state === "waiting"
                ? "Waiting condition"
                : "Waiting interaction"
            : "";
        const pillIcon =
            trace?.state === "processed"
                ? "check"
                : trace && (trace.state === "scheduled" || trace.state === "waiting")
                ? "calendar_clock"
                : "warning";

        const slots = [];
        if (hasConditionDelay(act)) {
            slots.push("trigger");
        }
        if ((act.interval_number || 0) > 0) {
            slots.push("delay");
        }
        if (act.activity_type !== "structure" || slots.length === 0) {
            slots.push("activity");
        }

        const fallbackBaseX = 80 + (idx + 1) * X_STEP;
        const fallbackY = 240;
        let prev = null;

        slots.forEach((slot, sIdx) => {
            const isLast = sIdx === slots.length - 1;
            const pos = coords[slot] || {
                x: (coords.activity?.x || fallbackBaseX) - (slots.length - 1 - sIdx) * X_STEP,
                y: coords.activity?.y ?? fallbackY,
            };
            let nodeObj;
            if (slot === "trigger") {
                nodeObj = {
                    key: `act:${act.id}:trigger`,
                    kind: "activity",
                    activityId: act.id,
                    slot: "trigger",
                    stepType: "trigger",
                    coordOwner: "activity",
                    coordKey: "trigger",
                    x: pos.x,
                    y: pos.y,
                    width: NODE_WIDTH,
                    icon: "pause_circle",
                    category: "cat_flow",
                    title: "Condition Delay",
                    subtitle: buildConditionSubtitle(act, actById),
                    subtitleHtml: null,
                    validityBadge:
                        act.validity_duration && act.validity_duration_number > 0
                            ? `Limit: ${act.validity_duration_number} ${act.validity_duration_type}`
                            : "",
                };
            } else if (slot === "delay") {
                nodeObj = {
                    key: `act:${act.id}:delay`,
                    kind: "activity",
                    activityId: act.id,
                    slot: "delay",
                    stepType: "delay",
                    coordOwner: "activity",
                    coordKey: "delay",
                    x: pos.x,
                    y: pos.y,
                    width: NODE_WIDTH,
                    icon: "hourglass_empty",
                    category: "cat_flow",
                    title: "Delay",
                    subtitle: `Wait for ${act.interval_number} ${act.interval_type || "hours"}`,
                    subtitleHtml: null,
                };
            } else {
                const meta = activityVisualMeta(act);
                nodeObj = {
                    key: `act:${act.id}:activity`,
                    kind: "activity",
                    activityId: act.id,
                    slot: "activity",
                    stepType: act.activity_type,
                    coordOwner: "activity",
                    coordKey: "activity",
                    x: pos.x,
                    y: pos.y,
                    width: NODE_WIDTH,
                    icon: meta.icon,
                    category: meta.category,
                    title: meta.title,
                    subtitle: "",
                    subtitleHtml: act.description ? markup(String(act.description)) : null,
                    showMailStats: !isTraceMode && act.activity_type === "mail",
                    stats: {
                        sent: act.total_sent || 0,
                        open: act.total_open || 0,
                        click: act.total_click || 0,
                        reply: act.total_reply || 0,
                    },
                };
            }

            nodeObj.traceStatus = trace ? trace.state : "";
            nodeObj.traceStatusClass = stClass;
            nodeObj.tracePillLabel = trace ? pillLabel : "";
            nodeObj.tracePillIcon = pillIcon;
            nodeObj.traceId = trace ? trace.id : null;
            nodeObj.showTraceActions = Boolean(
                isTraceMode && isLast && isRunnable && participant?.state === "running"
            );
            nodeObj.height = estimateNodeHeight(nodeObj, isTraceMode);
            nodes.push(nodeObj);
            nodeMap.set(nodeObj.key, nodeObj);

            if (sIdx === 0) {
                firstSubNode.set(act.id, nodeObj);
            }
            if (isLast) {
                lastSubNode.set(act.id, nodeObj);
            }
            if (prev) {
                const sx = prev.x + prev.width;
                const sy = prev.y + prev.height / 2;
                const tx = nodeObj.x;
                const ty = nodeObj.y + nodeObj.height / 2;
                edges.push({
                    key: `edge:${prev.key}->${nodeObj.key}`,
                    d: makeBezier(sx, sy, tx, ty),
                    midX: (sx + tx) / 2,
                    midY: (sy + ty) / 2,
                    dashed: false,
                    statusClass: stClass,
                    insertCtx: isTraceMode
                        ? null
                        : {
                              mode: "before",
                              activityId: act.id,
                              afterFakeStepType: prev.slot,
                          },
                });
            }
            prev = nodeObj;
        });
    }

    // Wire root activities from Campaign Start / Global Reply Path
    for (const root of mainRoots) {
        const target = firstSubNode.get(root.id);
        if (!target) {
            continue;
        }
        const sx = startNode.x + startNode.width;
        const sy = startNode.y + startNode.height / 2;
        const tx = target.x;
        const ty = target.y + target.height / 2;
        edges.push({
            key: `edge:start->${target.key}`,
            d: makeBezier(sx, sy, tx, ty),
            midX: (sx + tx) / 2,
            midY: (sy + ty) / 2,
            dashed: false,
            statusClass: target.traceStatusClass || "",
            insertCtx: isTraceMode
                ? null
                : { mode: "before", activityId: root.id, afterFakeStepType: false },
        });
    }

    if (replyStartNode) {
        for (const rRoot of replyRoots) {
            const target = firstSubNode.get(rRoot.id);
            if (!target) {
                continue;
            }
            const sx = replyStartNode.x + replyStartNode.width;
            const sy = replyStartNode.y + replyStartNode.height / 2;
            const tx = target.x;
            const ty = target.y + target.height / 2;
            edges.push({
                key: `edge:reply->${target.key}`,
                d: makeBezier(sx, sy, tx, ty),
                midX: (sx + tx) / 2,
                midY: (sy + ty) / 2,
                dashed: false,
                statusClass: target.traceStatusClass || "",
                insertCtx: isTraceMode
                    ? null
                    : { mode: "before", activityId: rRoot.id, afterFakeStepType: false },
            });
        }
    }

    // Wire parent -> children & terminal END flags
    for (const act of activities) {
        const src = lastSubNode.get(act.id);
        if (!src) {
            continue;
        }
        const kids = childrenByParent.get(act.id) || [];
        const coords = act.view_coordinates || {};

        if (act.activity_type === "split") {
            const yesKids = kids.filter((k) => !k.is_split_no);
            const noKids = kids.filter((k) => k.is_split_no);
            const branches = [
                {
                    label: "Yes",
                    isNo: false,
                    items: yesKids,
                    ratio: 0.28,
                    flagKey: "yes_branch_flag",
                    defaultY: src.y - 60,
                },
                {
                    label: "No",
                    isNo: true,
                    items: noKids,
                    ratio: 0.72,
                    flagKey: "no_branch_flag",
                    defaultY: src.y + 80,
                },
            ];

            for (const br of branches) {
                const sx = src.x + src.width;
                const sy = src.y + src.height * br.ratio;
                if (br.items.length === 0) {
                    const fp = coords[br.flagKey] || { x: src.x + X_STEP, y: br.defaultY };
                    const flag = {
                        key: `act:${act.id}:${br.flagKey}`,
                        kind: "flag",
                        coordOwner: "activity",
                        activityId: act.id,
                        coordKey: br.flagKey,
                        x: fp.x,
                        y: fp.y,
                        label: "END",
                        pendingForkId: null,
                    };
                    flags.push(flag);
                    const tx = flag.x;
                    const ty = flag.y + FLAG_HEIGHT / 2;
                    edges.push({
                        key: `edge:${src.key}->${flag.key}`,
                        d: makeBezier(sx, sy, tx, ty),
                        midX: (sx + 38 + tx) / 2,
                        midY: (sy + ty) / 2,
                        dashed: false,
                        statusClass: "",
                        insertCtx: isTraceMode
                            ? null
                            : {
                                  mode: "after",
                                  activityId: act.id,
                                  isSplitNo: br.isNo,
                                  isReplyRoot: false,
                              },
                    });
                    splitBadges.push({
                        key: `badge:${act.id}:${br.label}`,
                        label: br.label,
                        x: sx + 22,
                        y: sy,
                        statusClass: "",
                    });
                } else {
                    const branchStatus =
                        br.items
                            .map((k) => firstSubNode.get(k.id)?.traceStatusClass)
                            .find(Boolean) || "";
                    splitBadges.push({
                        key: `badge:${act.id}:${br.label}`,
                        label: br.label,
                        x: sx + 22,
                        y: sy,
                        statusClass: branchStatus,
                    });
                    for (const kid of br.items) {
                        const target = firstSubNode.get(kid.id);
                        if (!target) {
                            continue;
                        }
                        const tx = target.x;
                        const ty = target.y + target.height / 2;
                        edges.push({
                            key: `edge:${src.key}->${target.key}`,
                            d: makeBezier(sx, sy, tx, ty),
                            midX: (sx + 44 + tx) / 2,
                            midY: (sy + ty) / 2,
                            dashed: false,
                            statusClass: target.traceStatusClass || "",
                            insertCtx: isTraceMode
                                ? null
                                : {
                                      mode: "before",
                                      activityId: kid.id,
                                      afterFakeStepType: false,
                                  },
                        });
                    }
                }
            }
        } else if (kids.length === 0) {
            const rawFp = coords.flag;
            const fp = rawFp
                ? {
                      x: rawFp.x,
                      y:
                          Math.abs(rawFp.y - src.y) <= 4
                              ? src.y + Math.round((src.height - FLAG_HEIGHT) / 2)
                              : rawFp.y,
                  }
                : {
                      x: src.x + X_STEP,
                      y: src.y + Math.round((src.height - FLAG_HEIGHT) / 2),
                  };
            const flag = {
                key: `act:${act.id}:flag`,
                kind: "flag",
                coordOwner: "activity",
                activityId: act.id,
                coordKey: "flag",
                x: fp.x,
                y: fp.y,
                label: "END",
                pendingForkId: null,
            };
            flags.push(flag);
            const sx = src.x + src.width;
            const sy = src.y + src.height / 2;
            const tx = flag.x;
            const ty = flag.y + FLAG_HEIGHT / 2;
            edges.push({
                key: `edge:${src.key}->${flag.key}`,
                d: makeBezier(sx, sy, tx, ty),
                midX: (sx + tx) / 2,
                midY: (sy + ty) / 2,
                dashed: false,
                statusClass: "",
                insertCtx: isTraceMode
                    ? null
                    : {
                          mode: "after",
                          activityId: act.id,
                          isSplitNo: false,
                          isReplyRoot: false,
                      },
            });
        } else {
            for (const kid of kids) {
                const target = firstSubNode.get(kid.id);
                if (!target) {
                    continue;
                }
                const sx = src.x + src.width;
                const sy = src.y + src.height / 2;
                const tx = target.x;
                const ty = target.y + target.height / 2;
                edges.push({
                    key: `edge:${src.key}->${target.key}`,
                    d: makeBezier(sx, sy, tx, ty),
                    midX: (sx + tx) / 2,
                    midY: (sy + ty) / 2,
                    dashed: false,
                    statusClass: target.traceStatusClass || "",
                    insertCtx: isTraceMode
                        ? null
                        : {
                              mode: "before",
                              activityId: kid.id,
                              afterFakeStepType: false,
                          },
                });
            }
        }
    }

    // Client-side dashed pending New Path forks
    if (!isTraceMode) {
        for (const fork of pendingForks) {
            const origin = nodeMap.get(fork.sourceKey);
            if (!origin) {
                continue;
            }
            const flag = {
                key: `fork:${fork.id}`,
                kind: "pending_fork",
                coordOwner: "pending_fork",
                x: fork.x,
                y: fork.y,
                label: "END",
                pendingForkId: fork.id,
            };
            flags.push(flag);
            const sx = origin.x + origin.width;
            const sy = origin.y + origin.height / 2;
            const tx = flag.x;
            const ty = flag.y + FLAG_HEIGHT / 2;
            edges.push({
                key: `edge:fork:${fork.id}`,
                d: makeBezier(sx, sy, tx, ty),
                midX: (sx + tx) / 2,
                midY: (sy + ty) / 2,
                dashed: true,
                statusClass: "",
                insertCtx: {
                    mode: "fork",
                    forkId: fork.id,
                    activityId: fork.activityId,
                    afterFakeStepType: fork.afterFakeStepType || false,
                    isReplyRoot: Boolean(fork.isReplyRoot),
                },
            });
        }
    }

    return { nodes, flags, edges, splitBadges };
}

export function computeGraphBounds(graph) {
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;

    for (const n of graph.nodes) {
        minX = Math.min(minX, n.x);
        minY = Math.min(minY, n.y);
        maxX = Math.max(maxX, n.x + n.width);
        maxY = Math.max(maxY, n.y + n.height);
    }
    for (const f of graph.flags) {
        minX = Math.min(minX, f.x);
        minY = Math.min(minY, f.y);
        maxX = Math.max(maxX, f.x + FLAG_WIDTH + 12);
        maxY = Math.max(maxY, f.y + FLAG_HEIGHT);
    }
    if (!Number.isFinite(minX)) {
        return { minX: 0, minY: 0, maxX: 600, maxY: 300, width: 600, height: 300 };
    }
    return {
        minX,
        minY,
        maxX,
        maxY,
        width: Math.max(200, maxX - minX),
        height: Math.max(120, maxY - minY),
    };
}
