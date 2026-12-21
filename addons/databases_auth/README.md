# Databases SaaS Autoconnect

Optional OAuth2 single sign-on support for the Databases application.

## Scope

- Stores each local user's remote SSO identifier.
- Exposes `/databases/auth` with fragment-to-query handling, signed state,
  per-user token validation, configured provider tokeninfo verification,
  database UUID audience check and email verification.
- Propagates the local SSO identifier to remote database users through the
  Databases API client.
- Reads an optional administrator-configured provider URL from
  `databases_auth.oauth_provider_url`; when unset Connect falls back to the
  direct database URL.

## Screenshots

- [Databases User Tab](../../docs/assets/databases/databases_user_tab.png)

## Provenance

Spec package: 038-wave-d10-compliance-imports-saas. The provenance record is
maintained by the slice orchestrator at `provenance/databases_auth.yaml`.

## Tests

```
make test MODULES=databases_auth
```
