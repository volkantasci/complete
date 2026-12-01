// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";

const WIDTH_KEY = "knowledge.sidebar.width";
const COLLAPSED_KEY = "knowledge.sidebar.collapsed";
const UNFOLDED_MAIN_KEY = "knowledge.sidebar.unfolded_main";
const UNFOLDED_FAV_KEY = "knowledge.sidebar.unfolded_fav";

export const DEFAULT_SIDEBAR_WIDTH = 300;
export const MIN_SIDEBAR_WIDTH = 200;

function readIntSet(key) {
    try {
        const raw = browser.localStorage.getItem(key);
        if (!raw) {
            return new Set();
        }
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
            return new Set(parsed.map((v) => Number(v)).filter((v) => Number.isFinite(v)));
        }
    } catch {
        // Ignore storage read errors
    }
    return new Set();
}

function writeIntSet(key, set) {
    try {
        browser.localStorage.setItem(key, JSON.stringify([...set]));
    } catch {
        // Ignore storage write errors
    }
}

export const knowledgeSidebarStateService = {
    start() {
        const unfoldedMain = readIntSet(UNFOLDED_MAIN_KEY);
        const unfoldedFavorites = readIntSet(UNFOLDED_FAV_KEY);

        const clampWidth = (width) => {
            const maxW = Math.max(MIN_SIDEBAR_WIDTH, Math.floor(window.innerWidth * 0.35));
            return Math.min(maxW, Math.max(MIN_SIDEBAR_WIDTH, Math.round(width)));
        };

        return {
            getWidth() {
                try {
                    const stored = Number(browser.localStorage.getItem(WIDTH_KEY));
                    if (Number.isFinite(stored) && stored >= MIN_SIDEBAR_WIDTH) {
                        return clampWidth(stored);
                    }
                } catch {
                    // Ignore storage read errors
                }
                return clampWidth(DEFAULT_SIDEBAR_WIDTH);
            },

            setWidth(width) {
                const clamped = clampWidth(width);
                try {
                    browser.localStorage.setItem(WIDTH_KEY, String(clamped));
                } catch {
                    // Ignore storage write errors
                }
                return clamped;
            },

            isCollapsed() {
                try {
                    return browser.localStorage.getItem(COLLAPSED_KEY) === "true";
                } catch {
                    return false;
                }
            },

            setCollapsed(collapsed) {
                try {
                    browser.localStorage.setItem(COLLAPSED_KEY, collapsed ? "true" : "false");
                } catch {
                    // Ignore storage write errors
                }
            },

            getUnfoldedIds(isFavorite = false) {
                return [...(isFavorite ? unfoldedFavorites : unfoldedMain)];
            },

            isUnfolded(articleId, isFavorite = false) {
                return (isFavorite ? unfoldedFavorites : unfoldedMain).has(Number(articleId));
            },

            setUnfolded(articleId, open, isFavorite = false) {
                const target = isFavorite ? unfoldedFavorites : unfoldedMain;
                const key = isFavorite ? UNFOLDED_FAV_KEY : UNFOLDED_MAIN_KEY;
                const id = Number(articleId);
                if (open) {
                    target.add(id);
                } else {
                    target.delete(id);
                }
                writeIntSet(key, target);
            },

            addUnfolded(ids, isFavorite = false) {
                const target = isFavorite ? unfoldedFavorites : unfoldedMain;
                const key = isFavorite ? UNFOLDED_FAV_KEY : UNFOLDED_MAIN_KEY;
                for (const id of ids || []) {
                    if (id) {
                        target.add(Number(id));
                    }
                }
                writeIntSet(key, target);
            },
        };
    },
};

registry.category("services").add("knowledge_sidebar_state", knowledgeSidebarStateService);
