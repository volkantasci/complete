// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { registry } from "@web/core/registry";
import { DomainField, domainField } from "@web/views/fields/domain/domain_field";

export class QcWsDomainField extends DomainField {}

export const qcWsDomainField = {
    ...domainField,
    component: QcWsDomainField,
};

registry.category("fields").add("quality_domain_field", qcWsDomainField);
