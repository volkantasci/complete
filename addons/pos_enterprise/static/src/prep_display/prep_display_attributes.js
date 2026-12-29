/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

function refId(value) {
    if (value === undefined || value === null || value === false || value === "") {
        return null;
    }
    if (Array.isArray(value)) {
        return refId(value[0]);
    }
    if (typeof value === "object") {
        return refId(value.id);
    }
    const parsed = Number(value);
    return Number.isNaN(parsed) ? null : parsed;
}

function resolveRecord(raw, recordsById) {
    if (raw && typeof raw === "object" && !Array.isArray(raw)) {
        return raw;
    }
    const id = refId(raw);
    return id === null ? null : recordsById.get(id) || null;
}

function recordLabel(record, fallback) {
    if (record && record.name) {
        return record.name;
    }
    if (Array.isArray(fallback)) {
        return fallback[1] || "";
    }
    return typeof fallback === "string" ? fallback : "";
}

/**
 * Group the order line's selected attribute values by attribute definition.
 *
 * The group identifier is the attribute definition (the attribute on the
 * attribute value), not the attribute value record: two values of the same
 * attribute merge into one entry whose values are joined by a comma. Values
 * without an attribute definition are grouped under the empty identifier.
 */
export function groupAttributeValues(rawValues, attributes = [], attributeValues = []) {
    const attributeMap = new Map((attributes || []).map((rec) => [refId(rec.id), rec]));
    const valueMap = new Map((attributeValues || []).map((rec) => [refId(rec.id), rec]));
    const entries = [];
    const byAttribute = new Map();
    for (const raw of rawValues || []) {
        const valueRecord = resolveRecord(raw, valueMap);
        const rawAttribute = valueRecord ? valueRecord.attribute_id : raw?.attribute_id;
        const attributeId = refId(rawAttribute);
        const key = attributeId === null ? "" : String(attributeId);
        let entry = byAttribute.get(key);
        if (!entry) {
            const attributeRecord =
                (attributeId === null ? null : attributeMap.get(attributeId)) ||
                (rawAttribute && typeof rawAttribute === "object" && !Array.isArray(rawAttribute)
                    ? rawAttribute
                    : null);
            entry = {
                id: attributeId === null ? "" : attributeId,
                attributeId,
                name: recordLabel(attributeRecord, rawAttribute),
                values: [],
            };
            byAttribute.set(key, entry);
            entries.push(entry);
        }
        const valueName = recordLabel(valueRecord, raw);
        if (valueName) {
            entry.values.push(valueName);
        }
    }
    return entries.map((entry) => ({
        id: entry.id,
        attributeId: entry.attributeId,
        name: entry.name,
        values: entry.values.join(", "),
        text: entry.values.join(", "),
    }));
}
