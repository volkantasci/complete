// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

import { rpc } from '@web/core/network/rpc';
import { HrContractSalarySelectMenu } from './select_menu';

export class SalaryPackage {
    constructor(root) {
        this.root = root;
        this.offerId = parseInt(root.dataset.offerId, 10);
        this.token = root.dataset.token || '';
        this.currency = root.dataset.currency || '';
        this.values = { benefits: {}, personal_infos: {} };
        this.payload = this._loadPayload();
        this.menus = [];
        this._bindBenefits();
        this._bindPersonalInfo();
        this._bindActions();
        this._applyParentVisibility();
        this._restoreFoldedBenefitsOnStart();
        window.addEventListener('pageshow', (event) => {
            if (event.persisted) {
                this._restoreFoldedBenefitsOnStart();
            }
        });
        this.updateSalary();
    }

    _restoreFoldedBenefitsOnStart() {
        (this.payload.benefits || [])
            .filter((benefit) => benefit.folded)
            .forEach((benefit) => {
                const container = this.root.querySelector(
                    `.o_salary_benefit[data-benefit-id='${benefit.id}']`
                );
                if (!container) {
                    return;
                }
                const checkbox = container.querySelector('.o_salary_benefit_checkbox');
                if (!checkbox) {
                    return;
                }
                const serverValue = Boolean(
                    benefit.checked ?? benefit.is_checked ?? benefit.value ?? false
                );
                if (checkbox.checked !== serverValue) {
                    checkbox.checked = serverValue;
                    this.values.benefits[benefit.id] = serverValue;
                    checkbox.dispatchEvent(new Event('change', { bubbles: true }));
                }
            });
    }

    _loadPayload() {
        const node = this.root.querySelector('#salary_package_payload');
        if (!node || !node.textContent) {
            return { benefits: [], personal_infos: [] };
        }
        try {
            return JSON.parse(node.textContent);
        } catch {
            return { benefits: [], personal_infos: [] };
        }
    }

    _bindBenefits() {
        this.root.querySelectorAll('.o_salary_benefit').forEach((container) => {
            const benefitId = container.dataset.benefitId;
            const type = container.dataset.displayType;
            if (type === 'slider') {
                const input = container.querySelector('.o_salary_benefit_range');
                const display = container.querySelector('.o_salary_value_display');
                input.addEventListener('input', () => {
                    this.values.benefits[benefitId] = parseFloat(input.value) || 0;
                    if (display) {
                        display.textContent = this._formatBenefitValue(benefitId, input.value);
                    }
                    this.updateSalary();
                });
            } else if (type === 'dropdown' || type === 'dropdown-group') {
                const select = container.querySelector('.o_salary_benefit_select');
                this.menus.push(
                    new HrContractSalarySelectMenu(select, (value) => {
                        this.values.benefits[benefitId] = value;
                        this.updateSalary();
                    })
                );
            } else if (type === 'radio') {
                container.querySelectorAll('input[type=\'radio\']').forEach((radio) => {
                    radio.addEventListener('change', () => {
                        if (radio.checked) {
                            this.values.benefits[benefitId] = radio.value;
                            this.updateSalary();
                        }
                    });
                });
            } else if (type === 'manual' || type === 'text') {
                const input = container.querySelector('.o_salary_benefit_manual');
                input.addEventListener('change', () => {
                    this.values.benefits[benefitId] = input.value;
                    this.updateSalary();
                });
            } else {
                const checkbox = container.querySelector('.o_salary_benefit_checkbox');
                if (checkbox) {
                    checkbox.addEventListener('change', () => {
                        this.values.benefits[benefitId] = checkbox.checked;
                        this._onchangeBenefit(benefitId);
                    });
                }
            }
        });
    }

    _formatBenefitValue(benefitId, value) {
        const benefit = (this.payload.benefits || []).find(
            (item) => String(item.id) === String(benefitId)
        );
        if (!benefit) {
            return String(value);
        }
        const number = parseFloat(value) || 0;
        if (benefit.uom === 'percent') {
            return number.toFixed(1) + '%';
        }
        if (benefit.uom === 'days') {
            return number.toFixed(1) + ' days';
        }
        if (benefit.uom === 'length_metric_system') {
            return number.toFixed(1) + ' km';
        }
        return number.toFixed(2);
    }

    _bindPersonalInfo() {
        this.root
            .querySelectorAll('.o_salary_personal_info_field')
            .forEach((container) => {
                const infoId = container.dataset.personalInfoId;
                const type = container.dataset.displayType;
                if (type === 'radio') {
                    container.querySelectorAll('input[type=\'radio\']').forEach((radio) => {
                        radio.addEventListener('change', () => {
                            if (radio.checked) {
                                this.values.personal_infos[infoId] = radio.value;
                                this._onchangePersonalInfo(infoId);
                            }
                        });
                    });
                } else if (type === 'checkbox') {
                    const input = container.querySelector('input[type=\'checkbox\']');
                    input.addEventListener('change', () => {
                        this.values.personal_infos[infoId] = input.checked;
                        this._onchangePersonalInfo(infoId);
                    });
                } else if (type === 'document') {
                    const input = container.querySelector('input[type=\'file\']');
                    input.addEventListener('change', () => {
                        const file = input.files && input.files[0];
                        if (!file) {
                            return;
                        }
                        const reader = new FileReader();
                        reader.onload = () => {
                            this.values.personal_infos[infoId] = String(reader.result || '');
                        };
                        reader.readAsDataURL(file);
                    });
                } else {
                    const input = container.querySelector(
                        'input, select, textarea'
                    );
                    if (!input) {
                        return;
                    }
                    input.addEventListener('change', () => {
                        this.values.personal_infos[infoId] = input.value;
                        this._onchangePersonalInfo(infoId);
                    });
                }
            });
    }

    _bindActions() {
        const submit = this.root.querySelector('#o_salary_submit');
        if (submit) {
            submit.addEventListener('click', () => this.submit());
        }
        const decline = this.root.querySelector('#o_salary_decline');
        const modal = this.root.querySelector('#o_salary_refusal_modal');
        if (decline && modal) {
            decline.addEventListener('click', () => {
                modal.style.display = 'flex';
            });
        }
        const cancel = this.root.querySelector('#o_salary_cancel_decline');
        if (cancel && modal) {
            cancel.addEventListener('click', () => {
                modal.style.display = 'none';
            });
        }
        const confirmDecline = this.root.querySelector('#o_salary_confirm_decline');
        if (confirmDecline) {
            confirmDecline.addEventListener('click', () => this.decline());
        }
    }

    _applyParentVisibility() {
        this.root
            .querySelectorAll('.o_salary_personal_info_field')
            .forEach((container) => {
                const parentId = container.dataset.parentId;
                if (!parentId) {
                    return;
                }
                const parentValue = this.values.personal_infos[parentId];
                container.style.display = parentValue ? '' : 'none';
            });
    }

    async _onchangeBenefit(benefitId) {
        const result = await rpc('/salary_package/onchange_benefit', {
            offer_id: this.offerId,
            token: this.token,
            payload: { benefit_id: benefitId, values: this.values },
        });
        if (result && result.metrics) {
            this._renderMetrics(result.metrics);
        }
    }

    async _onchangePersonalInfo() {
        const result = await rpc('/salary_package/onchange_personal_info', {
            offer_id: this.offerId,
            token: this.token,
            payload: {
                personal_infos: this.values.personal_infos,
                benefits: this.values.benefits,
            },
        });
        if (result && result.metrics) {
            this._renderMetrics(result.metrics);
        }
        this._applyParentVisibility();
    }

    async updateSalary() {
        const result = await rpc('/salary_package/update_salary', {
            offer_id: this.offerId,
            token: this.token,
            values: {
                benefits: this.values.benefits,
                personal_infos: this.values.personal_infos,
            },
        });
        if (result && result.metrics) {
            this._renderMetrics(result.metrics);
        }
    }

    _renderMetrics(metrics) {
        const symbol = this.currency ? this.currency + ' ' : '';
        const setMetric = (key, value) => {
            const node = this.root.querySelector(
                `[data-metric='${key}']`
            );
            if (node) {
                node.textContent = symbol + (Number(value) || 0).toFixed(2);
            }
        };
        setMetric('gross', metrics.gross);
        setMetric('net', metrics.net);
        setMetric('benefits', metrics.benefits);
        setMetric('employer_cost', metrics.employer_cost);
        setMetric('yearly_employer_cost', metrics.yearly_employer_cost);
        const resumeValues = metrics.resume_values || {};
        Object.entries(resumeValues).forEach(([rowId, value]) => {
            const node = this.root.querySelector(
                `[data-resume-row-id='${rowId}']`
            );
            if (node) {
                node.textContent = symbol + (Number(value) || 0).toFixed(2);
            }
        });
    }

    _showError(message) {
        const node = this.root.querySelector('#o_salary_error');
        if (node) {
            node.textContent = message;
            node.style.display = 'block';
        }
    }

    async submit() {
        const submitButton = this.root.querySelector('#o_salary_submit');
        if (submitButton) {
            submitButton.disabled = true;
        }
        try {
            const result = await rpc('/salary_package/submit', {
                offer_id: this.offerId,
                token: this.token,
                payload: {
                    personal_infos: this.values.personal_infos,
                    benefits: this.values.benefits,
                },
            });
            if (!result.success) {
                this._showError(result.error || 'Please complete the required fields.');
                return;
            }
            if (result.redirect_url) {
                window.location.href = result.redirect_url;
            }
        } catch (error) {
            this._showError(String(error.message || error));
        } finally {
            if (submitButton) {
                submitButton.disabled = false;
            }
        }
    }

    async decline() {
        const reasonSelect = this.root.querySelector('#o_salary_refusal_reason');
        const note = this.root.querySelector('#o_salary_refusal_note');
        const result = await rpc('/salary_package/post_feedback', {
            offer_id: this.offerId,
            token: this.token,
            payload: {
                refusal_reason_id: reasonSelect ? reasonSelect.value : false,
                reason: note ? note.value : '',
            },
        });
        if (result && result.success) {
            window.location.href = result.thank_you_url;
        }
    }
}

export function mountSalaryPackage() {
    const root = document.getElementById('salary_package_root');
    if (root && !root.dataset.bound) {
        root.dataset.bound = '1';
        new SalaryPackage(root);
    }
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountSalaryPackage);
} else {
    mountSalaryPackage();
}
