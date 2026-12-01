# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from lxml import html as lxml_html
from odoo.exceptions import UserError


def pre_init_knowledge(env):
    """Ensure the host libxml2 build can parse 4-byte UTF-8 emojis inside HTML."""
    sample = "<p>\U0001f44b</p>"
    try:
        parsed = lxml_html.fromstring(sample)
        text = parsed.text_content()
    except Exception as exc:
        raise UserError(
            "Knowledge requires an XML/HTML parser supporting 4-byte Unicode emoji characters."
        ) from exc
    if "\U0001f44b" not in text:
        raise UserError(
            "Knowledge cannot be installed because the host HTML parser "
            "drops 4-byte emoji characters."
        )


def _init_private_article_per_user(env):
    """Seed built-in templates and generate Private welcome articles for internal users."""
    from .models.template_seeds import seed_builtin_templates

    seed_builtin_templates(env)
    internal_users = (
        env["res.users"]
        .with_context(active_test=True)
        .search([("share", "=", False), ("active", "=", True)])
    )
    if internal_users:
        internal_users._generate_tutorial_articles()


def _uninstall_knowledge(env):
    """Drop custom PostgreSQL full-text search artifacts created by Knowledge."""
    env.cr.execute("DROP INDEX IF EXISTS knowledge_article__body_index")
    env.cr.execute("DROP TEXT SEARCH CONFIGURATION IF EXISTS knowledge_config")
    env.cr.execute("DROP TEXT SEARCH DICTIONARY IF EXISTS knowledge_dictionary")
