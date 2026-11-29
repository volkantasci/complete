import {ListRenderer, listRendererProps} from "@web/views/list/list_renderer";
import {t, useProps} from "@odoo/owl";

export class ReconcileMoveLineRenderer extends ListRenderer {
    props = useProps({
        ...listRendererProps,
        parentRecord: t.object().optional(),
        parentField: t.string().optional(),
    });

    getRowClass(record) {
        var classes = super.getRowClass(record);
        if (
            this.props.parentRecord.data.reconcile_data_info.counterparts.includes(
                record.resId
            )
        ) {
            classes += " o_field_account_reconcile_oca_move_line_selected table-info";
        }
        return classes;
    }
}
