# PoS Preparation Display Restaurant

Kitchen Display bridge linking restaurant tables and courses with Complete's Preparation Display.

- **Dependencies:** `pos_restaurant`, `pos_enterprise`
- **Auto-Install:** Yes
- **License:** AGPL-3

## Scope

- Activates the **Kitchen Display** top-level menu entry after install.
- Groups preparation cards by table and course, showing guest counts and an amber **Pending** badge for unfired courses.
- Pairs multi-card tables with shared colour tints and tracks course firing, table transfer, split-bill stage inheritance and internal-note history.
- Seeds a default restaurant Kitchen Display (`To cook`, `Ready`, `Completed`) when the restaurant onboarding config already exists.

## Tests

```
make test MODULES=pos_restaurant_preparation_display
```
