import {animationFrame, click, expect, test} from "@odoo/hoot";
import {defineModels, fields, models, mountView} from "@web/../tests/web_test_helpers";
import {defineMailModels} from "@mail/../tests/mail_test_helpers";
import {queryAllTexts, waitFor} from "@odoo/hoot-dom";

class MainElement extends models.Model {
    _name = "main.element";

    name = fields.Char();

    _views = {
        kanban: `
            <kanban js_class="reconcile">
                <templates>
                    <t t-name="card">
                        <div class="o_kanban_record_title" t-att-data-id="record.name.raw_value"><field name="name"/></div>
                    </t>
                </templates>
            </kanban>
        `,
        form: `
            <form>
                <group><field name="id"/><field name="name"/></group>
            </form>
        `,
    };
    _records = [
        {id: 1, name: "value 1"},
        {id: 2, name: "value 2"},
    ];
}

defineModels([MainElement]);
// As we use mail as a dependancy, we need to declare models.
defineMailModels();

test("Check Kanban View", async () => {
    await mountView({
        type: "kanban",
        resIds: [1, 2],
        resModel: "main.element",
    });
    expect(".o_kanban_record .o_kanban_record_title").toHaveCount(2);
    expect(queryAllTexts(".o_kanban_record .o_kanban_record_title")).toEqual([
        "value 1",
        "value 2",
    ]);
    // Odoo 20: the controller selects the first line once mounted (the model
    // sends no "update" after its load, see the controller).
    const selected =
        ".o_kanban_record.o_kanban_record_reconcile_oca_selected .o_kanban_record_title";
    const form = ".o_account_reconcile_oca_info .o_form_view";
    await waitFor(`${form} .o_field_widget[name='id']:contains(1)`);
    expect(form).toHaveCount(1);
    expect(queryAllTexts(selected)).toEqual(["value 1"]);
    expect(`${form} .o_field_widget[name='name'] input`).toHaveValue("value 1");
    expect(`${form} .o_field_widget[name='id']`).toHaveText("1");
    // Clicking the line already selected keeps it: still exactly one form,
    // still showing the same line.
    await click(".o_kanban_record .o_kanban_record_title[data-id='value 1']");
    await animationFrame();
    await waitFor(`${form} .o_field_widget[name='id']:contains(1)`);
    expect(form).toHaveCount(1);
    expect(queryAllTexts(selected)).toEqual(["value 1"]);
    expect(`${form} .o_field_widget[name='name'] input`).toHaveValue("value 1");
    // Clicking the second line selects it: the one form now shows that line.
    await click(".o_kanban_record .o_kanban_record_title[data-id='value 2']");
    // The form of the new line loads asynchronously: wait for it.
    await waitFor(`${form} .o_field_widget[name='id']:contains(2)`);
    expect(queryAllTexts(selected)).toEqual(["value 2"]);
    expect(form).toHaveCount(1);
    expect(`${form} .o_field_widget[name='name'] input`).toHaveValue("value 2");
    expect(`${form} .o_field_widget[name='id']`).toHaveText("2");
});
