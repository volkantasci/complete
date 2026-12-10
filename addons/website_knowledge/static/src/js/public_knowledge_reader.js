// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
(function () {
    "use strict";

const MIN_SIDEBAR_PX = 200;
const MAX_SIDEBAR_PX = 576;
let rpcSeq = 1;

async function callJsonRpc(endpoint, params) {
    const resp = await fetch(endpoint, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            jsonrpc: "2.0",
            method: "call",
            params: params || {},
            id: rpcSeq++,
        }),
    });
    if (!resp.ok) {
        throw new Error(`Request failed (${resp.status})`);
    }
    const data = await resp.json();
    if (data.error) {
        throw new Error(data.error.data?.message || data.error.message || "RPC error");
    }
    return data.result;
}

function buildPlaceholderCard(loginUrl, label) {
    const box = document.createElement("div");
    box.className = "o_wk_restricted_card";

    const info = document.createElement("div");
    info.className = "d-flex align-items-center gap-2 text-muted small";
    const icon = document.createElement("i");
    icon.className = "oi";
    icon.dataset.icon = "lock_outline";
    const text = document.createElement("span");
    text.textContent = label || "Sign in to view this embedded records view.";
    info.append(icon, text);

    const link = document.createElement("a");
    link.href = loginUrl || "/web/login";
    link.className = "btn btn-sm btn-outline-secondary";
    link.textContent = "Log in";

    box.append(info, link);
    return box;
}

function decorateArticleHost(hostEl) {
    const htmlBox = hostEl.querySelector(".o_wk_article_html");
    if (!htmlBox) {
        return;
    }
    const loginUrl = htmlBox.dataset.loginUrl || `/web/login?redirect=${encodeURIComponent(location.pathname)}`;

    // Replace restricted internal embedded views and view links
    const embeddedNodes = htmlBox.querySelectorAll(
        ".o_knowledge_behavior_type_embedded_view, .o_knowledge_behavior_type_view_link"
    );
    for (const node of embeddedNodes) {
        const isLink = node.classList.contains("o_knowledge_behavior_type_view_link");
        const msg = isLink
            ? "Sign in to open this linked internal view."
            : "Sign in to inspect this embedded workspace view.";
        node.replaceWith(buildPlaceholderCard(loginUrl, msg));
    }

    // Add heading anchor links for direct section sharing
    const headings = htmlBox.querySelectorAll("h1, h2, h3");
    const usedIds = new Set();
    for (const heading of headings) {
        if (heading.querySelector(".o_wk_heading_anchor")) {
            continue;
        }
        const rawText = (heading.textContent || "").trim();
        if (!rawText) {
            continue;
        }
        let slug = rawText
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-|-$/g, "") || "section";
        let suffix = 2;
        while (usedIds.has(slug)) {
            slug = `${slug}-${suffix++}`;
        }
        usedIds.add(slug);
        if (!heading.id) {
            heading.id = slug;
        }
        const anchor = document.createElement("a");
        anchor.href = `#${heading.id}`;
        anchor.className = "o_wk_heading_anchor";
        anchor.setAttribute("aria-label", `Copy link to ${rawText}`);
        anchor.textContent = "#";
        anchor.addEventListener("click", (ev) => {
            ev.preventDefault();
            const targetUrl = `${location.origin}${location.pathname}#${heading.id}`;
            history.replaceState(history.state, "", `#${heading.id}`);
            navigator.clipboard?.writeText(targetUrl).catch(() => {});
        });
        heading.append(anchor);
    }

    // Wire collapsible callout/section toggles if present
    for (const trigger of htmlBox.querySelectorAll("[data-wk-toggle], .o_knowledge_behavior_type_template .btn-copy")) {
        trigger.addEventListener("click", () => {
            const panel = trigger.closest("section, .o_knowledge_behavior_type_template");
            if (panel) {
                navigator.clipboard?.writeText(panel.innerText.trim()).catch(() => {});
            }
        });
    }
}

function createTreeItemElement(node, activeId) {
    const li = document.createElement("li");
    li.className = "o_wk_tree_item";
    li.dataset.nodeId = String(node.id);

    const row = document.createElement("div");
    row.className = `o_wk_tree_row${node.id === activeId ? " is-active" : ""}`;

    if (node.has_children) {
        const caret = document.createElement("button");
        caret.type = "button";
        caret.className = "o_wk_caret_btn";
        caret.setAttribute("aria-label", "Toggle children");
        caret.setAttribute("aria-expanded", "false");
        const icon = document.createElement("i");
        icon.className = "oi";
        icon.dataset.icon = "chevron_right";
        caret.append(icon);
        row.append(caret);
    } else {
        const spacer = document.createElement("span");
        spacer.className = "o_wk_caret_spacer";
        row.append(spacer);
    }

    const link = document.createElement("a");
    link.href = node.url || `/knowledge/article/${node.id}`;
    link.className = "o_wk_tree_link";
    link.dataset.articleId = String(node.id);

    if (node.icon) {
        const emoji = document.createElement("span");
        emoji.className = "o_wk_node_icon";
        emoji.textContent = node.icon;
        link.append(emoji);
    }
    const label = document.createElement("span");
    label.className = "o_wk_node_label";
    label.textContent = node.name || "Untitled";
    link.append(label);

    row.append(link);
    li.append(row);
    return li;
}

function initPublicKnowledgeReader() {
    const shell = document.querySelector(".o_wk_shell");
    if (!shell || shell.dataset.readerBound === "1") {
        return;
    }
    shell.dataset.readerBound = "1";

    let currentArticleId = Number(shell.dataset.articleId || 0);
    const subsiteRootId = Number(shell.dataset.subsiteRootId || currentArticleId);
    const hostEl = shell.querySelector(".o_wk_article_host");
    const treeEl = shell.querySelector(".o_wk_tree_container");
    const resizeHandle = shell.querySelector(".o_wk_resize_handle");
    const signInBtn = shell.querySelector(".o_wk_signin_btn");
    const showSidebarBtn = shell.querySelector(".o_wk_mobile_show_btn");
    const hideSidebarBtn = shell.querySelector(".o_wk_mobile_hide_btn");

    const searchTrigger = shell.querySelector(".o_wk_search_trigger");
    const searchModal = document.querySelector(".o_wk_search_modal");
    const searchBackdrop = searchModal?.querySelector(".o_wk_search_backdrop");
    const searchClose = searchModal?.querySelector(".o_wk_search_close");
    const searchInput = searchModal?.querySelector(".o_wk_search_input");
    const searchResults = searchModal?.querySelector(".o_wk_search_results");

    if (hostEl) {
        decorateArticleHost(hostEl);
    }

    const markActiveNode = (articleId) => {
        if (!treeEl) {
            return;
        }
        for (const row of treeEl.querySelectorAll(".o_wk_tree_row.is-active")) {
            row.classList.remove("is-active");
        }
        const activeLink = treeEl.querySelector(`.o_wk_tree_link[data-article-id="${articleId}"]`);
        activeLink?.closest(".o_wk_tree_row")?.classList.add("is-active");
    };

    const expandNode = async (itemEl) => {
        const nodeId = Number(itemEl.dataset.nodeId || 0);
        if (!nodeId) {
            return;
        }
        let childList = itemEl.querySelector(":scope > .o_wk_tree_children");
        if (!childList) {
            const children = await callJsonRpc("/knowledge/public/children", { article_id: nodeId });
            childList = document.createElement("ul");
            childList.className = "o_wk_tree_children list-unstyled mb-0";
            for (const child of children || []) {
                childList.append(createTreeItemElement(child, currentArticleId));
            }
            itemEl.append(childList);
        }
        childList.classList.remove("d-none");
        itemEl.classList.add("is-expanded");
        const caret = itemEl.querySelector(":scope > .o_wk_tree_row > .o_wk_caret_btn");
        if (caret) {
            caret.setAttribute("aria-expanded", "true");
            const icon = caret.querySelector(".oi");
            if (icon) {
                icon.dataset.icon = "expand_more";
            }
        }
    };

    const collapseNode = (itemEl) => {
        const childList = itemEl.querySelector(":scope > .o_wk_tree_children");
        if (childList) {
            childList.classList.add("d-none");
        }
        itemEl.classList.remove("is-expanded");
        const caret = itemEl.querySelector(":scope > .o_wk_tree_row > .o_wk_caret_btn");
        if (caret) {
            caret.setAttribute("aria-expanded", "false");
            const icon = caret.querySelector(".oi");
            if (icon) {
                icon.dataset.icon = "chevron_right";
            }
        }
    };

    const loadArticle = async (articleId, pushHistory = true) => {
        if (!hostEl || !articleId) {
            return;
        }
        const payload = await callJsonRpc("/knowledge/public/article", { article_id: articleId });
        if (!payload || typeof payload.content !== "string") {
            return;
        }
        currentArticleId = Number(payload.id || articleId);
        shell.dataset.articleId = String(currentArticleId);
        hostEl.innerHTML = payload.content;
        decorateArticleHost(hostEl);
        markActiveNode(currentArticleId);
        if (payload.name) {
            document.title = payload.name;
        }
        const nextUrl = `/knowledge/article/${currentArticleId}`;
        if (signInBtn) {
            signInBtn.href = `/web/login?redirect=${encodeURIComponent(nextUrl)}`;
        }
        if (pushHistory && location.pathname !== nextUrl) {
            history.pushState({ articleId: currentArticleId }, "", nextUrl);
        }
        shell.classList.remove("is-mobile-open");
        window.scrollTo({ top: 0 });
    };

    // Expand deeper ancestor chain when landing directly on a nested child article
    try {
        const ancestors = JSON.parse(shell.dataset.ancestorIds || "[]");
        if (treeEl && ancestors.length > 2) {
            (async () => {
                for (const aid of ancestors.slice(1, -1)) {
                    const node = treeEl.querySelector(`.o_wk_tree_item[data-node-id="${aid}"]`);
                    if (node) {
                        await expandNode(node);
                    }
                }
                markActiveNode(currentArticleId);
            })();
        }
    } catch {
        // Ignore malformed ancestor metadata
    }

    treeEl?.addEventListener("click", (ev) => {
        const caret = ev.target.closest(".o_wk_caret_btn");
        if (caret) {
            const item = caret.closest(".o_wk_tree_item");
            if (item?.classList.contains("is-expanded")) {
                collapseNode(item);
            } else if (item) {
                expandNode(item).catch(() => {});
            }
            return;
        }
        const link = ev.target.closest(".o_wk_tree_link");
        if (link && !ev.metaKey && !ev.ctrlKey && !ev.shiftKey) {
            ev.preventDefault();
            const targetId = Number(link.dataset.articleId || 0);
            if (targetId && targetId !== currentArticleId) {
                loadArticle(targetId, true).catch(() => {
                    window.location.href = link.href;
                });
            } else {
                shell.classList.remove("is-mobile-open");
            }
        }
    });

    window.addEventListener("popstate", (ev) => {
        const match = location.pathname.match(/\/knowledge\/article\/(\d+)/);
        const aid = ev.state?.articleId || (match ? Number(match[1]) : 0);
        if (aid && aid !== currentArticleId) {
            loadArticle(aid, false).catch(() => location.reload());
        }
    });

    // Drag resize handle for desktop sidebar (200px - 576px)
    resizeHandle?.addEventListener("mousedown", (startEv) => {
        startEv.preventDefault();
        const onMove = (moveEv) => {
            const clamped = Math.max(MIN_SIDEBAR_PX, Math.min(MAX_SIDEBAR_PX, moveEv.clientX));
            document.body.style.setProperty("--wk-sidebar-width", `${clamped}px`);
        };
        const onUp = () => {
            window.removeEventListener("mousemove", onMove);
            window.removeEventListener("mouseup", onUp);
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
    });

    showSidebarBtn?.addEventListener("click", () => shell.classList.add("is-mobile-open"));
    hideSidebarBtn?.addEventListener("click", () => shell.classList.remove("is-mobile-open"));

    // Scoped subsite search modal
    let searchTimer = null;
    const renderHits = (rows) => {
        if (!searchResults) {
            return;
        }
        searchResults.innerHTML = "";
        if (!rows || !rows.length) {
            const empty = document.createElement("div");
            empty.className = "text-muted small text-center py-4";
            empty.textContent = "No matching published articles found.";
            searchResults.append(empty);
            return;
        }
        for (const row of rows) {
            const link = document.createElement("a");
            link.href = row.url || `/knowledge/article/${row.id}`;
            link.className = "o_wk_search_hit";
            const heading = document.createElement("div");
            heading.className = "fw-medium d-flex align-items-center gap-2";
            if (row.icon) {
                const emoji = document.createElement("span");
                emoji.textContent = row.icon;
                heading.append(emoji);
            }
            const nameSpan = document.createElement("span");
            nameSpan.textContent = row.name || "Untitled";
            heading.append(nameSpan);
            link.append(heading);
            if (row.root_article_name) {
                const sub = document.createElement("div");
                sub.className = "text-muted small";
                sub.textContent = row.root_article_name;
                link.append(sub);
            }
            link.addEventListener("click", (ev) => {
                ev.preventDefault();
                closeSearch();
                loadArticle(Number(row.id), true).catch(() => {
                    window.location.href = link.href;
                });
            });
            searchResults.append(link);
        }
    };

    const runSearch = async (term) => {
        const hits = await callJsonRpc("/knowledge/public/search", {
            subsite_root_id: subsiteRootId,
            search_value: term || "",
        });
        renderHits(hits);
    };

    const openSearch = () => {
        if (!searchModal) {
            return;
        }
        searchModal.classList.remove("d-none");
        if (searchInput) {
            searchInput.value = "";
            searchInput.focus();
        }
        runSearch("").catch(() => renderHits([]));
    };

    const closeSearch = () => searchModal?.classList.add("d-none");

    searchTrigger?.addEventListener("click", openSearch);
    searchBackdrop?.addEventListener("click", closeSearch);
    searchClose?.addEventListener("click", closeSearch);
    searchInput?.addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => {
            runSearch(searchInput.value).catch(() => renderHits([]));
        }, 180);
    });
    document.addEventListener("keydown", (ev) => {
        if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k" && searchModal) {
            ev.preventDefault();
            openSearch();
        } else if (ev.key === "Escape" && searchModal && !searchModal.classList.contains("d-none")) {
            closeSearch();
        }
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initPublicKnowledgeReader);
} else {
    initPublicKnowledgeReader();
}
})();
