# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Salary Configurator",
    "version": "20.0.1.0.0",
    "category": "Human Resources",
    "summary": (
        "Gross-net salary calculator, salary offers, and the public "
        "salary configurator portal"
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "hr_sign",
        "http_routing",
        "hr_recruitment",
        "sign",
        "hr_payroll",
    ],
    "data": [
        "security/ir.access.csv",
        "data/hr_contract_salary_data.xml",
        "data/hr_contract_salary_cron_data.xml",
        "report/hr_contract_recruitment_report_views.xml",
        "views/hr_contract_salary_config_views.xml",
        "views/hr_contract_salary_offer_views.xml",
        "views/sign_template_views.xml",
        "views/salary_package_templates.xml",
        "views/hr_contract_salary_menus.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "hr_contract_salary/static/src/js/select_menu.js",
            "hr_contract_salary/static/src/js/salary_package.js",
            "hr_contract_salary/static/src/scss/salary_package.scss",
            "hr_contract_salary/static/src/xml/resume_sidebar.xml",
            "hr_contract_salary/static/src/xml/brut2net_modal.xml",
            "hr_contract_salary/static/src/xml/select_menu_wrapper_template.xml",
        ],
        "web.assets_backend": [
            "hr_contract_salary/static/src/backend/**/*",
        ],
        "web.assets_web_dark": [
            "hr_contract_salary/static/src/scss/salary_package.dark.scss",
        ],
        "web.assets_backend_lazy_dark": [
            "hr_contract_salary/static/src/scss/salary_package.dark.scss",
        ],
    },
    "installable": True,
    "auto_install": False,
    "application": False,
}
