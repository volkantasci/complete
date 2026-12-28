// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { describe, expect, test } from "@odoo/hoot";
import { hasEmployeeOvertime, overtimeTone } from "../src/views/timesheet_overtime";

describe.current.tags("headless");

test("R16.2: tone by spent over allocated progression", () => {
    // under 80 % spent: success
    expect(overtimeTone(8, 10)).toBe("text-success");
    expect(overtimeTone(2, 10)).toBe("text-success");
    // at 80 %: still success (up to four fifths)
    expect(overtimeTone(2, 10)).toBe("text-success");
    // between 80 % and the allocation: warning
    expect(overtimeTone(1, 10)).toBe("text-warning");
    expect(overtimeTone(0.5, 10)).toBe("text-warning");
    // over the allocation: danger
    expect(overtimeTone(-1, 10)).toBe("text-danger");
    expect(overtimeTone(-5, 10)).toBe("text-danger");
});

test("R16.1: an employee indication shows only with an allocation and a non-zero difference", () => {
    expect(hasEmployeeOvertime(true, 8, 5.5)).toBe(true);
    expect(hasEmployeeOvertime(true, 8, 8)).toBe(false);
    expect(hasEmployeeOvertime(false, 0, 2)).toBe(false);
    expect(hasEmployeeOvertime(true, 0, 2)).toBe(true);
});
