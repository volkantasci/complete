// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, signal, t, useProps } from "@odoo/owl";
import { Plugin } from "@html_editor/plugin";
import { MAIN_PLUGINS } from "@html_editor/plugin_sets";
import { withSequence } from "@html_editor/utils/resource";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

class InsertAppointmentLinkDialog extends Component {
    static template = "appointment.InsertAppointmentLinkDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        onInsert: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.appointmentTypes = signal([]);
        this.selectedId = signal("");
        this.label = signal(_t("Schedule an Appointment"));
        this.title = _t("Insert Appointment Link");
        onWillStart(async () => {
            const types = await this.orm.searchRead(
                "appointment.type",
                [["active", "=", true]],
                ["id", "name"],
                { order: "sequence, id" }
            );
            this.appointmentTypes.set(types || []);
            if (types && types.length) {
                this.selectedId.set(String(types[0].id));
                this.label.set(types[0].name);
            }
        });
    }

    onTypeChange(ev) {
        const idStr = ev.target.value;
        this.selectedId.set(idStr);
        const found = this.appointmentTypes().find((item) => String(item.id) === idStr);
        if (found) {
            this.label.set(found.name);
        }
    }

    onLabelInput(ev) {
        this.label.set(ev.target.value);
    }

    async onConfirm() {
        const typeId = parseInt(this.selectedId(), 10);
        if (!typeId) {
            return;
        }
        const [inviteId] = await this.orm.create("appointment.invite", [
            { appointment_type_ids: [[6, 0, [typeId]]] },
        ]);
        const [invite] = await this.orm.read("appointment.invite", [inviteId], ["book_url"]);
        if (invite?.book_url) {
            this.props.onInsert(invite.book_url, this.label() || _t("Book an Appointment"));
        }
        this.props.close();
    }
}

export class AppointmentPowerboxPlugin extends Plugin {
    static id = "appointment";
    static dependencies = ["dom", "history", "dialog"];
    resources = {
        user_commands: [
            {
                id: "insertAppointmentLink",
                title: _t("Appointment"),
                description: _t("Insert a shareable booking link"),
                icon: "calendar_today",
                run: this.openInsertDialog.bind(this),
            },
        ],
        powerbox_items: [
            withSequence(60, {
                categoryId: "navigation",
                commandId: "insertAppointmentLink",
                keywords: [_t("appointment"), _t("booking"), _t("schedule"), _t("calendar")],
            }),
        ],
    };

    openInsertDialog() {
        this.dependencies.dialog.addDialog(InsertAppointmentLinkDialog, {
            onInsert: (url, label) => {
                const anchor = this.document.createElement("a");
                anchor.setAttribute("href", url);
                anchor.textContent = label;
                this.dependencies.dom.insert(anchor);
                this.dependencies.history.addStep();
            },
        });
    }
}

MAIN_PLUGINS.push(AppointmentPowerboxPlugin);
