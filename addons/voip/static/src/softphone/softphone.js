// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillDestroy, proxy, signal, useListener } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import {
    formatActivityDueLabel,
    formatCallClock,
    formatCompactTime,
    formatDateGroupLabel,
    formatVoipDuration,
    getCallStatusMeta,
    playDtmfTone,
    splitHighlightSegments,
} from "../core/voip_utils";

const KEYPAD_KEYS = [
    { digit: "1", letters: "", isVoicemail: true },
    { digit: "2", letters: "ABC" },
    { digit: "3", letters: "DEF" },
    { digit: "4", letters: "GHI" },
    { digit: "5", letters: "JKL" },
    { digit: "6", letters: "MNO" },
    { digit: "7", letters: "PQRS" },
    { digit: "8", letters: "TUV" },
    { digit: "9", letters: "WXYZ" },
    { digit: "*", letters: "" },
    { digit: "0", letters: "+", isPlus: true },
    { digit: "#", letters: "" },
];

export class Softphone extends Component {
    static template = "voip.Softphone";
    static components = { Dropdown, DropdownItem };

    dialInputRef = signal.ref();

    setup() {
        this.voip = useService("voip");
        this.ui = useService("ui");
        this.action = useService("action");
        this.dialog = useService("dialog");

        this.local = proxy({
            statusMenuOpen: false,
            statusSubmenu: null, // null | 'dnd' | 'audio'
            countryMenuOpen: false,
            countrySearch: "",
        });

        this.keypadKeys = KEYPAD_KEYS;
        this._searchTimer = null;
        this._actSearchTimer = null;
        this._t9Timer = null;
        this._longPressTimer = null;
        this._longPressFired = false;

        useListener(window, "keydown", (ev) => this.onGlobalKeyDown(ev));

        onWillDestroy(() => {
            clearTimeout(this._searchTimer);
            clearTimeout(this._actSearchTimer);
            clearTimeout(this._t9Timer);
            clearTimeout(this._longPressTimer);
        });
    }

    // ------------------------------------------------------------------
    // Computed View Models
    // ------------------------------------------------------------------

    get frontSession() {
        return this.voip.getFrontSession();
    }

    get backgroundSessions() {
        return this.voip.getBackgroundSessions();
    }

    get isObsidianMode() {
        return Boolean(this.frontSession || this.voip.state.configError);
    }

    get isDndActive() {
        return this.voip.isDndActive();
    }

    get audioInputs() {
        return this.voip.state.audioDevices.filter((d) => d.kind === "audioinput");
    }

    get audioOutputs() {
        return this.voip.state.audioDevices.filter((d) => d.kind === "audiooutput");
    }

    get filteredCountries() {
        const q = this.local.countrySearch.trim().toLowerCase();
        const all = this.voip.state.countries || [];
        if (!q) {
            return all;
        }
        return all.filter(
            (c) =>
                (c.name || "").toLowerCase().includes(q) ||
                (c.code || "").toLowerCase().includes(q) ||
                `+${c.phone_code || ""}`.includes(q)
        );
    }

    get groupedRecentCalls() {
        const list = this.voip.state.historyPartner
            ? this.voip.state.historyCalls
            : this.voip.state.recentCalls;
        return this._groupCallsByDate(list);
    }

    get groupedActivities() {
        const items = this.voip.state.activities || [];
        const groups = [];
        const map = new Map();
        for (const act of items) {
            const key = act.date_deadline || "today";
            if (!map.has(key)) {
                const group = {
                    key,
                    label: formatActivityDueLabel(act.date_deadline),
                    isOverdue: Boolean(act.is_overdue),
                    isToday: Boolean(act.is_today),
                    items: [],
                };
                map.set(key, group);
                groups.push(group);
            }
            map.get(key).items.push(act);
        }
        return groups;
    }

    get activeCallStatusHeader() {
        const sess = this.frontSession;
        if (!sess) {
            return "";
        }
        if (sess.status === "incoming") {
            return _t("Incoming call…");
        }
        if (sess.status === "calling") {
            return _t("Outgoing call…");
        }
        const clock = formatCallClock(sess.elapsedSeconds);
        if (sess.isHeld) {
            return `${_t("On hold")} - ${clock}`;
        }
        if (this.voip.state.config.mode === "demo") {
            return `${_t("Demo call")} - ${clock}`;
        }
        return `${_t("In call")} - ${clock}`;
    }

    get canRecordCurrentCall() {
        const sess = this.frontSession;
        if (!sess || sess.status !== "ongoing") {
            return false;
        }
        return this.voip.state.config.recordingPolicy === "user";
    }

    get recordButtonTitle() {
        const policy = this.voip.state.config.recordingPolicy;
        if (policy === "disabled") {
            return _t("Call recording is disabled by your provider");
        }
        if (policy === "always") {
            return _t("Recording is managed automatically by your provider");
        }
        return this.frontSession?.isRecording ? _t("Stop recording") : _t("Start recording");
    }

    // ------------------------------------------------------------------
    // Formatting Helpers for QWeb
    // ------------------------------------------------------------------

    _groupCallsByDate(calls) {
        const groups = [];
        const map = new Map();
        for (const call of calls || []) {
            const ts = call.effective_start_date || call.start_date || call.create_date;
            const label = formatDateGroupLabel(ts);
            if (!map.has(label)) {
                const group = { label, calls: [] };
                map.set(label, group);
                groups.push(group);
            }
            map.get(label).calls.push(call);
        }
        return groups;
    }

    getCallMeta(call) {
        const isLiveLocal = this.voip.state.sessions.some((s) => s.callId === call.id);
        return getCallStatusMeta(call.state, call.direction, { isLiveLocal });
    }

    getCallSubline(call) {
        const meta = this.getCallMeta(call);
        if (call.state === "terminated" && call.duration > 0) {
            return formatVoipDuration(call.duration);
        }
        return meta.label;
    }

    formatTime(call) {
        return formatCompactTime(call.effective_start_date || call.start_date || call.create_date);
    }

    formatClock(secs) {
        return formatCallClock(secs);
    }

    highlight(text, query) {
        return splitHighlightSegments(text, query);
    }

    getImDotClass(partner) {
        if (!partner) {
            return "";
        }
        if (partner.im_status === "online") {
            return "o_voip_im_online";
        }
        if (partner.im_status === "away") {
            return "o_voip_im_away";
        }
        return "";
    }

    // ------------------------------------------------------------------
    // Status Menu (DND & Audio Settings)
    // ------------------------------------------------------------------

    toggleStatusMenu() {
        this.local.statusMenuOpen = !this.local.statusMenuOpen;
        this.local.statusSubmenu = null;
        if (this.local.statusMenuOpen) {
            this.voip.refreshAudioDevices();
        }
    }

    closeStatusMenu() {
        this.local.statusMenuOpen = false;
        this.local.statusSubmenu = null;
    }

    openStatusSubmenu(name) {
        this.local.statusSubmenu = name;
    }

    async onSelectDnd(minutes) {
        await this.voip.setDoNotDisturb(minutes);
        this.closeStatusMenu();
    }

    async onRequestMic() {
        await this.voip.requestMicrophoneAccess();
    }

    onSelectAudioDevice(field, ev) {
        this.voip.state[field] = ev.target.value;
    }

    // ------------------------------------------------------------------
    // Recent / Search / History Interactions
    // ------------------------------------------------------------------

    onRecentSearchInput(ev) {
        const val = ev.target.value;
        this.voip.state.recentSearch = val;
        this.voip.state.expandedContactId = null;
        clearTimeout(this._searchTimer);
        this._searchTimer = setTimeout(() => {
            if (val.trim()) {
                this.voip.searchContacts(val.trim());
            } else {
                this.voip.state.contacts = [];
            }
        }, 160);
    }

    clearRecentSearch() {
        this.voip.state.recentSearch = "";
        this.voip.state.contacts = [];
        this.voip.state.expandedContactId = null;
    }

    toggleExpandCall(callId) {
        this.voip.state.expandedCallId =
            this.voip.state.expandedCallId === callId ? null : callId;
    }

    toggleExpandContact(contactId) {
        this.voip.state.expandedContactId =
            this.voip.state.expandedContactId === contactId ? null : contactId;
    }

    async onCallFromRecent(call, ev) {
        ev?.stopPropagation();
        await this.voip.placeCall({
            phoneNumber: call.phone_number,
            partner: call.partner || null,
            resModel: call.partner ? "res.partner" : false,
            resId: call.partner?.id || false,
        });
    }

    async onCallFromContact(contact, ev) {
        ev?.stopPropagation();
        await this.voip.placeCall({
            phoneNumber: contact.phone,
            partner: contact,
            resModel: "res.partner",
            resId: contact.id,
        });
    }

    // ------------------------------------------------------------------
    // Activities Interactions
    // ------------------------------------------------------------------

    onActivitiesSearchInput(ev) {
        const val = ev.target.value;
        this.voip.state.activitiesSearch = val;
        clearTimeout(this._actSearchTimer);
        this._actSearchTimer = setTimeout(() => {
            this.voip.loadActivities(val);
        }, 180);
    }

    clearActivitiesSearch() {
        this.voip.state.activitiesSearch = "";
        this.voip.loadActivities("");
    }

    toggleExpandActivity(actId) {
        this.voip.state.expandedActivityId =
            this.voip.state.expandedActivityId === actId ? null : actId;
    }

    async onCallFromActivity(act, ev) {
        ev?.stopPropagation();
        await this.voip.placeCall({
            phoneNumber: act.phone,
            partner: act.partner || null,
            activityId: act.id,
            resModel: act.res_model || false,
            resId: act.res_id || false,
        });
    }

    onConfirmCancelActivity(act) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Cancel Activity"),
            body: _t("Are you sure you want to cancel this scheduled call activity?"),
            confirmLabel: _t("Cancel Activity"),
            confirm: async () => {
                await this.voip.cancelActivity(act.id);
            },
            cancel: () => {},
        });
    }

    async onOpenAllActivities() {
        this.voip.hideSoftphone();
        await this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("My Activities"),
            res_model: "mail.activity",
            view_mode: "list,form",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [["user_id", "=", user.userId]],
            context: { search_default_activities_my: 1 },
            target: "current",
        }).catch(async () => {
            await this.action.doAction("mail.mail_activity_action");
        });
    }

    // ------------------------------------------------------------------
    // Keypad & T9 Interactions
    // ------------------------------------------------------------------

    toggleCountryMenu() {
        this.local.countryMenuOpen = !this.local.countryMenuOpen;
        this.local.countrySearch = "";
    }

    async onPickCountry(country) {
        this.local.countryMenuOpen = false;
        this.local.countrySearch = "";
        await this.voip.switchDialCountry(country);
        // R62.2: sync the input value right after the country change so a
        // following backspace operates on the rewritten number.
        this._syncDialInputElement();
    }

    _syncDialInputElement() {
        const el = this.dialInputRef();
        if (!el) {
            return;
        }
        const value = this.voip.state.dialInput || "";
        if (el.value !== value) {
            el.value = value;
        }
        // Move the cursor to the end only after the value is up to date.
        try {
            el.setSelectionRange(value.length, value.length);
        } catch {
            // input types without selection support (for example email)
        }
    }

    onDialInput(ev) {
        this.voip.state.dialInput = ev.target.value;
        this.voip.state.dialTouched = true;
        this._scheduleT9Lookup();
    }

    onDialKeyDown(ev) {
        if (ev.key === "Enter" && this.voip.state.dialInput.trim()) {
            ev.preventDefault();
            this.onDialCall();
        }
    }

    _scheduleT9Lookup() {
        clearTimeout(this._t9Timer);
        this._t9Timer = setTimeout(() => {
            this.voip.updateDialSuggestions();
        }, 120);
    }

    onKeypadPointerDown(keyObj) {
        this._longPressFired = false;
        clearTimeout(this._longPressTimer);
        if (keyObj.isPlus || keyObj.isVoicemail) {
            this._longPressTimer = setTimeout(() => {
                this._longPressFired = true;
                if (keyObj.isPlus) {
                    this.voip.state.dialInput += "+";
                    this.voip.state.dialTouched = true;
                    this._parseDialNumber().then(() => this._scheduleT9Lookup());
                } else if (keyObj.isVoicemail && this.voip.state.config.voicemailCode) {
                    this.voip.placeCall({
                        phoneNumber: this.voip.state.config.voicemailCode,
                    });
                }
            }, 500);
        }
    }

    async onKeypadPointerUp(keyObj) {
        clearTimeout(this._longPressTimer);
        if (this._longPressFired) {
            this._longPressFired = false;
            return;
        }
        playDtmfTone(keyObj.digit);
        this.voip.state.dialInput += keyObj.digit;
        this.voip.state.dialTouched = true;
        await this._parseDialNumber();
        this._scheduleT9Lookup();
    }

    async _parseDialNumber() {
        await this.voip.parseDialNumber();
        this._syncDialInputElement();
    }

    onKeypadPointerLeave() {
        clearTimeout(this._longPressTimer);
    }

    onBackspaceDown() {
        this._longPressFired = false;
        clearTimeout(this._longPressTimer);
        this._longPressTimer = setTimeout(() => {
            this._longPressFired = true;
            this.voip.state.dialInput = "";
            this.voip.state.dialTouched = true;
            this.voip.updateDialSuggestions("");
        }, 500);
    }

    onBackspaceUp() {
        clearTimeout(this._longPressTimer);
        if (this._longPressFired) {
            this._longPressFired = false;
            return;
        }
        this.voip.state.dialInput = this.voip.state.dialInput.slice(0, -1);
        this.voip.state.dialTouched = true;
        this._syncDialInputElement();
        this._scheduleT9Lookup();
    }

    async onDialCall() {
        const num = this.voip.state.dialInput.trim();
        if (!num) {
            return;
        }
        const topMatch = this.voip.state.t9Matches.find(
            (c) => c.phone === num || c.phone_sanitized === num
        );
        await this.voip.placeCall({
            phoneNumber: num,
            partner: topMatch || null,
            resModel: topMatch ? "res.partner" : false,
            resId: topMatch?.id || false,
        });
    }

    // ------------------------------------------------------------------
    // Active Call, DTMF, Transfer & Add Call Interactions
    // ------------------------------------------------------------------

    onGlobalKeyDown(ev) {
        if (!this.voip.state.isOpen || !this.frontSession) {
            return;
        }
        if (this.voip.state.inCallSubView !== "keypad") {
            return;
        }
        const tag = ev.target?.tagName?.toLowerCase();
        if (tag === "input" || tag === "textarea") {
            return;
        }
        if (/^[0-9*#]$/.test(ev.key)) {
            ev.preventDefault();
            this.voip.sendInCallDtmf(ev.key);
        }
    }

    toggleInCallKeypad() {
        this.voip.state.inCallSubView =
            this.voip.state.inCallSubView === "keypad" ? "main" : "keypad";
    }

    onTransferSearchInput(ev) {
        const val = ev.target.value;
        this.voip.state.transferSearch = val;
        clearTimeout(this._searchTimer);
        this._searchTimer = setTimeout(() => {
            this.voip.searchTransferContacts(val.trim());
        }, 150);
    }

    onTransferKeyClick(digit) {
        playDtmfTone(digit);
        this.voip.state.transferDialInput += digit;
    }

    onPickTransferContact(contact) {
        if (this.voip.state.inCallSubView === "add_call") {
            this.voip.placeCall({
                phoneNumber: contact.phone,
                partner: contact,
                resModel: "res.partner",
                resId: contact.id,
            });
            return;
        }
        this.voip.selectTransferTarget({
            name: contact.name,
            phone: contact.phone,
            avatar_url: contact.avatar_url,
            partner: contact,
        });
    }

    onSubmitTransferDial() {
        const num = this.voip.state.transferDialInput.trim();
        if (!num) {
            return;
        }
        if (this.voip.state.inCallSubView === "add_call") {
            this.voip.placeCall({ phoneNumber: num });
            return;
        }
        this.voip.selectTransferTarget({
            name: num,
            phone: num,
            avatar_url: "",
            partner: null,
        });
    }

    backToMainInCall() {
        if (this.voip.state.inCallSubView === "transfer_confirm") {
            this.voip.state.inCallSubView = "transfer_pick";
            return;
        }
        this.voip.state.inCallSubView = "main";
        this.voip.state.transferTarget = null;
    }
}
