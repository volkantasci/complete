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

## Screenshots

- [Databases Fleet](../../docs/assets/databases/databases_list.png)
- [Database Project Form](../../docs/assets/databases/databases_form.png)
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
