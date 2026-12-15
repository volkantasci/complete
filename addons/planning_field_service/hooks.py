# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only


def _ref(env, xmlid):
    record = env.ref(xmlid, raise_if_not_found=False)
    return record.sudo() if record else record


def post_init_hook(env):
    company_model = env["res.company"].sudo()
    confirmation_template = _ref(
        env, "planning_field_service.mail_template_data_intervention_details"
    )
    if confirmation_template:
        company_model.search([]).write(
            {"field_service_confirmation_mail_template_id": confirmation_template.id}
        )
    env["planning.analysis.report"].sudo().init()
    rating_group = _ref(env, "planning.group_field_service_allow_customer_ratings")
    rating_template = _ref(env, "planning_field_service.mail_template_rating_request")
    if rating_group and rating_template:
        env["ir.config_parameter"].sudo().set_str(
            "planning_field_service.rating_shift_request_mail_template_id",
            str(rating_template.id),
        )


def uninstall_hook(env):
    planning_menu = _ref(env, "planning.planning_menu_planning")
    if planning_menu:
        for xmlid in (
            "planning.planning_menu_my_planning",
            "planning.planning_menu_all_planning",
        ):
            menu = _ref(env, xmlid)
            if menu:
                menu.write({"parent_id": planning_menu.id})
    for xmlid in (
        "planning_field_service.planning_field_service_menu_my",
        "planning_field_service.planning_field_service_menu_all",
    ):
        extra = _ref(env, xmlid)
        if extra:
            extra.unlink()
    user_group = _ref(env, "planning.group_planning_user")
    if user_group:
        user_group.write({"name": "User"})
    env["ir.config_parameter"].sudo().search(
        [("key", "=", "planning_field_service.rating_shift_request_mail_template_id")]
    ).unlink()
