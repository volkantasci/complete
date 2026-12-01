# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""Built-in Knowledge gallery template categories and template definitions."""

import json

BUILTIN_TEMPLATE_CATEGORIES = [
    ("productivity", "Productivity", 10),
    ("sales", "Sales", 20),
    ("marketing", "Marketing", 30),
    ("company", "Company Organization", 40),
    ("product", "Product Management", 50),
]


def _embedded_view_html(action_xmlid, view_type, display_name):
    props = json.dumps(
        {
            "viewProps": {
                "actionXmlId": action_xmlid,
                "viewType": view_type,
                "displayName": display_name,
                "context": {"default_is_article_item": True},
            }
        }
    )
    return f"<div data-embedded='view' data-embedded-props='{props}'></div>"


def get_builtin_templates():
    """Return structured built-in templates grouped by category key."""
    return [
        # Productivity
        {
            "category": "productivity",
            "seq": 10,
            "icon": "\U0001f4dd",
            "name": "Meeting Minutes",
            "desc": "Capture meeting agendas, attendees, decisions, and next actions.",
            "body": (
                "<h1>Meeting Minutes</h1>"
                "<p>Record the meeting date, facilitator, and attendees before "
                "covering agenda topics.</p>"
                "<h2>Agenda</h2><ul>"
                "<li>Review active milestones and open blockers</li>"
                "<li>Align on upcoming deliverables</li>"
                "<li>Confirm owners and follow-up dates</li>"
                "</ul><h2>Decisions &amp; Action Items</h2>"
                "<ul class='o_checklist'><li>Share summary with stakeholders</li>"
                "<li>Book next review session</li></ul>"
            ),
        },
        {
            "category": "productivity",
            "seq": 20,
            "icon": "\U0001f4c5",
            "name": "Personal Organizer",
            "desc": "Plan weekly priorities, focus goals, and daily notes in one private hub.",
            "body": (
                "<h1>Personal Organizer</h1>"
                "<p>Track weekly focus items, reminders, and quick working notes.</p>"
                "<h2>This Week's Priorities</h2><ul class='o_checklist'>"
                "<li>Finish highest-impact project milestone</li>"
                "<li>Clear pending reviews and follow-ups</li>"
                "<li>Outline next week's priorities</li></ul>"
                "<h2>Quick Notes</h2>"
                "<p>Collect links, ideas, and daily takeaways here.</p>"
            ),
        },
        {
            "category": "productivity",
            "seq": 30,
            "icon": "\u2705",
            "name": "Shared To-Do List",
            "desc": "Coordinate shared team tasks across Kanban stages with properties.",
            "body": (
                "<h1>Shared To-Do List</h1>"
                "<p>Track shared team action items across workflow stages.</p>"
                + _embedded_view_html(
                    "knowledge.knowledge_article_item_action_stages",
                    "kanban",
                    "All Tasks",
                )
            ),
        },
        # Sales
        {
            "category": "sales",
            "seq": 10,
            "icon": "\U0001f4d8",
            "name": "Sales Playbook",
            "desc": "Standardize discovery questions, demo flows, and reusable email snippets.",
            "body": (
                "<h1>Sales Playbook</h1>"
                "<p>Reference guide for qualification calls, demos, and closing handoffs.</p>"
                "<h2>Discovery Questions</h2><ul>"
                "<li>Which manual processes slow down your team today?</li>"
                "<li>Who depends on this workflow daily?</li>"
                "<li>What outcomes define success within the first quarter?</li></ul>"
                "<h2>Follow-Up Snippet</h2>"
                "<div data-embedded='clipboard' data-oe-protected='true'>"
                "<div data-embedded-editable='clipboardContent'>"
                "<p><strong>Thanks for connecting today.</strong> "
                "Here is a brief recap and proposed next steps.</p>"
                "</div></div>"
            ),
        },
        {
            "category": "sales",
            "seq": 20,
            "icon": "\U0001f91d",
            "name": "Account Management",
            "desc": "Track key customer contacts, renewal timelines, and quarterly review notes.",
            "body": (
                "<h1>Account Management</h1>"
                "<p>Centralize stakeholder contacts, objectives, and account health checkups.</p>"
                "<h2>Key Stakeholders</h2>"
                "<p>Document executive sponsors and technical champions.</p>"
                "<h2>Quarterly Review Notes</h2>"
                "<p>Summarize adoption milestones and expansion plans.</p>"
            ),
        },
        {
            "category": "sales",
            "seq": 30,
            "icon": "\U0001f3e1",
            "name": "Product Catalog",
            "desc": "Showcase structured product cards with comparison properties and an outline.",
            "body": (
                "<h1>Product Catalog</h1><hr/>"
                "<div data-embedded='tableOfContent'></div>"
                "<h2>Available Models</h2>"
                + _embedded_view_html(
                    "knowledge.knowledge_article_item_action",
                    "kanban",
                    "Available Models",
                )
                + "<h2>Selection Guide</h2>"
                "<p>Compare dimensions, availability, and pricing to match buyer needs.</p>"
            ),
        },
        # Marketing
        {
            "category": "marketing",
            "seq": 10,
            "icon": "\U0001f3a8",
            "name": "Brand Assets",
            "desc": "Share approved visual identity rules, palettes, and tone guidelines.",
            "body": (
                "<h1>Brand Assets</h1>"
                "<p>Official reference for logos, typography, color contrast, and voice.</p>"
                "<h2>Visual Identity</h2>"
                "<p>Apply brand colors and spacing consistently across channels.</p>"
                "<h2>Voice &amp; Tone</h2>"
                "<p>Keep messaging concise, clear, and customer-focused.</p>"
            ),
        },
        {
            "category": "marketing",
            "seq": 20,
            "icon": "\u2728",
            "name": "Marketing Campaign Brief",
            "desc": "Outline campaign goals, audience segments, creative deliverables, and KPIs.",
            "body": (
                "<h1>Marketing Campaign Brief</h1>"
                "<h2>Objectives</h2>"
                "<p>Define target reach, engagement, and conversion benchmarks.</p>"
                "<h2>Schedule &amp; Channels</h2>"
                "<p>Coordinate email, web, and social launch milestones.</p>"
            ),
        },
        {
            "category": "marketing",
            "seq": 30,
            "icon": "\U0001f464",
            "name": "Customer Personas",
            "desc": "Document buyer roles, daily friction points, and evaluation criteria.",
            "body": (
                "<h1>Customer Personas</h1>"
                "<h2>Primary Segments</h2>"
                "<p>Capture key responsibilities, goals, and buying triggers.</p>"
            ),
        },
        # Company Organization
        {
            "category": "company",
            "seq": 10,
            "icon": "\U0001f48c",
            "name": "Company Newsletter",
            "desc": "Publish monthly milestones, team introductions, and upcoming internal events.",
            "body": (
                "<h1>Company Newsletter</h1>"
                "<h2>Monthly Highlights</h2>"
                "<p>Celebrate launches, customer milestones, and team wins.</p>"
                "<h2>Upcoming Dates</h2>"
                "<p>Share town halls, demos, and company events.</p>"
            ),
        },
        {
            "category": "company",
            "seq": 20,
            "icon": "\U0001f4bc",
            "name": "HR FAQ",
            "desc": "Provide searchable answers on leave policies, onboarding, and perks.",
            "body": (
                "<h1>HR FAQ</h1>"
                "<p>Quick answers for common workplace and administrative questions.</p>"
                "<div data-embedded='foldableSection' "
                "data-embedded-props='{\"isOpen\":true}' data-oe-protected='true'>"
                "<div data-embedded-editable='title'>"
                "<p>How do I submit time off?</p></div>"
                "<div data-embedded-editable='content'>"
                "<p>Submit leave requests in the Time Off app ahead of your planned dates.</p>"
                "</div></div>"
            ),
        },
        {
            "category": "company",
            "seq": 30,
            "icon": "\U0001f635",
            "name": "Post-mortem",
            "desc": "Run blameless incident retrospectives covering impact, root cause, and fixes.",
            "body": (
                "<h1>Post-mortem</h1>"
                "<h2>Incident Overview</h2>"
                "<p>Record duration, affected services, and customer impact.</p>"
                "<h2>Root Cause &amp; Safeguards</h2>"
                "<p>Detail contributing factors and scheduled preventative work.</p>"
            ),
        },
        # Product Management
        {
            "category": "product",
            "seq": 10,
            "icon": "\U0001f3c3",
            "name": "Sprint Calendar",
            "desc": "Align sprint ceremonies, freeze windows, and release checkpoints.",
            "body": (
                "<h1>Sprint Calendar</h1>"
                "<h2>Iteration Cadence</h2>"
                "<p>Track planning, review, and retrospective dates.</p>"
            ),
        },
        {
            "category": "product",
            "seq": 20,
            "icon": "\U0001f4bb",
            "name": "Release Notes",
            "desc": "Summarize new features, UX refinements, and bug fixes for every release.",
            "body": (
                "<h1>Release Notes</h1>"
                "<h2>Highlights</h2>"
                "<p>Present major additions and workflow upgrades.</p>"
                "<h2>Fixes</h2>"
                "<p>List stability improvements and resolved issues.</p>"
            ),
        },
        {
            "category": "product",
            "seq": 30,
            "icon": "\u270d\ufe0f",
            "name": "Software Specification",
            "desc": "Capture problem statements, data models, security rules, and rollout plans.",
            "body": (
                "<h1>Software Specification</h1>"
                "<h2>Goals &amp; Scope</h2>"
                "<p>Clarify requirements, constraints, and acceptance criteria.</p>"
                "<h2>Architecture</h2>"
                "<p>Describe schema updates, API contracts, and migration steps.</p>"
            ),
        },
    ]


def seed_builtin_templates(env):
    """Idempotently populate the built-in Template Gallery categories and templates."""
    Category = env["knowledge.article.template.category"].sudo()
    Article = (
        env["knowledge.article"]
        .sudo()
        .with_context(tracking_disable=True, mail_create_nosubscribe=True)
    )

    cat_map = {}
    for key, label, seq in BUILTIN_TEMPLATE_CATEGORIES:
        rec = Category.search([("name", "=", label)], limit=1)
        if not rec:
            rec = Category.create({"name": label, "sequence": seq})
        cat_map[key] = rec

    for tpl in get_builtin_templates():
        cat = cat_map[tpl["category"]]
        existing = Article.search(
            [("is_template", "=", True), ("template_name", "=", tpl["name"])],
            limit=1,
        )
        if existing:
            continue
        Article.create(
            {
                "is_template": True,
                "template_category_id": cat.id,
                "template_sequence": tpl["seq"],
                "icon": tpl["icon"],
                "template_name": tpl["name"],
                "name": tpl["name"],
                "template_description": tpl["desc"],
                "template_body": tpl["body"],
            }
        )
