// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

import { Component, useProps } from '@odoo/owl';
import { registry } from '@web/core/registry';
import { useService } from '@web/core/utils/hooks';
import { standardFieldProps } from '@web/views/fields/standard_field_props';

export class HrContractSalaryCopyClipboardURL extends Component {
    static template = 'hr_contract_salary.HrContractSalaryCopyClipboardURL';
    props = useProps({ ...standardFieldProps });

    setup() {
        this.notification = useService('notification');
    }

    get displayValue() {
        return this.props.record.data[this.props.name] || '';
    }

    async copyToClipboard() {
        const value = this.displayValue;
        if (!value) {
            return;
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(value);
        }
        this.notification.add('Link copied to clipboard', { type: 'success' });
    }
}

export class SaveAndCopyToClipboardButton extends Component {
    static template = 'hr_contract_salary.SaveAndCopyToClipboardButton';
    props = useProps({ ...standardFieldProps });

    setup() {
        this.notification = useService('notification');
    }

    get displayValue() {
        return this.props.record.data[this.props.name] || '';
    }

    async saveAndCopy() {
        await this.props.record.save();
        const value = this.displayValue;
        if (value && navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(value);
        }
        this.notification.add('Saved and copied to clipboard', { type: 'success' });
    }
}

export class HrContractSalaryUrlField extends Component {
    static template = 'hr_contract_salary.HrContractSalaryUrlField';
    props = useProps({ ...standardFieldProps });

    get url() {
        return this.props.record.data[this.props.name] || '';
    }
}

export class BinaryContractFile extends Component {
    static template = 'hr_contract_salary.BinaryContractFile';
    props = useProps({ ...standardFieldProps });

    get hasFile() {
        return Boolean(this.props.record.data[this.props.name]);
    }

    async onFileChange(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file) {
            return;
        }
        const data = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(String(reader.result || '').split(',')[1] || '');
            reader.onerror = () => reject(new Error('Unable to read file'));
            reader.readAsDataURL(file);
        });
        await this.props.record.update({ [this.props.name]: data });
    }
}

registry.category('fields').add('HrContractSalaryCopyClipboardURL', {
    component: HrContractSalaryCopyClipboardURL,
    supportedTypes: ['char'],
});

registry.category('fields').add('SaveAndCopyToClipboardButton', {
    component: SaveAndCopyToClipboardButton,
    supportedTypes: ['char'],
});

registry.category('fields').add('HrContractSalaryUrlField', {
    component: HrContractSalaryUrlField,
    supportedTypes: ['char'],
});

registry.category('fields').add('binaryContractFile', {
    component: BinaryContractFile,
    supportedTypes: ['binary'],
});
