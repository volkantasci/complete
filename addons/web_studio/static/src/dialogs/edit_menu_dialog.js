// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

function flattenTree(node, depth = 0, out = []) {
    if (!node) {
        return out;
    }
    out.push({
        id: node.id,
        name: node.name,
        parentId: node.parentId || null,
        depth,
        isRoot: depth === 0,
    });
    for (const child of node.children || []) {
        flattenTree(child, depth + 1, out);
    }
    return out;
}

function cloneMenuTree(menuNode, parentId = null) {
    return {
        id: menuNode.id,
        name: menuNode.name,
        parentId,
        children: (menuNode.childrenTree || []).map((c) => cloneMenuTree(c, menuNode.id)),
    };
}

function findAndRemove(node, targetId) {
    const idx = node.children.findIndex((c) => c.id === targetId);
    if (idx >= 0) {
        return node.children.splice(idx, 1)[0];
    }
    for (const child of node.children) {
        const found = findAndRemove(child, targetId);
        if (found) {
            return found;
        }
    }
    return null;
}

function findNode(node, targetId) {
    if (node.id === targetId) {
        return node;
    }
    for (const child of node.children) {
        const found = findNode(child, targetId);
        if (found) {
            return found;
        }
    }
    return null;
}

function collectMoves(node, moves = {}) {
    node.children.forEach((child, idx) => {
        moves[child.id] = {
            parent_menu_id: node.id,
            sequence: (idx + 1) * 10,
        };
        collectMoves(child, moves);
    });
    return moves;
}

export class NewMenuDialog extends Component {
    static template = "web_studio.NewMenuDialog";
    static components = { Dialog };

    props = useProps({
        parentMenuId: t.number(),
        onCreated: t.function().optional(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            name: "",
            choice: "new",
            modelId: "",
            models: [],
            saving: false,
        });
        onWillStart(async () => {
            this.state.models = await this.orm.searchRead(
                "ir.model",
                [["transient", "=", false]],
                ["id", "name", "model"],
                { order: "name asc" }
            );
        });
    }

    get canSubmit() {
        if (!(this.state.name || "").trim()) {
            return false;
        }
        if (this.state.choice === "existing") {
            return Boolean(this.state.modelId);
        }
        return true;
    }

    onNameInput(ev) {
        this.state.name = ev.target.value;
    }

    setChoice(val) {
        this.state.choice = val;
    }

    onModelChange(ev) {
        this.state.modelId = ev.target.value;
    }

    async onSubmit() {
        this.state.saving = true;
        try {
            const res = await rpc("/web_studio/create_new_menu", {
                menu_name: this.state.name.trim(),
                parent_menu_id: this.props.parentMenuId,
                model_choice: this.state.choice,
                model_id: this.state.choice === "existing" ? Number(this.state.modelId) : false,
            });
            if (this.props.onCreated) {
                await this.props.onCreated(res);
            }
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}

export class EditMenuDialog extends Component {
    static template = "web_studio.EditMenuDialog";
    static components = { Dialog };

    props = useProps({
        rootMenuId: t.number(),
        onSaved: t.function().optional(),
        close: t.function(),
    });

    setup() {
        this.menu = useService("menu");
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");

        const rawTree = this.menu.getMenuAsTree(this.props.rootMenuId);
        this.state = proxy({
            tree: rawTree ? cloneMenuTree(rawTree) : { id: this.props.rootMenuId, name: "App", children: [] },
            deletedIds: [],
            dragId: null,
            dragStartX: 0,
            saving: false,
            rev: 0,
        });
    }

    get flatRows() {
        void this.state.rev;
        return flattenTree(this.state.tree, 0, []);
    }

    onDragStart(row, ev) {
        if (row.isRoot) {
            return;
        }
        this.state.dragId = row.id;
        this.state.dragStartX = ev.clientX || 0;
        if (ev.dataTransfer) {
            ev.dataTransfer.effectAllowed = "move";
            ev.dataTransfer.setData("text/plain", String(row.id));
        }
    }

    onDragOver(row, ev) {
        if (ev.dataTransfer) {
            ev.dataTransfer.dropEffect = "move";
        }
    }

    onDrop(targetRow, ev) {
        const srcId = this.state.dragId;
        this.state.dragId = null;
        if (!srcId || srcId === targetRow.id) {
            return;
        }
        const srcNode = findNode(this.state.tree, srcId);
        if (!srcNode || findNode(srcNode, targetRow.id)) {
            return;
        }
        const removed = findAndRemove(this.state.tree, srcId);
        if (!removed) {
            return;
        }
        const deltaX = (ev.clientX || 0) - this.state.dragStartX;
        const nestInside = (deltaX > 28 && targetRow.depth < 4) || targetRow.isRoot;
        if (nestInside) {
            const dstNode = findNode(this.state.tree, targetRow.id);
            if (dstNode) {
                removed.parentId = dstNode.id;
                dstNode.children.push(removed);
            }
        } else {
            const parentNode = findNode(this.state.tree, targetRow.parentId || this.state.tree.id);
            if (parentNode) {
                const insertIdx = parentNode.children.findIndex((c) => c.id === targetRow.id);
                removed.parentId = parentNode.id;
                parentNode.children.splice(insertIdx >= 0 ? insertIdx + 1 : parentNode.children.length, 0, removed);
            }
        }
        this.state.rev += 1;
    }

    async onEditRow(row) {
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: row.name,
                res_model: "ir.ui.menu",
                res_id: row.id,
                views: [[false, "form"]],
                target: "new",
                context: { studio: true },
            },
            {
                onClose: async () => {
                    await this.menu.reload();
                    const updated = this.menu.getMenuAsTree(this.props.rootMenuId);
                    if (updated) {
                        this.state.tree = cloneMenuTree(updated);
                        this.state.rev += 1;
                    }
                },
            }
        );
    }

    onDeleteRow(row) {
        if (row.isRoot) {
            return;
        }
        const removed = findAndRemove(this.state.tree, row.id);
        if (removed) {
            this.state.deletedIds.push(row.id);
            this.state.rev += 1;
        }
    }

    onNewMenu() {
        this.dialog.add(NewMenuDialog, {
            parentMenuId: this.props.rootMenuId,
            onCreated: async () => {
                await this.menu.reload();
                const updated = this.menu.getMenuAsTree(this.props.rootMenuId);
                if (updated) {
                    this.state.tree = cloneMenuTree(updated);
                    this.state.rev += 1;
                }
            },
        });
    }

    async onConfirm() {
        this.state.saving = true;
        try {
            const moves = collectMoves(this.state.tree, {});
            await this.orm.call("ir.ui.menu", "customize", [moves, this.state.deletedIds]);
            if (this.props.onSaved) {
                await this.props.onSaved();
            }
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}
