// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { markRaw, proxy } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { adoptParsedDial, buildCallActionItems, playDtmfTone, resolveActionContact } from "./voip_utils";

const INDEFINITE_DND_UTC = "9999-12-31 00:00:00";

export function createVoipService(env, { orm, action, notification, bus_service, dialog }) {
    // R62.1: the dialer selection is one reactive object that is mutated in
    // place when prefill or a country change assigns its fields, so the
    // keypad keeps observing the same selection object.
    const selection = proxy({
        country: null,
        input: "",
        touched: false,
    });
    const state = proxy({
        dialSelection: selection,
        get dialInput() {
            return selection.input;
        },
        set dialInput(value) {
            selection.input = value;
        },
        get dialTouched() {
            return selection.touched;
        },
        set dialTouched(value) {
            selection.touched = value;
        },
        get dialCountry() {
            return selection.country;
        },
        set dialCountry(value) {
            selection.country = value;
        },
        ready: false,
        config: {
            mode: false,
            providerId: false,
            providerName: "",
            missedCalls: 0,
            pbxAddress: "",
            webSocketUrl: "",
            recordingPolicy: "disabled",
            voicemailCode: "",
            username: "",
            hasSecret: false,
            externalDeviceNumber: "",
            shouldCallFromAnotherDevice: false,
            howToCallOnMobile: "ask",
            doNotDisturbUntilDt: false,
            ringConcurrentCalls: false,
            isVoipOfficer: false,
            isVoipAdmin: false,
            defaultCountry: false,
        },
        isOpen: false,
        activeTab: "recent", // 'recent' | 'keypad' | 'activities'
        // Recent / Contacts / History / Activities state
        recentCalls: [],
        recentHasMore: true,
        recentSearch: "",
        expandedCallId: null,
        historyPartner: null, // { id, name } when drilling into Calls with <Contact>
        historyCalls: [],
        contacts: [],
        contactsTotal: 0,
        expandedContactId: null,
        activities: [],
        activitiesSearch: "",
        expandedActivityId: null,
        // Keypad state
        countries: [],
        t9Matches: [],
        t9Total: 0,
        showAllT9Matches: false,
        // Active call / multi-session / transfer / summary state
        sessions: [], // array of session objects
        frontSessionId: null,
        inCallSubView: "main", // 'main' | 'keypad' | 'transfer_pick' | 'transfer_confirm' | 'add_call'
        inCallDtmfInput: "",
        transferTarget: null, // { name, phone, avatar_url, partner_id }
        transferSearch: "",
        transferTab: "contacts", // 'contacts' | 'keypad'
        transferDialInput: "",
        transferContacts: [],
        summaryCard: null, // { call, outcomeLabel, durationSec, progress, partner, phone }
        // Microphone & audio status
        hasWebRTC: Boolean(window.RTCPeerConnection && navigator.mediaDevices),
        micStatus: "unknown", // 'granted' | 'denied' | 'unavailable' | 'unknown'
        audioDevices: [],
        selectedMicId: "",
        selectedSpeakerId: "",
        selectedRingtoneId: "",
        uploadingRecordings: 0,
        configError: null,
    });

    // R62.1: build the service around its reactive proxy. The proxy is created
    // first and every member (timers, user agent, dialog, subscriptions) reads
    // and writes it, so callbacks registered during construction observe the
    // same reactive object that is returned to the caller.
    const service = proxy({});
    service.state = markRaw(state);
    service.dialog = dialog;
    service.notification = notification;
    service.userAgent = null;
    service.nextSessionSeq = 1;
    service.clockInterval = null;
    service.summaryTimer = null;
    service.activeMediaRecorders = markRaw(new Map());

    // ------------------------------------------------------------------
    // Computed Helpers
    // ------------------------------------------------------------------

    function getFrontSession() {
        return state.sessions.find((s) => s.id === state.frontSessionId) || state.sessions[0] || null;
    }

    function getBackgroundSessions() {
        const front = getFrontSession();
        return state.sessions.filter((s) => !front || s.id !== front.id);
    }

    function hasLiveSession() {
        return state.sessions.some((s) => s.status === "calling" || s.status === "ongoing" || s.status === "incoming");
    }

    function isDndActive() {
        const raw = state.config.doNotDisturbUntilDt;
        if (!raw) {
            return false;
        }
        if (raw.startsWith("9999-")) {
            return true;
        }
        const parsed = new Date(raw.replace(" ", "T") + "Z");
        return !Number.isNaN(parsed.getTime()) && parsed.getTime() > Date.now();
    }

    function canPlaceCalls() {
        if (state.config.mode === "demo") {
            return true;
        }
        if (state.config.mode === "prod") {
            return Boolean(
                state.hasWebRTC &&
                    state.config.webSocketUrl &&
                    state.config.pbxAddress &&
                    state.config.username &&
                    state.config.hasSecret
            );
        }
        return false;
    }

    function getConfigError() {
        if (state.config.mode === "demo") {
            return null;
        }
        if (state.config.mode === "prod") {
            if (!state.hasWebRTC) {
                return {
                    title: _t("Browser calling unavailable"),
                    message: _t(
                        "Your browser does not provide WebRTC real-time audio support required for browser calls."
                    ),
                };
            }
            if (!state.config.webSocketUrl || !state.config.pbxAddress) {
                return {
                    title: _t("Provider server not configured"),
                    message: _t(
                        "Configure the provider WebSocket URL and PBX Server IP before placing production calls."
                    ),
                };
            }
            if (!state.config.username || !state.config.hasSecret) {
                return {
                    title: _t("Missing SIP credentials"),
                    message: _t(
                        "Enter your Phone Username and Secret in Preferences or ask an administrator."
                    ),
                };
            }
        }
        return null;
    }

    // ------------------------------------------------------------------
    // Beforeunload Protection (R14) & Active Call Timer
    // ------------------------------------------------------------------

    function syncBeforeUnload() {
        if (hasLiveSession()) {
            window.addEventListener("beforeunload", onBeforeUnload);
            if (!service.clockInterval) {
                service.clockInterval = setInterval(() => {
                    const now = Date.now();
                    for (const sess of state.sessions) {
                        if (sess.status === "ongoing" && sess.answeredAt) {
                            sess.elapsedSeconds = Math.max(0, Math.floor((now - sess.answeredAt) / 1000));
                        }
                    }
                }, 1000);
            }
        } else {
            window.removeEventListener("beforeunload", onBeforeUnload);
            if (service.clockInterval) {
                clearInterval(service.clockInterval);
                service.clockInterval = null;
            }
        }
    }

    function onBeforeUnload(ev) {
        if (hasLiveSession()) {
            ev.preventDefault();
            ev.returnValue = "";
            return "";
        }
    }

    // ------------------------------------------------------------------
    // Audio Device Enumeration & Microphone Check
    // ------------------------------------------------------------------

    async function refreshAudioDevices() {
        if (!navigator.mediaDevices?.enumerateDevices) {
            state.micStatus = "unavailable";
            state.audioDevices = [];
            return;
        }
        try {
            const devices = await navigator.mediaDevices.enumerateDevices();
            state.audioDevices = devices.map((d, i) => ({
                deviceId: d.deviceId || `dev_${i}`,
                kind: d.kind,
                label:
                    d.label ||
                    (d.kind === "audioinput"
                        ? _t("Default Microphone")
                        : _t("Default Speaker")),
            }));
            const hasMic = devices.some((d) => d.kind === "audioinput");
            if (!hasMic) {
                state.micStatus = "unavailable";
            } else if (navigator.permissions?.query) {
                try {
                    const perm = await navigator.permissions.query({ name: "microphone" });
                    state.micStatus = perm.state === "denied" ? "denied" : perm.state === "granted" ? "granted" : "unavailable";
                } catch {
                    state.micStatus = devices.some((d) => d.kind === "audioinput" && d.label)
                        ? "granted"
                        : "unavailable";
                }
            } else {
                state.micStatus = "unavailable";
            }
        } catch {
            state.micStatus = "unavailable";
            state.audioDevices = [];
        }
    }

    async function requestMicrophoneAccess() {
        if (!navigator.mediaDevices?.getUserMedia) {
            state.micStatus = "unavailable";
            return false;
        }
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            stream.getTracks().forEach((t) => t.stop());
            state.micStatus = "granted";
            await refreshAudioDevices();
            return true;
        } catch {
            state.micStatus = "denied";
            return false;
        }
    }

    // ------------------------------------------------------------------
    // UserAgent Lifecycle & Config Initialization
    // ------------------------------------------------------------------

    async function initUserAgent() {
        if (service.userAgent) {
            await service.userAgent.stop();
            service.userAgent = null;
        }
        state.configError = getConfigError();
        const callbacks = {
            onAccepted: (sid, media) => handleSessionAccepted(sid, media),
            onRejected: (sid) => handleSessionEnded(sid, "rejected"),
            onAborted: (sid) => handleSessionEnded(sid, "aborted"),
            onTerminated: (sid, opts) => handleSessionEnded(sid, "terminated", opts),
            onHoldChanged: (sid, held) => {
                const s = state.sessions.find((x) => x.id === sid);
                if (s) {
                    s.isHeld = held;
                }
            },
            onMuteChanged: (sid, muted) => {
                const s = state.sessions.find((x) => x.id === sid);
                if (s) {
                    s.isMuted = muted;
                }
            },
            onIncoming: (info) => handleIncomingCall(info),
        };
        if (state.config.mode === "demo") {
            await loadBundle("voip.assets_sip_demo");
            const mod = odoo.loader.modules.get("@voip/sip/demo_user_agent");
            if (mod?.DemoVoipUserAgent) {
                service.userAgent = markRaw(new mod.DemoVoipUserAgent(callbacks));
                await service.userAgent.start();
            }
        } else if (state.config.mode === "prod" && !state.configError) {
            await loadBundle("voip.assets_sip_prod");
            const mod = odoo.loader.modules.get("@voip/sip/prod_user_agent");
            if (mod?.ProdVoipUserAgent) {
                service.userAgent = markRaw(new mod.ProdVoipUserAgent(state.config, callbacks));
                await service.userAgent.start();
            }
        }
    }

    async function loadConfig() {
        try {
            const cfg = await orm.call("res.users", "get_current_voip_config", []);
            if (cfg && typeof cfg === "object") {
                Object.assign(state.config, cfg);
                if (!state.dialCountry && cfg.defaultCountry) {
                    state.dialCountry = cfg.defaultCountry;
                }
            }
            state.ready = true;
            await initUserAgent();
        } catch {
            state.ready = true;
        }
    }

    async function loadCountries() {
        if (state.countries.length) {
            return;
        }
        try {
            state.countries = (await orm.call("res.country", "get_voip_countries", [])) || [];
            if (!state.dialCountry && state.countries.length) {
                state.dialCountry =
                    state.countries.find((c) => c.code === "US") || state.countries[0];
            }
        } catch {
            state.countries = [];
        }
    }

    // ------------------------------------------------------------------
    // Data Loaders (Recent, Contacts, Activities, T9)
    // ------------------------------------------------------------------

    async function loadRecentCalls({ append = false } = {}) {
        const offset = append ? state.recentCalls.length : 0;
        const limit = 13;
        const rows =
            (await orm.call("voip.call", "get_recent_phone_calls", [], {
                offset,
                limit,
                search_terms: "",
            })) || [];
        if (append) {
            const seen = new Set(state.recentCalls.map((r) => r.id));
            state.recentCalls = [...state.recentCalls, ...rows.filter((r) => !seen.has(r.id))];
        } else {
            state.recentCalls = rows;
        }
        state.recentHasMore = rows.length >= limit;
    }

    async function openContactHistory(partner) {
        if (!partner?.id) {
            return;
        }
        state.historyPartner = partner;
        state.expandedCallId = null;
        const rows =
            (await orm.call("voip.call", "get_recent_phone_calls", [], {
                offset: 0,
                limit: 30,
                partner_id: partner.id,
            })) || [];
        state.historyCalls = rows;
    }

    function closeContactHistory() {
        state.historyPartner = null;
        state.historyCalls = [];
    }

    async function searchContacts(term, { append = false, internalFirst = false } = {}) {
        const offset = append ? state.contacts.length : 0;
        const res = await orm.call("res.partner", "get_contacts", [], {
            offset,
            limit: 13,
            search_terms: term || "",
            internal_users_first: internalFirst,
            prioritized_contacts_limit: 3,
        });
        const items = res?.contacts || [];
        state.contactsTotal = res?.total || items.length;
        if (append) {
            const seen = new Set(state.contacts.map((c) => c.id));
            state.contacts = [...state.contacts, ...items.filter((c) => !seen.has(c.id))];
        } else {
            state.contacts = items;
        }
    }

    async function searchTransferContacts(term) {
        const activePartnerIds = new Set(
            state.sessions.map((s) => s.partner?.id).filter(Boolean)
        );
        const res = await orm.call("res.partner", "get_contacts", [], {
            offset: 0,
            limit: 20,
            search_terms: term || "",
            internal_users_first: true,
            prioritized_contacts_limit: 3,
        });
        state.transferContacts = (res?.contacts || []).filter(
            (c) => !activePartnerIds.has(c.id)
        );
    }

    async function loadActivities(searchTerms = state.activitiesSearch) {
        const items =
            (await orm.call("mail.activity", "get_today_call_activities", [], {
                search_terms: searchTerms || "",
            })) || [];
        state.activities = items;
    }

    async function updateDialSuggestions(query = state.dialInput) {
        // R62.2: the debounced callback takes no event argument; it reads the
        // current dial input unless an explicit query is given.
        const q = String(query || "").trim();
        if (!q) {
            state.t9Matches = [];
            state.t9Total = 0;
            state.showAllT9Matches = false;
            return;
        }
        const res = await orm.call("res.partner", "get_contacts", [], {
            offset: 0,
            limit: 13,
            search_terms: q,
            prioritized_contacts_limit: 3,
        });
        if (state.dialInput.trim() !== q) {
            // A newer keystroke already changed the input; drop this answer.
            return;
        }
        state.t9Matches = res?.contacts || [];
        state.t9Total = res?.total || state.t9Matches.length;
    }

    async function switchDialCountry(targetCountry) {
        const prev = state.dialCountry;
        state.dialCountry = targetCountry;
        if (state.dialInput.trim()) {
            try {
                const res = await rpc("/voip/update_country_code", {
                    data: {
                        phone_number: state.dialInput,
                        iso: prev?.code || "",
                        itu: prev?.phone_code || "",
                    },
                    target_country_data: {
                        iso: targetCountry.code,
                        itu: targetCountry.phone_code,
                    },
                });
                if (res?.phone_number) {
                    state.dialInput = res.phone_number;
                }
            } catch {
                // ignore
            }
        }
    }

    // R62.2: parse the typed number and adopt its formatted value when valid.
    // The country is assigned on the existing selection object, and a result
    // for a number that is no longer the current input is discarded.
    let parseCounter = 0;

    async function parseDialNumber(query = state.dialInput) {
        const typed = String(query || "");
        if (!typed.trim()) {
            return false;
        }
        const seq = ++parseCounter;
        try {
            const parsed = await rpc("/voip/parse_phone_number", {
                data: {
                    phone_number: typed,
                    iso: state.dialCountry?.code || "",
                    itu: state.dialCountry?.phone_code || "",
                },
            });
            if (seq !== parseCounter) {
                return false;
            }
            // stale answer for a number that changed meanwhile is discarded
            if (!adoptParsedDial(selection, typed, parsed)) {
                return false;
            }
            return parsed;
        } catch {
            return false;
        }
    }

    // ------------------------------------------------------------------
    // Active Form Auto-Prefill (A7)
    // ------------------------------------------------------------------

    async function tryAutoPrefillFromCurrentController() {
        try {
            const ctrl = action.currentController;
            const props = ctrl?.props;
            const resModel = props?.resModel;
            const resId = props?.resId;
            if (!resModel || !resId || state.dialTouched || hasLiveSession()) {
                return;
            }
            const data = await orm.call("voip.call", "get_prefill_data", [resModel, resId]);
            if (data?.phone_number) {
                if (state.dialTouched) {
                    return;
                }
                state.dialInput = data.phone_number;
                state.activeTab = "keypad";
                await parseDialNumber(data.phone_number);
                await updateDialSuggestions(data.phone_number);
            }
        } catch {
            // ignore prefill lookup errors
        }
    }

    // ------------------------------------------------------------------
    // Softphone Open / Hide / Tab Navigation
    // ------------------------------------------------------------------

    async function openSoftphone({ skipPrefill = false } = {}) {
        state.isOpen = true;
        if (state.config.missedCalls > 0) {
            state.config.missedCalls = 0;
            orm.call("res.users", "reset_last_seen_phone_call", []).catch(() => {});
        }
        await Promise.all([loadRecentCalls(), loadActivities(), loadCountries(), refreshAudioDevices()]);
        if (!skipPrefill && !hasLiveSession() && !state.dialTouched) {
            await tryAutoPrefillFromCurrentController();
        }
    }

    function hideSoftphone() {
        state.isOpen = false;
    }

    async function toggleSoftphone() {
        if (state.isOpen) {
            hideSoftphone();
        } else {
            await openSoftphone();
        }
    }

    async function setActiveTab(tab) {
        state.activeTab = tab;
        state.summaryCard = null;
        if (tab === "recent") {
            await loadRecentCalls();
        } else if (tab === "activities") {
            await loadActivities();
        } else if (tab === "keypad") {
            await loadCountries();
        }
    }

    // ------------------------------------------------------------------
    // Do Not Disturb (A9)
    // ------------------------------------------------------------------

    async function setDoNotDisturb(durationMinutes) {
        let untilDt = false;
        if (durationMinutes === "forever") {
            untilDt = INDEFINITE_DND_UTC;
        } else if (typeof durationMinutes === "number" && durationMinutes > 0) {
            const target = new Date(Date.now() + durationMinutes * 60 * 1000);
            untilDt = target.toISOString().replace("T", " ").slice(0, 19);
        }
        state.config.doNotDisturbUntilDt = untilDt;
        try {
            const uid = user.userId;
            if (uid) {
                await orm.write("res.users", [uid], { do_not_disturb_until_dt: untilDt });
            }
        } catch {
            // Best-effort persistence; local state already updated
        }
    }

    // ------------------------------------------------------------------
    // Call Initiation, Session Control, Recording & Transfer (A8)
    // ------------------------------------------------------------------

    async function placeCall({
        phoneNumber,
        partner = null,
        activityId = false,
        resModel = false,
        resId = false,
        isConsultForSessionId = null,
    }) {
        const number = String(phoneNumber || "").trim();
        if (!number) {
            return;
        }
        if (!state.ready) {
            await loadConfig();
        }
        if (!service.userAgent) {
            await initUserAgent();
        }
        state.isOpen = true;
        state.summaryCard = null;
        state.inCallSubView = "main";
        state.inCallDtmfInput = "";

        if (state.configError) {
            return;
        }

        // Hold any currently ongoing front session when adding a call or consulting
        for (const existing of state.sessions) {
            if (existing.status === "ongoing" && !existing.isHeld) {
                await toggleHold(existing.id, true);
            }
        }

        const localId = service.nextSessionSeq++;
        const callRecord = await orm.call("voip.call", "create_and_format", [], {
            phone_number: number,
            direction: "outgoing",
            partner_id: partner?.id || false,
            activity_id: activityId || false,
            res_model: resModel || false,
            res_id: resId || false,
        });

        const session = proxy({
            id: localId,
            callId: callRecord.id,
            phoneNumber: callRecord.phone_number_formatted || number,
            rawPhoneNumber: number,
            partner: callRecord.partner || partner || null,
            direction: "outgoing",
            status: "calling", // 'calling' | 'ongoing' | 'incoming'
            isHeld: false,
            isMuted: false,
            isRecording: false,
            recordingStartMs: 0,
            answeredAt: null,
            elapsedSeconds: 0,
            activityId: callRecord.activity_id || activityId || false,
            activityPartner: callRecord.activity_partner || null,
            consultForSessionId: isConsultForSessionId,
            localStream: null,
            remoteStream: null,
        });

        state.sessions = [...state.sessions, session];
        state.frontSessionId = localId;
        syncBeforeUnload();

        if (service.userAgent) {
            const res = await service.userAgent.invite(localId, number);
            session.localStream = res?.localStream || null;
            session.remoteStream = res?.remoteStream || null;
        }
        await loadRecentCalls();
    }

    async function handleIncomingCall({ phoneNumber, controlHandle }) {
        if (isDndActive()) {
            return;
        }
        if (hasLiveSession() && !state.config.ringConcurrentCalls) {
            return;
        }
        const callRecord = await orm.call("voip.call", "get_or_create", [], {
            phone_number: phoneNumber,
            direction: "incoming",
            control_handle: controlHandle || false,
        });
        const localId = service.nextSessionSeq++;
        const session = proxy({
            id: localId,
            callId: callRecord.id,
            phoneNumber: callRecord.phone_number_formatted || phoneNumber,
            rawPhoneNumber: phoneNumber,
            partner: callRecord.partner || null,
            direction: "incoming",
            status: "incoming",
            isHeld: false,
            isMuted: false,
            isRecording: false,
            recordingStartMs: 0,
            answeredAt: null,
            elapsedSeconds: 0,
            activityId: callRecord.activity_id || false,
            activityPartner: callRecord.activity_partner || null,
            consultForSessionId: null,
        });
        state.sessions = [...state.sessions, session];
        if (!state.frontSessionId) {
            state.frontSessionId = localId;
        }
        state.isOpen = true;
        syncBeforeUnload();
    }

    async function acceptIncomingCall(sessionId) {
        const sess = state.sessions.find((s) => s.id === sessionId);
        if (!sess) {
            return;
        }
        if (service.userAgent?.accept) {
            await service.userAgent.accept(sessionId);
        } else {
            await handleSessionAccepted(sessionId, {});
        }
    }

    async function rejectIncomingCall(sessionId) {
        const sess = state.sessions.find((s) => s.id === sessionId);
        if (!sess) {
            return;
        }
        if (service.userAgent?.reject) {
            await service.userAgent.reject(sessionId);
        } else {
            await handleSessionEnded(sessionId, "rejected");
        }
    }

    async function handleSessionAccepted(sessionId, media = {}) {
        const sess = state.sessions.find((s) => s.id === sessionId);
        if (!sess || sess.status === "ongoing") {
            return;
        }
        sess.status = "ongoing";
        sess.answeredAt = Date.now();
        sess.elapsedSeconds = 0;
        if (media.localStream) {
            sess.localStream = media.localStream;
        }
        if (media.remoteStream) {
            sess.remoteStream = media.remoteStream;
        }
        try {
            await orm.call("voip.call", "start_call", [[sess.callId]]);
        } catch {
            // ignore
        }
        if (state.config.recordingPolicy === "always") {
            startSessionRecording(sess).catch(() => {});
        }
        syncBeforeUnload();
    }

    async function hangupSession(sessionId) {
        const sess = state.sessions.find((s) => s.id === sessionId);
        if (!sess) {
            return;
        }
        const wasAnswered = sess.status === "ongoing";
        if (sess.isRecording) {
            await stopSessionRecording(sess);
        }
        if (service.userAgent) {
            await service.userAgent.hangup(sessionId, wasAnswered);
        } else {
            await handleSessionEnded(sessionId, wasAnswered ? "terminated" : "aborted");
        }
    }

    async function handleSessionEnded(sessionId, outcome, opts = {}) {
        const sess = state.sessions.find((s) => s.id === sessionId);
        if (!sess) {
            return;
        }
        if (sess.isRecording) {
            await stopSessionRecording(sess);
        }
        const durationSec = sess.elapsedSeconds || 0;
        const callId = sess.callId;
        const partner = sess.partner;
        const phone = sess.phoneNumber;
        const rawPhone = sess.rawPhoneNumber;
        const activityId = sess.activityId;

        state.sessions = state.sessions.filter((s) => s.id !== sessionId);
        if (state.frontSessionId === sessionId) {
            state.frontSessionId = state.sessions[0]?.id || null;
            state.inCallSubView = "main";
            state.inCallDtmfInput = "";
            state.transferTarget = null;
        }
        syncBeforeUnload();

        try {
            if (outcome === "terminated") {
                await orm.call("voip.call", "end_call", [[callId]]);
            } else if (outcome === "aborted") {
                await orm.call("voip.call", "abort_call", [[callId]]);
            } else if (outcome === "rejected") {
                await orm.call("voip.call", "reject_call", [[callId]]);
            } else if (outcome === "missed") {
                await orm.call("voip.call", "miss_call", [[callId]]);
            }
        } catch {
            // ignore server sync error
        }

        if (!state.sessions.length && !opts.silent) {
            const hhmm = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
            let heading = _t("Lasted: %s", formatClockSimple(durationSec));
            if (outcome === "aborted") {
                heading = _t("Call cancelled (%s)", hhmm);
            } else if (outcome === "rejected") {
                heading = _t("Call declined (%s)", hhmm);
            } else if (outcome === "missed") {
                heading = _t("Call Missed (%s)", hhmm);
            } else if (opts.transferred) {
                heading = _t("Call transferred (%s)", hhmm);
            }
            showCallSummary({
                callId,
                partner,
                phone,
                rawPhone,
                activityId,
                heading,
                durationSec,
            });
        }
        await Promise.all([loadRecentCalls(), loadActivities()]);
    }

    function formatClockSimple(secs) {
        const m = String(Math.floor(secs / 60)).padStart(2, "0");
        const s = String(secs % 60).padStart(2, "0");
        return `${m}:${s}`;
    }

    function showCallSummary(info) {
        if (service.summaryTimer) {
            clearTimeout(service.summaryTimer);
            service.summaryTimer = null;
        }
        state.summaryCard = info;
        service.summaryTimer = setTimeout(() => {
            state.summaryCard = null;
            service.summaryTimer = null;
        }, 3000);
    }

    function dismissCallSummary() {
        if (service.summaryTimer) {
            clearTimeout(service.summaryTimer);
            service.summaryTimer = null;
        }
        state.summaryCard = null;
    }

    async function toggleHold(sessionId, forceState = null) {
        const sess = state.sessions.find((s) => s.id === sessionId);
        if (!sess || sess.status !== "ongoing") {
            return;
        }
        const next = forceState !== null ? Boolean(forceState) : !sess.isHeld;
        if (service.userAgent) {
            await service.userAgent.setHold(sessionId, next);
        } else {
            sess.isHeld = next;
        }
    }

    async function toggleMute(sessionId) {
        const sess = state.sessions.find((s) => s.id === sessionId);
        if (!sess) {
            return;
        }
        const next = !sess.isMuted;
        if (service.userAgent) {
            await service.userAgent.setMute(sessionId, next);
        } else {
            sess.isMuted = next;
        }
    }

    async function sendInCallDtmf(digit) {
        const sess = getFrontSession();
        if (!sess) {
            return;
        }
        playDtmfTone(digit);
        state.inCallDtmfInput += String(digit);
        if (service.userAgent) {
            await service.userAgent.sendDtmf(sess.id, digit);
        }
    }

    async function switchFrontSession(sessionId) {
        const target = state.sessions.find((s) => s.id === sessionId);
        if (!target) {
            return;
        }
        const prev = getFrontSession();
        if (prev && prev.id !== target.id && prev.status === "ongoing" && !prev.isHeld) {
            await toggleHold(prev.id, true);
        }
        state.frontSessionId = target.id;
        state.inCallSubView = "main";
        if (target.status === "ongoing" && target.isHeld) {
            await toggleHold(target.id, false);
        }
    }

    // ------------------------------------------------------------------
    // Transfer Flows (Blind & Attended)
    // ------------------------------------------------------------------

    async function openTransferPicker() {
        const front = getFrontSession();
        if (!front) {
            return;
        }
        if (front.consultForSessionId) {
            // Confirm attended transfer bridging primary + consult session
            const primaryId = front.consultForSessionId;
            if (service.userAgent) {
                await service.userAgent.attendedTransfer(primaryId, front.id);
            } else {
                await handleSessionEnded(primaryId, "terminated", { transferred: true, silent: true });
                await handleSessionEnded(front.id, "terminated", { transferred: true });
            }
            return;
        }
        state.inCallSubView = "transfer_pick";
        state.transferSearch = "";
        state.transferTab = "contacts";
        state.transferDialInput = "";
        state.transferTarget = null;
        await searchTransferContacts("");
    }

    async function openAddCallPicker() {
        state.inCallSubView = "add_call";
        state.transferSearch = "";
        state.transferTab = "contacts";
        state.transferDialInput = "";
        await searchTransferContacts("");
    }

    function selectTransferTarget(target) {
        state.transferTarget = target;
        state.inCallSubView = "transfer_confirm";
    }

    async function executeBlindTransfer() {
        const front = getFrontSession();
        const target = state.transferTarget;
        if (!front || !target?.phone) {
            return;
        }
        state.inCallSubView = "main";
        state.transferTarget = null;
        if (service.userAgent) {
            await service.userAgent.blindTransfer(front.id, target.phone);
        } else {
            await handleSessionEnded(front.id, "terminated", { transferred: true });
        }
    }

    async function executeAttendedConsult() {
        const front = getFrontSession();
        const target = state.transferTarget;
        if (!front || !target?.phone) {
            return;
        }
        state.inCallSubView = "main";
        state.transferTarget = null;
        await placeCall({
            phoneNumber: target.phone,
            partner: target.partner || null,
            isConsultForSessionId: front.id,
        });
    }

    // ------------------------------------------------------------------
    // Call Recording via Web Audio + MediaRecorder (R10)
    // ------------------------------------------------------------------

    async function toggleRecording(sessionId) {
        const sess = state.sessions.find((s) => s.id === sessionId);
        if (!sess || sess.status !== "ongoing") {
            return;
        }
        if (state.config.recordingPolicy !== "user") {
            return;
        }
        if (sess.isRecording) {
            await stopSessionRecording(sess);
        } else {
            await startSessionRecording(sess);
        }
    }

    async function startSessionRecording(sess) {
        if (sess.isRecording) {
            return;
        }
        sess.isRecording = true;
        sess.recordingStartMs = (sess.elapsedSeconds || 0) * 1000;
        if (typeof window.MediaRecorder === "undefined") {
            return;
        }
        try {
            let stream = sess.localStream;
            if (!stream && navigator.mediaDevices?.getUserMedia) {
                stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                sess.localStream = stream;
            }
            if (!stream) {
                return;
            }
            // Mix local & remote tracks with 1/sqrt(2) gain if remote audio exists
            let recordStream = stream;
            if (sess.remoteStream && sess.remoteStream.getAudioTracks().length) {
                const AudioCtx = window.AudioContext || window.webkitAudioContext;
                if (AudioCtx) {
                    const ctx = new AudioCtx();
                    const dest = ctx.createMediaStreamDestination();
                    const gain = ctx.createGain();
                    gain.gain.value = 1 / Math.SQRT2;
                    gain.connect(dest);
                    ctx.createMediaStreamSource(stream).connect(gain);
                    ctx.createMediaStreamSource(sess.remoteStream).connect(gain);
                    recordStream = dest.stream;
                }
            }
            const mimes = [
                "audio/webm;codecs=opus",
                "audio/ogg;codecs=opus",
                "audio/mp4",
                "audio/wav",
            ];
            const chosenMime = mimes.find((m) => window.MediaRecorder.isTypeSupported?.(m)) || "";
            const recorder = chosenMime
                ? new MediaRecorder(recordStream, { mimeType: chosenMime })
                : new MediaRecorder(recordStream);
            const chunks = [];
            recorder.ondataavailable = (ev) => {
                if (ev.data && ev.data.size > 0) {
                    chunks.push(ev.data);
                }
            };
            recorder.onstop = async () => {
                if (!chunks.length) {
                    return;
                }
                const blob = new Blob(chunks, { type: chosenMime || "audio/webm" });
                const startMs = sess.recordingStartMs || 0;
                const endMs = Math.max(startMs + 1000, (sess.elapsedSeconds || 1) * 1000);
                await uploadRecordingBlob(sess.callId, blob, startMs, endMs);
            };
            recorder.start(60000);
            service.activeMediaRecorders.set(sess.id, recorder);
        } catch {
            // Keep visual recording toggle active even in headless environments without audio device
        }
    }

    async function stopSessionRecording(sess) {
        sess.isRecording = false;
        const recorder = service.activeMediaRecorders.get(sess.id);
        if (recorder) {
            service.activeMediaRecorders.delete(sess.id);
            try {
                if (recorder.state !== "inactive") {
                    recorder.stop();
                }
            } catch {
                // ignore
            }
        }
    }

    async function uploadRecordingBlob(callId, blob, startMs, endMs) {
        state.uploadingRecordings += 1;
        try {
            const fd = new FormData();
            fd.append("csrf_token", odoo.csrf_token || "");
            fd.append("start_ms", String(startMs));
            fd.append("end_ms", String(endMs));
            fd.append("ufile", blob, `call_${callId}_${startMs}.webm`);
            await fetch(`/voip/upload_recording/${callId}`, {
                method: "POST",
                body: fd,
            });
        } catch {
            // ignore network errors during background upload
        } finally {
            state.uploadingRecordings = Math.max(0, state.uploadingRecordings - 1);
        }
    }

    // ------------------------------------------------------------------
    // Backend Navigation Shortcuts (Go to / Log / Create / Email)
    // ------------------------------------------------------------------

    async function openFullHistory() {
        hideSoftphone();
        await action.doAction("voip.voip_call_action");
    }

    async function openCallForm(callId) {
        await action.doAction({
            type: "ir.actions.act_window",
            name: _t("Call Details"),
            res_model: "voip.call",
            res_id: callId,
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    async function openPartnerForm(partnerId, defaultPhone = false) {
        const act = {
            type: "ir.actions.act_window",
            name: partnerId ? _t("Contact") : _t("New Contact"),
            res_model: "res.partner",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        };
        if (partnerId) {
            act.res_id = partnerId;
        } else if (defaultPhone) {
            act.context = { default_phone: defaultPhone };
        }
        await action.doAction(act);
    }

    async function openSendEmail(partnerId) {
        if (!partnerId) {
            return;
        }
        await action.doAction({
            type: "ir.actions.act_window",
            name: _t("Send Email"),
            res_model: "mail.compose.message",
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
            context: {
                default_model: "res.partner",
                default_res_ids: [partnerId],
                default_partner_ids: [partnerId],
                default_composition_mode: "comment",
            },
        });
    }

    async function openLogCallWizard(callId) {
        if (!callId) {
            return;
        }
        const act = await orm.call("voip.call", "action_log_call", [[callId]]);
        if (act) {
            await action.doAction(act, {
                onClose: async () => {
                    await Promise.all([loadRecentCalls(), loadActivities()]);
                },
            });
        }
    }

    async function openActivityDocument(act) {
        if (act.res_model && act.res_id) {
            await action.doAction({
                type: "ir.actions.act_window",
                res_model: act.res_model,
                res_id: act.res_id,
                view_mode: "form",
                views: [[false, "form"]],
                target: "current",
            });
        }
    }

    // R62.3: view the activity details of a call/activity from any surface.
    async function openActivityDetails(activityId) {
        if (!activityId) {
            return;
        }
        await action.doAction({
            type: "ir.actions.act_window",
            name: _t("Activity details"),
            res_model: "mail.activity",
            res_id: activityId,
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
        });
    }

    // R62.3: the action list resolves its contact in a fixed order.
    function resolveContact(callPartner, activityPartner, explicitContact) {
        return resolveActionContact(callPartner, activityPartner, explicitContact);
    }

    // R62.3: resolve a call/activity contact for the action list.
    function resolveCallContact(call) {
        return resolveContact(call?.partner, call?.activity_partner, call?.partner);
    }

    // R62.3: build the action list for the in-call view or a call row.
    function getActionItems({ callPartner, activityPartner, explicitContact, hasEmail, hasActivity, hasCall } = {}) {
        const partner = resolveContact(callPartner, activityPartner, explicitContact);
        return buildCallActionItems({
            hasPartner: Boolean(partner),
            hasEmail: Boolean(hasEmail !== undefined ? hasEmail : partner?.email),
            hasActivity: Boolean(hasActivity),
            hasCall: Boolean(hasCall),
        });
    }

    async function markActivityDone(activityId) {
        await orm.call("mail.activity", "action_done", [[activityId]]);
        await loadActivities();
    }

    async function editActivity(activityId) {
        await action.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Edit Activity"),
                res_model: "mail.activity",
                res_id: activityId,
                view_mode: "form",
                views: [[false, "form"]],
                target: "new",
            },
            {
                onClose: async () => {
                    await loadActivities();
                },
            }
        );
    }

    async function cancelActivity(activityId) {
        await orm.unlink("mail.activity", [activityId]);
        await loadActivities();
    }

    // ------------------------------------------------------------------
    // Real-time Bus Subscriptions
    // ------------------------------------------------------------------

    if (bus_service) {
        bus_service.subscribe("refresh_call_activities", () => {
            if (service.state.isOpen) {
                service.loadActivities().catch(() => {});
            }
        });
        bus_service.subscribe("voip.call/update", (payload) => {
            if (typeof payload?.missedCalls === "number" && !service.state.isOpen) {
                service.state.config.missedCalls = payload.missedCalls;
            }
            const items = payload?.store_data || [];
            for (const item of items) {
                const idx = service.state.recentCalls.findIndex((c) => c.id === item.id);
                if (idx >= 0) {
                    service.state.recentCalls[idx] = item;
                } else {
                    service.state.recentCalls = [item, ...service.state.recentCalls];
                }
            }
        });
        bus_service.subscribe("voip.call/delete", (payload) => {
            const ids = new Set(payload?.ids || []);
            if (ids.size) {
                service.state.recentCalls = service.state.recentCalls.filter((c) => !ids.has(c.id));
                service.state.historyCalls = service.state.historyCalls.filter((c) => !ids.has(c.id));
            }
        });
        bus_service.subscribe("voip.config/updated", () => {
            service.loadConfig().catch(() => {});
        });
    }

    // R62.1: expose every helper on the same reactive service proxy and return
    // that proxy; callers and construction-time callbacks share one object.
    Object.assign(service, {
        state,
        dialog,
        notification,
        getFrontSession,
        getBackgroundSessions,
        hasLiveSession,
        isDndActive,
        canPlaceCalls,
        getConfigError,
        loadConfig,
        loadCountries,
        loadRecentCalls,
        openContactHistory,
        closeContactHistory,
        searchContacts,
        searchTransferContacts,
        loadActivities,
        updateDialSuggestions,
        parseDialNumber,
        switchDialCountry,
        refreshAudioDevices,
        requestMicrophoneAccess,
        openSoftphone,
        hideSoftphone,
        toggleSoftphone,
        setActiveTab,
        setDoNotDisturb,
        placeCall,
        acceptIncomingCall,
        rejectIncomingCall,
        hangupSession,
        toggleHold,
        toggleMute,
        toggleRecording,
        sendInCallDtmf,
        switchFrontSession,
        openTransferPicker,
        openAddCallPicker,
        selectTransferTarget,
        executeBlindTransfer,
        executeAttendedConsult,
        dismissCallSummary,
        openFullHistory,
        openCallForm,
        openPartnerForm,
        openSendEmail,
        openLogCallWizard,
        openActivityDocument,
        openActivityDetails,
        resolveContact,
        resolveCallContact,
        getActionItems,
        markActivityDone,
        editActivity,
        cancelActivity,
    });
    // Kick off initial config fetch asynchronously, after the members exist on
    // the proxy the constructor returns (R62.1).
    service.loadConfig();
    return service;
}

export const voipService = {
    dependencies: ["orm", "action", "notification", "bus_service", "dialog"],
    start(env, deps) {
        return createVoipService(env, deps);
    },
};

registry.category("services").add("voip", voipService);
