/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

/**
 * Store the pending preparation sync context on the order's local UI state.
 * The preparation flag and the silent flag are merged on top of the base
 * order sync context until the order sync finishes.
 */
export function setPendingPrepContext(order, enabled) {
    if (!order) {
        return;
    }
    order.uiState = order.uiState || {};
    if (enabled) {
        order.uiState.unsentPrepDisplayContext = { preparation: true, silent: true };
    } else {
        delete order.uiState.unsentPrepDisplayContext;
    }
}

/**
 * Merge the first order's stored pending preparation context on top of the
 * base sync context; the preparation flags take precedence.
 */
export function mergePendingPrepContext(baseContext, orders) {
    const pending = (orders?.[0]?.uiState || {}).unsentPrepDisplayContext;
    if (!pending) {
        return baseContext;
    }
    return { ...baseContext, ...pending };
}

/** Remove the pending preparation context from the synced orders. */
export function clearPendingPrepContext(orders) {
    for (const order of orders || []) {
        if (order?.uiState?.unsentPrepDisplayContext) {
            delete order.uiState.unsentPrepDisplayContext;
        }
    }
}
