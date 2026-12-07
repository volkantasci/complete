# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Shared domain, scheduling, event-routing, and webhook validation helpers."""
from __future__ import annotations

from ast import literal_eval
from datetime import UTC, datetime
from typing import Any

from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError

RESTRICTED_ADMIN_GROUPS: frozenset[str] = frozenset({
    "base.group_system",
    "base.group_erp_manager",
})

UNIT_TO_HOURS: dict[str, int] = {
    "hours": 1,
    "days": 24,
    "weeks": 168,
    "months": 720,
}

INTERVAL_UNIT_SELECTION: list[tuple[str, str]] = [
    ("hours", "Hours"),
    ("days", "Days"),
    ("weeks", "Weeks"),
    ("months", "Months"),
]

DEDUP_ALLOWED_TYPES: frozenset[str] = frozenset({
    "char",
    "integer",
    "many2one",
    "text",
    "selection",
})

DATE_ALLOWED_TYPES: frozenset[str] = frozenset({"date", "datetime"})

CAMPAIGN_COORD_KEYS: frozenset[str] = frozenset({
    "trigger",
    "trigger_flag",
    "reply_trigger",
    "reply_trigger_flag",
})

ACTIVITY_COORD_KEYS: frozenset[str] = frozenset({
    "trigger",
    "delay",
    "activity",
    "flag",
    "yes_branch_flag",
    "no_branch_flag",
})

MAIL_INTERACTION_TRIGGERS: frozenset[str] = frozenset({
    "mail_open",
    "mail_not_open",
    "mail_reply",
    "mail_not_reply",
    "mail_click",
    "mail_not_click",
    "mail_bounce",
})

NEGATIVE_TO_POSITIVE_TRIGGER: dict[str, str] = {
    "mail_not_open": "mail_open",
    "mail_not_click": "mail_click",
    "mail_not_reply": "mail_reply",
}

IMPLIED_TRIGGER_MAP: dict[str, tuple[str, ...]] = {
    "mail_open": ("mail_open",),
    "mail_click": ("mail_open", "mail_click"),
    "mail_reply": ("mail_open", "mail_click", "mail_reply"),
    "mail_bounce": ("mail_bounce",),
}

OPPOSITE_CANCEL_MAP: dict[str, tuple[str, ...]] = {
    "mail_open": ("mail_not_open",),
    "mail_click": ("mail_not_open", "mail_not_click"),
    "mail_reply": ("mail_not_open", "mail_not_click", "mail_not_reply"),
    "mail_bounce": ("mail_open", "mail_click", "mail_reply", "activity"),
}

_MAGIC_READONLY_FIELDS: frozenset[str] = frozenset({
    "id",
    "create_uid",
    "create_date",
    "write_uid",
    "write_date",
    "display_name",
    "__last_update",
})


def parse_domain_expr(env, raw: str | list | tuple | None, label: str = "filter") -> list:
    """Safely evaluate a serialized domain expression into a Python list."""
    if not raw:
        return []
    if isinstance(raw, list):
        return list(raw)
    if isinstance(raw, tuple):
        return list(raw)
    text = str(raw).strip()
    if not text:
        return []
    try:
        parsed = literal_eval(text)
    except (SyntaxError, ValueError) as exc:
        raise ValidationError(
            env._("The %(label)s domain syntax is invalid: %(err)s", label=label, err=exc)
        ) from exc
    if not isinstance(parsed, (list, tuple)):
        raise ValidationError(
            env._("The %(label)s domain must evaluate to a list of conditions.", label=label)
        )
    return list(parsed)


def combine_or_domains(domains: list[list]) -> list:
    """Combine one or more normalized domain lists with logical OR."""
    active = [dom for dom in domains if dom]
    if not active:
        return []
    if len(active) == 1:
        return list(active[0])
    result: list = ["|"] * (len(active) - 1)
    for dom in active:
        if len(dom) > 1 and dom[0] not in ("|", "&", "!"):
            result.extend(["&"] * (len(dom) - 1))
        result.extend(dom)
    return result


def combine_and_domains(*domains: list) -> list:
    """Combine arbitrary normalized domain lists with logical AND."""
    active = [dom for dom in domains if dom]
    if not active:
        return []
    if len(active) == 1:
        return list(active[0])
    result: list = []
    for dom in active:
        result.extend(dom)
    return result


def _field_has_admin_group(field) -> bool:
    raw_groups = getattr(field, "groups", None)
    if not raw_groups:
        return False
    if isinstance(raw_groups, str):
        tokens = [tok.strip() for tok in raw_groups.split(",") if tok.strip()]
    else:
        tokens = [str(tok).strip() for tok in raw_groups if str(tok).strip()]
    return any(tok in RESTRICTED_ADMIN_GROUPS for tok in tokens if not tok.startswith("!"))


def assert_domain_not_restricted(env, model_name: str, raw_domain: Any) -> list:
    """Ensure a domain is parseable and references no administrator-restricted fields."""
    parsed = parse_domain_expr(env, raw_domain)
    if not parsed or not model_name or model_name not in env:
        return parsed
    root_model = env[model_name]
    for item in parsed:
        if item in ("&", "|", "!"):
            continue
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            raise ValidationError(
                env._("Each filter condition must contain a field, operator, and value.")
            )
        lhs = item[0]
        if not isinstance(lhs, str):
            continue
        cur_model = root_model
        for segment in lhs.split("."):
            field_name = segment.split(":", 1)[0]
            if field_name in ("any", "not any") or cur_model is None:
                break
            field_obj = cur_model._fields.get(field_name)
            if field_obj is None:
                break
            if _field_has_admin_group(field_obj):
                raise ValidationError(
                    env._(
                        "System-restricted field '%(field)s' cannot be referenced in "
                        "marketing automation filters.",
                        field=lhs,
                    )
                )
            if getattr(field_obj, "comodel_name", None) and field_obj.comodel_name in env:
                cur_model = env[field_obj.comodel_name]
            else:
                cur_model = None
    return parsed


def assert_valid_coordinates(env, payload: Any, allowed_keys: frozenset[str]) -> None:
    """Validate persisted canvas coordinate JSON dictionaries."""
    if not payload:
        return
    if not isinstance(payload, dict):
        raise ValidationError(env._("Canvas coordinates must be stored as a JSON object."))
    unknown = set(payload.keys()) - allowed_keys
    if unknown:
        raise ValidationError(
            env._("Unexpected coordinate key(s): %(keys)s.", keys=", ".join(sorted(unknown)))
        )
    for key, point in payload.items():
        if not isinstance(point, dict) or set(point.keys()) != {"x", "y"}:
            raise ValidationError(
                env._("Coordinate entry '%(key)s' must define numeric x and y values.", key=key)
            )
        for axis in ("x", "y"):
            val = point[axis]
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValidationError(
                    env._("Coordinate '%(key)s.%(axis)s' must be numeric.", key=key, axis=axis)
                )


def compute_delta(amount: int, unit: str) -> relativedelta:
    """Build a calendar relativedelta for the given integer count and interval unit."""
    qty = int(amount or 0)
    if unit == "hours":
        return relativedelta(hours=qty)
    if unit == "days":
        return relativedelta(days=qty)
    if unit == "weeks":
        return relativedelta(weeks=qty)
    if unit == "months":
        return relativedelta(months=qty)
    return relativedelta(hours=qty)


def plan_schedule_datetime(
    base_dt: datetime,
    amount: int,
    unit: str,
    calendar=None,
    reverse: bool = False,
) -> datetime:
    """Calculate a scheduled UTC naive datetime, honoring resource.calendar when set."""
    qty = int(amount or 0)
    if qty <= 0:
        return base_dt
    if calendar and not reverse and unit in ("hours", "days"):
        aware_start = (
            base_dt.replace(tzinfo=UTC) if base_dt.tzinfo is None else base_dt
        )
        if unit == "hours":
            planned = calendar.plan_hours(qty, aware_start, compute_leaves=True)
        else:
            planned = calendar.plan_days(qty, aware_start, compute_leaves=True)
        if planned:
            if planned.tzinfo is not None:
                return planned.astimezone(UTC).replace(tzinfo=None)
            return planned
    delta = compute_delta(qty, unit)
    return base_dt - delta if reverse else base_dt + delta


def sanitize_webhook_create_values(env, model_name: str, raw_values: Any) -> list[dict]:
    """Filter webhook creation payloads down to safe stored writable fields."""
    if isinstance(raw_values, dict):
        items = [raw_values]
    elif isinstance(raw_values, list) and raw_values:
        items = raw_values
    else:
        raise ValidationError(
            env._("create_values must be a JSON object or a non-empty list of objects.")
        )

    target_model = env[model_name]
    sanitized_batch: list[dict] = []
    for entry in items:
        if not isinstance(entry, dict) or not entry:
            raise ValidationError(
                env._("Every entry in create_values must be a non-empty JSON object.")
            )
        clean: dict[str, Any] = {}
        for fname, fval in entry.items():
            if not isinstance(fname, str) or fname in _MAGIC_READONLY_FIELDS:
                continue
            field_obj = target_model._fields.get(fname)
            if field_obj is None:
                continue
            if (
                not field_obj.store
                or field_obj.related
                or field_obj.groups
                or field_obj.type == "serialized"
                or (field_obj.compute and not field_obj.inverse)
            ):
                continue
            if field_obj.type == "many2one":
                if fval is False or fval is None:
                    clean[fname] = False
                elif isinstance(fval, int) and not isinstance(fval, bool):
                    clean[fname] = fval
                else:
                    raise ValidationError(
                        env._("Field '%(field)s' expects an integer record ID.", field=fname)
                    )
            elif field_obj.type in ("many2many", "one2many"):
                clean[fname] = _sanitize_link_commands(env, fname, fval)
            else:
                clean[fname] = fval
        if not clean:
            raise ValidationError(
                env._("create_values contains no writable fields for %(model)s.", model=model_name)
            )
        sanitized_batch.append(clean)
    return sanitized_batch


def _sanitize_link_commands(env, field_name: str, commands: Any) -> list[tuple]:
    if not isinstance(commands, list):
        raise ValidationError(
            env._("Relational field '%(field)s' must be a list of link commands.", field=field_name)
        )
    safe: list[tuple] = []
    for cmd in commands:
        if isinstance(cmd, int) and not isinstance(cmd, bool):
            safe.append((4, cmd, 0))
            continue
        if not isinstance(cmd, (list, tuple)) or len(cmd) < 2:
            raise ValidationError(
                env._("Invalid relational command on field '%(field)s'.", field=field_name)
            )
        opcode = cmd[0]
        if opcode == 4 and isinstance(cmd[1], int) and not isinstance(cmd[1], bool):
            safe.append((4, cmd[1], 0))
        elif (
            opcode == 6
            and len(cmd) == 3
            and isinstance(cmd[2], list)
            and all(isinstance(rid, int) and not isinstance(rid, bool) for rid in cmd[2])
        ):
            safe.append((6, 0, list(cmd[2])))
        else:
            raise ValidationError(
                env._(
                    "Only link commands are permitted on field '%(field)s' via webhook.",
                    field=field_name,
                )
            )
    return safe
