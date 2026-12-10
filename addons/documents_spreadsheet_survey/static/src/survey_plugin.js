// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { EvaluationError, helpers, registries } from "@odoo/o-spreadsheet";
import { OdooEvaluationPlugin } from "@spreadsheet/plugins";
import { _t } from "@web/core/l10n/translation";

const { arg, toNumber } = helpers;
const { cellMenuRegistry, evaluationPluginRegistry, functionRegistry } = registries;
const SURVEY_FORMULA_RE = /^\s*=\s*ODOO\.SURVEY\(\s*(\d+)\s*\)/i;

function extractSurveyIdFromFormula(cell, getters, sheetId) {
    if (!cell || !cell.isFormula) {
        return null;
    }
    const texts = [];
    if (typeof cell.content === "string") {
        texts.push(cell.content);
    }
    if (typeof getters.getFormulaCellContent === "function" && sheetId) {
        try {
            const expanded = getters.getFormulaCellContent(sheetId, cell);
            if (typeof expanded === "string") {
                texts.push(expanded);
            }
        } catch {
            // Ignore getter signature mismatch across versions
        }
    }
    for (const text of texts) {
        const match = text.match(SURVEY_FORMULA_RE);
        if (match) {
            return Number(match[1]);
        }
    }
    const tokens = (cell.compiledFormula && cell.compiledFormula.tokens) || [];
    for (let i = 0; i < tokens.length; i++) {
        if (
            tokens[i] &&
            tokens[i].type === "SYMBOL" &&
            String(tokens[i].value || "").toUpperCase() === "ODOO.SURVEY"
        ) {
            const numTok = tokens.slice(i + 1).find((tk) => tk && tk.type === "NUMBER");
            if (numTok) {
                const parsed = Number(numTok.value);
                return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
            }
        }
    }
    return null;
}

function resolveSurveyFormula(getters, position) {
    if (!position) {
        return { cell: null, origin: null, surveyId: null };
    }
    const evalCell =
        typeof getters.getEvaluatedCell === "function" ? getters.getEvaluatedCell(position) : null;
    const targetPos = (evalCell && evalCell.origin) || position;
    const cell =
        typeof getters.getCorrespondingFormulaCell === "function"
            ? getters.getCorrespondingFormulaCell(targetPos)
            : getters.getCell(targetPos);
    if (!cell || !cell.isFormula) {
        return { cell: null, origin: null, surveyId: null };
    }
    const origin =
        typeof getters.getCellPosition === "function" && cell.id
            ? getters.getCellPosition(cell.id)
            : targetPos;
    const surveyId = extractSurveyIdFromFormula(cell, getters, targetPos.sheetId);
    return { cell, origin, surveyId };
}

export class SurveyPlugin extends OdooEvaluationPlugin {
    static getters = [
        "getSurveyResults",
        "getSurveyIdFromPosition",
        "getSurveyUserInputIdFromPosition",
    ];

    get serverData() {
        return this.getters.getServerData();
    }

    getSurveyResults(surveyId) {
        const numericId = Math.trunc(Number(surveyId));
        if (!Number.isFinite(numericId) || numericId <= 0) {
            throw new EvaluationError(_t("Survey ID must be a positive number."));
        }
        const payload = this.serverData.batch.get(
            "survey.survey",
            "get_survey_results_for_spreadsheet",
            numericId
        );
        if (!payload || payload.__error__) {
            throw new EvaluationError(
                (payload && payload.__error__) || _t("The requested survey is unavailable.")
            );
        }
        return payload;
    }

    getSurveyIdFromPosition(position) {
        return resolveSurveyFormula(this.getters, position).surveyId;
    }

    getSurveyUserInputIdFromPosition(position) {
        const { origin, surveyId } = resolveSurveyFormula(this.getters, position);
        if (!surveyId || !origin || position.row <= origin.row) {
            return null;
        }
        try {
            const payload = this.getSurveyResults(surveyId);
            const rowIndex = position.row - origin.row - 1;
            const ids = (payload && payload.user_input_ids) || [];
            return ids[rowIndex] || null;
        } catch {
            return null;
        }
    }
}

if (!evaluationPluginRegistry.contains("documents_spreadsheet_survey")) {
    evaluationPluginRegistry.add("documents_spreadsheet_survey", SurveyPlugin);
}

function toColumnMajorMatrix(payload) {
    const rows = (payload && payload.values) || [];
    const formats = (payload && payload.formats) || [];
    if (!rows.length || !rows[0].length) {
        return [[{ value: "" }]];
    }
    const rowCount = rows.length;
    const colCount = rows[0].length;
    const matrix = [];
    for (let c = 0; c < colCount; c++) {
        const column = [];
        for (let r = 0; r < rowCount; r++) {
            const rawVal = rows[r][c];
            const fmt = (formats[r] && formats[r][c]) || undefined;
            const cellObj = { value: rawVal === undefined || rawVal === null ? "" : rawVal };
            if (fmt) {
                cellObj.format = fmt;
            }
            column.push(cellObj);
        }
        matrix.push(column);
    }
    return matrix;
}

functionRegistry.add(
    "ODOO.SURVEY",
    {
        description: _t("Fetch live participation rows for a Survey."),
        args: [arg("survey_id (number)", _t("Numeric identifier of the survey."))],
        category: "Odoo",
        computeArray(surveyIdArg) {
            if (
                this.getters &&
                typeof this.getters.isSpreadsheetExternallyShared === "function" &&
                this.getters.isSpreadsheetExternallyShared()
            ) {
                throw new EvaluationError(
                    _t("Live survey formulas are disabled while external sharing is active.")
                );
            }
            const surveyId = toNumber(surveyIdArg, this.locale);
            const payload = this.getters.getSurveyResults(surveyId);
            return toColumnMajorMatrix(payload);
        },
    },
    { force: true }
);

cellMenuRegistry.add(
    "survey_see_record",
    {
        name(env) {
            const pos = env.model.getters.getActivePosition();
            const participationId = env.model.getters.getSurveyUserInputIdFromPosition(pos);
            return participationId ? _t("See survey participation") : _t("See survey");
        },
        sequence: 200,
        icon: "documents_spreadsheet_survey.Icon.EYE",
        isVisible(env) {
            const custom = env.model.config && env.model.config.custom;
            if (!custom || !custom.env) {
                return false;
            }
            const pos = env.model.getters.getActivePosition();
            return Boolean(env.model.getters.getSurveyIdFromPosition(pos));
        },
        async execute(env) {
            const pos = env.model.getters.getActivePosition();
            const surveyId = env.model.getters.getSurveyIdFromPosition(pos);
            const inputId = env.model.getters.getSurveyUserInputIdFromPosition(pos);
            const actionSvc = env.model.config.custom.env.services.action;
            if (!actionSvc || !surveyId) {
                return;
            }
            if (inputId) {
                await actionSvc.doAction({
                    type: "ir.actions.act_window",
                    res_model: "survey.user_input",
                    res_id: inputId,
                    views: [[false, "form"]],
                    target: "current",
                });
            } else {
                await actionSvc.doAction({
                    type: "ir.actions.act_window",
                    res_model: "survey.survey",
                    res_id: surveyId,
                    views: [[false, "form"]],
                    target: "current",
                });
            }
        },
    },
    { force: true }
);
