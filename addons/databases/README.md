# Databases

Self-hosted client database fleet management on top of community Project.

## Scope

- Database projects with hosting type, normalized URL, API login and a masked
  API key stored outside standard ORM field exposure.
- On-demand and scheduled synchronization using the standard JSON-2 endpoint
  with graceful XML-RPC fallback.
- Bulk Invite Users / Remove Users wizards and a user profile Databases tab with
  a guarded Revoke all access action.
- Databases settings for a project template, optional SaaS SSO auto-login,
  optional self-hosted fleet registry URL/API key, and no vendor links.
- The **Settings** row action on the Databases list is handled in the web
  client: it opens the database project form directly with the Database tab
  available and a list-aware pager that moves to the previous and next
  database in the current list, while keeping new-window targets. The server
  open-self action remains for compatibility, and the action stays restricted
  to the Databases Administrator group.

## Screenshots

- [Databases Fleet](../../docs/assets/databases/databases_list.png)
- [Database Project Form](../../docs/assets/databases/databases_form.png)
- [Databases Settings Form with List Pager](../../docs/assets/databases/databases_settings_form.png)
- [Databases Settings Form Dark](../../docs/assets/databases/databases_settings_form_dark.png)
- [Databases Settings Form Mobile](../../docs/assets/databases/databases_settings_form_mobile.png)
- [Invite Users Wizard](../../docs/assets/databases/invite_users_wizard.png)
- [User Databases Tab](../../docs/assets/databases/databases_user_tab.png)
- [Databases Fleet Dark](../../docs/assets/databases/databases_list_dark.png)
- [Databases Fleet Mobile](../../docs/assets/databases/databases_list_mobile.png)

## Provenance

Spec package: 038-wave-d10-compliance-imports-saas. The provenance record is
maintained by the slice orchestrator at `provenance/databases.yaml`.

## Tests

```
make test MODULES=databases
```

The browser tests exercise the Settings row action, the list-aware form pager
(previous and next database moves), new-window handling, anchor prevention and
the Databases Administrator group restriction. The on-demand screenshot test
is skipped unless `DATABASES_SCREENS` is set:

```
podman compose --env-file docker/versions.env --env-file docker/.env -f docker/compose.yaml run --rm -e DATABASES_SCREENS=1 -v "$PWD/.cache/databases_screens:/mnt/shots" odoo odoo -d test_databases -i databases --test-tags databases_screens --screenshots /mnt/shots --stop-after-init
```
