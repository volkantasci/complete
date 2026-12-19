// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("hr_referral_onboarding_dashboard", {
    steps: () => [
        { trigger: ".o_hr_referral_welcome", run: "click" },
        { trigger: ".o_hr_referral_onboarding_controls .btn-primary", run: "click" },
        { trigger: ".o_hr_referral_dashboard" },
    ],
});
