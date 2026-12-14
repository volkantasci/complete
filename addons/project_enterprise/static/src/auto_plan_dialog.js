// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { _t } from "@web/core/l10n/translation";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";

/**
 * The plan selection dialog extended with an **Auto Plan** action (Alt+K):
 * instead of placing one record by hand, it hands the whole unscheduled set
 * over to the topological scheduler on the server.
 */
export class SelectCreateAutoPlanDialog
    extends SelectCreateDialog {
    static template =
        "project_enterprise.SelectCreateAutoPlanDialog";

    setup() {
        super.setup(...arguments);
        useHotkey("alt+k", () => this.onAutoPlanClick());
    }

    onAutoPlanClick() {
        if (this.busy || !this.props.onAutoPlan) {
            return;
        }
        const selectedIds = [...(this.state?.resIds || [])];
        this.executeOnceAndClose(() => this.props.onAutoPlan(selectedIds));
    }
}

SelectCreateAutoPlanDialog.displayName = _t("Auto Plan");