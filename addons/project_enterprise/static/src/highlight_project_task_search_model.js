// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { SearchModel } from "@web/search/search_model";

/**
 * Marks the hidden "Tasks in Conflict" drilldown and exposes the set of task
 * ids currently reporting a planning overlap, so a view can dim everything
 * else while the conflict focus is active.
 */
export class HighlightProjectTaskSearchModelBase extends SearchModel {
    setup(...args) {
        super.setup(...args);
        this.highlightedIds = null;
    }

    get _peContext() {
        return { ...(this.actionContext || {}), ...(this.env?.context || {}) };
    }

    /** Whether the enterprise conflict drilldown flagged this search. */
    get conflictHighlightActive() {
        return Boolean(this._peContext.highlight_conflicting_task);
    }

    /** Ids of the tasks holding an overlap warning, loaded once per model. */
    async ensureConflictHighlights() {
        if (!this.conflictHighlightActive || this.highlightedIds) {
            return this.highlightedIds;
        }
        const orm = this.env?.services?.orm;
        if (!orm) {
            return null;
        }
        const ids = await orm.search(
            "project.task",
            [["planning_overlap", "!=", false]],
            { context: this._peContext }
        );
        this.highlightedIds = new Set(ids);
        return this.highlightedIds;
    }
}

export class HighlightProjectTaskSearchModel extends HighlightProjectTaskSearchModelBase {}