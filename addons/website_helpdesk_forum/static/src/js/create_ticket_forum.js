// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { rpc } from "@web/core/network/rpc";

function showToast(text, tone = "success") {
    const bar = document.createElement("div");
    bar.className = `alert alert-${tone} shadow position-fixed top-0 end-0 m-3`;
    bar.style.zIndex = "1090";
    bar.textContent = text;
    document.body.appendChild(bar);
    setTimeout(() => bar.remove(), 4500);
}

function openCreateTicketModal({ forumId, postId, payload }) {
    const existing = document.getElementById("wh_forum_ticket_modal");
    if (existing) {
        existing.remove();
    }
    const backdrop = document.createElement("div");
    backdrop.id = "wh_forum_ticket_modal";
    backdrop.className = "modal fade show d-block";
    backdrop.style.backgroundColor = "rgba(33, 37, 41, 0.5)";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");

    const dialog = document.createElement("div");
    dialog.className = "modal-dialog modal-dialog-centered";
    const card = document.createElement("div");
    card.className = "modal-content rounded-3 border-0 shadow";

    const header = document.createElement("div");
    header.className = "modal-header border-0 pb-0";
    const heading = document.createElement("h4");
    heading.className = "modal-title fw-semibold";
    heading.textContent = "Create Ticket";
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "btn-close";
    closeBtn.setAttribute("aria-label", "Close");
    header.append(heading, closeBtn);

    const body = document.createElement("div");
    body.className = "modal-body pt-3";
    const titleLabel = document.createElement("label");
    titleLabel.className = "form-label";
    titleLabel.textContent = "Title";
    const titleInput = document.createElement("input");
    titleInput.type = "text";
    titleInput.className = "form-control mb-3";
    titleInput.value = payload.title || "";

    const teamLabel = document.createElement("label");
    teamLabel.className = "form-label";
    teamLabel.textContent = "Helpdesk Team";
    const teamSelect = document.createElement("select");
    teamSelect.className = "form-select";
    for (const tm of payload.teams || []) {
        const opt = document.createElement("option");
        opt.value = String(tm.id);
        opt.textContent = tm.name;
        teamSelect.appendChild(opt);
    }
    body.append(titleLabel, titleInput, teamLabel, teamSelect);

    const footer = document.createElement("div");
    footer.className = "modal-footer border-0 justify-content-start gap-2 pt-2";
    const btnOpen = document.createElement("button");
    btnOpen.type = "button";
    btnOpen.className = "btn o_wh_btn_plum";
    btnOpen.textContent = "Create & View Ticket";
    const btnStay = document.createElement("button");
    btnStay.type = "button";
    btnStay.className = "btn o_wh_btn_sand";
    btnStay.textContent = "Create Ticket";
    const btnCancel = document.createElement("button");
    btnCancel.type = "button";
    btnCancel.className = "btn o_wh_btn_sand";
    btnCancel.textContent = "Discard";
    footer.append(btnOpen, btnStay, btnCancel);

    card.append(header, body, footer);
    dialog.appendChild(card);
    backdrop.appendChild(dialog);
    document.body.appendChild(backdrop);

    const dismiss = () => backdrop.remove();
    closeBtn.addEventListener("click", dismiss);
    btnCancel.addEventListener("click", dismiss);
    backdrop.addEventListener("click", (ev) => {
        if (ev.target === backdrop) {
            dismiss();
        }
    });

    const submit = async (openAfter) => {
        btnOpen.disabled = true;
        btnStay.disabled = true;
        try {
            const res = await rpc("/web/dataset/call_kw/forum.forum/create_ticket", {
                model: "forum.forum",
                method: "create_ticket",
                args: [Number(postId), { name: titleInput.value.trim(), team_id: Number(teamSelect.value), description: payload.content || "" }],
                kwargs: { context: { forum_id: Number(forumId) } },
            });
            dismiss();
            showToast(`Created ticket #${res.ticket_ref}.`);
            if (openAfter && res.url) {
                window.open(res.url, "_blank", "noopener");
            }
        } catch (err) {
            btnOpen.disabled = false;
            btnStay.disabled = false;
            showToast(err?.message || "Unable to create ticket.", "danger");
        }
    };

    btnOpen.addEventListener("click", () => submit(true));
    btnStay.addEventListener("click", () => submit(false));
    titleInput.focus();
}

document.addEventListener("click", async (ev) => {
    const trigger = ev.target.closest(".create_ticket_forum");
    if (!trigger) {
        return;
    }
    ev.preventDefault();
    const fetchUrl = trigger.dataset.fetchUrl;
    if (!fetchUrl) {
        return;
    }
    try {
        const payload = await rpc(fetchUrl, {});
        openCreateTicketModal({
            forumId: trigger.dataset.forumId,
            postId: trigger.dataset.postId,
            payload,
        });
    } catch {
        showToast("Could not load forum details for ticket creation.", "danger");
    }
});
