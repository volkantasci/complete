/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import {
    Component,
    markup,
    onMounted,
    onWillUnmount,
    proxy,
    t,
    useProps,
    whenReady,
} from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { debounce } from "@web/core/utils/timing";
import { mountComponent } from "@web/env";

const INACTIVITY_RESET_MS = 15000;
const QR_REFRESH_MS = 3500 * 1000;
const MONOGRAM_COLORS = [
    "#7c2d12",
    "#1e3a8a",
    "#065f46",
    "#581c87",
    "#9a3412",
    "#0f766e",
    "#4338ca",
];

function avatarMonogramColor(name) {
    let hash = 0;
    const text = name || "H";
    for (let i = 0; i < text.length; i++) {
        hash = (hash * 31 + text.charCodeAt(i)) % MONOGRAM_COLORS.length;
    }
    return MONOGRAM_COLORS[Math.abs(hash)];
}

function createKioskScreen(templateId) {
    class KioskScreenComponent extends Component {
        static template = templateId;
        props = useProps({
            kiosk: t.object(),
        });
    }
    return KioskScreenComponent;
}

export const WelcomePage = createKioskScreen("frontdesk.WelcomePage");
export const RegisterPage = createKioskScreen("frontdesk.RegisterPage");
export const EndPage = createKioskScreen("frontdesk.EndPage");

const screenRegistry = registry.category("frontdesk_screens");
screenRegistry.add("WelcomePage", WelcomePage);
screenRegistry.add("RegisterPage", RegisterPage);
screenRegistry.add("EndPage", EndPage);

export class FrontdeskKioskApp extends Component {
    static template = "frontdesk.KioskApp";
    static components = {
        MainComponentsContainer,
        WelcomePage,
        RegisterPage,
        EndPage,
    };

    props = useProps({
        station: t.object(),
        company: t.object(),
        langs: t.array().optional([]),
        current_lang: t.string().optional("en_US"),
        token: t.string(),
        is_mobile_kiosk: t.boolean().optional(false),
        kiosk_id: t.number(),
    });

    setup() {
        const storageKey = `frontdesk_mobile_done_${this.props.kiosk_id}_${this.props.token.slice(0, 12)}`;
        const restoredDone =
            this.props.is_mobile_kiosk && window.sessionStorage?.getItem(storageKey)
                ? JSON.parse(window.sessionStorage.getItem(storageKey))
                : null;

        this.storageKey = storageKey;
        this.state = proxy({
            screen: restoredDone ? "done" : "welcome",
            clockText: this._formatNow(),
            visitorName: "",
            visitorEmail: "",
            visitorPhone: "",
            visitorCompany: "",
            selectedHost: restoredDone ? { name: restoredDone.hostName || "" } : null,
            validationError: "",
            submitting: false,
            showHostOverlay: false,
            showPrivacyModal: false,
            showQrModal: false,
            qrImageUrl: "",
            // Host selector overlay state
            departments: [],
            totalHostsAll: 0,
            selectedDepartmentId: null,
            hostSearch: "",
            hosts: [],
            hostsTotal: 0,
            hostsOffset: 0,
            hostsLimit: this._computeHostPageSize(),
            hostsLoading: false,
        });

        this._clockTimer = null;
        this._qrTimer = null;
        this._inactivityTimer = null;
        this._boundResetInactivity = () => this._scheduleInactivityReset();
        this._debouncedSearchHosts = debounce(() => {
            this.state.hostsOffset = 0;
            this.loadHosts();
        }, 250);

        onMounted(() => {
            this._clockTimer = window.setInterval(() => {
                this.state.clockText = this._formatNow();
            }, 1000);
            if (this.props.station.self_check_in && !this.props.is_mobile_kiosk) {
                this.refreshMobileQr();
                this._qrTimer = window.setInterval(() => this.refreshMobileQr(), QR_REFRESH_MS);
            }
            window.addEventListener("pointerdown", this._boundResetInactivity);
            window.addEventListener("keydown", this._boundResetInactivity);
            window.addEventListener("touchstart", this._boundResetInactivity);
        });

        onWillUnmount(() => {
            if (this._clockTimer) {
                window.clearInterval(this._clockTimer);
            }
            if (this._qrTimer) {
                window.clearInterval(this._qrTimer);
            }
            this._clearInactivityTimer();
            window.removeEventListener("pointerdown", this._boundResetInactivity);
            window.removeEventListener("keydown", this._boundResetInactivity);
            window.removeEventListener("touchstart", this._boundResetInactivity);
        });
    }

    get isDarkTheme() {
        return this.props.station.theme === "dark";
    }

    get backgroundStyle() {
        if (this.props.station.has_image) {
            return `background-image: linear-gradient(rgba(255,255,255,0.68), rgba(255,255,255,0.68)), url('/frontdesk/${this.props.kiosk_id}/background'); background-size: cover; background-position: center;`;
        }
        const svgPath = this.isDarkTheme
            ? "/frontdesk/static/src/img/kiosk_bg_dark.svg"
            : "/frontdesk/static/src/img/kiosk_bg_light.svg";
        return `background-image: url('${svgPath}'); background-size: cover; background-position: center;`;
    }

    get sideMessageMarkup() {
        return markup(this.props.station.description || "");
    }

    get showSideMessage() {
        return Boolean(this.props.station.side_message_has_content);
    }

    get hostPageRangeLabel() {
        if (!this.state.hostsTotal) {
            return "0 / 0";
        }
        const start = this.state.hostsOffset + 1;
        const end = Math.min(this.state.hostsOffset + this.state.hostsLimit, this.state.hostsTotal);
        return `${start}-${end} / ${this.state.hostsTotal}`;
    }

    get canPrevHosts() {
        return this.state.hostsOffset > 0;
    }

    get canNextHosts() {
        return this.state.hostsOffset + this.state.hostsLimit < this.state.hostsTotal;
    }

    getHostInitial(name) {
        return ((name || "H").trim()[0] || "H").toUpperCase();
    }

    getHostMonogramColor(name) {
        return avatarMonogramColor(name);
    }

    _computeHostPageSize() {
        if (window.innerWidth < 768) {
            return 8;
        }
        if (window.innerWidth < 1200) {
            return 12;
        }
        return 16;
    }

    _formatNow() {
        try {
            return new Intl.DateTimeFormat(undefined, {
                hour: "numeric",
                minute: "2-digit",
            }).format(new Date());
        } catch {
            return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        }
    }

    async refreshMobileQr() {
        try {
            const [digest, ts] = await rpc(
                `/kiosk/${this.props.kiosk_id}/get_tmp_code/${this.props.token}`,
                {}
            );
            if (!digest || !ts) {
                return;
            }
            const mobileUrl = `${window.location.origin}/kiosk/${this.props.kiosk_id}/mobile/${digest}${ts}?lang=${encodeURIComponent(this.props.current_lang || "en_US")}`;
            this.state.qrImageUrl = `/frontdesk/${this.props.kiosk_id}/${this.props.token}/qr?value=${encodeURIComponent(mobileUrl)}&width=240&height=240`;
        } catch {
            // Keep existing QR on transient error
        }
    }

    onFieldInput(field, ev) {
        this.state[field] = ev.target.value;
        if (this.state.validationError) {
            this.state.validationError = "";
        }
    }

    onLangChange(ev) {
        const lang = ev.target.value;
        if (!lang) {
            return;
        }
        const u = new URL(window.location.href);
        u.searchParams.set("lang", lang);
        window.location.href = u.toString();
    }

    async openHostOverlay() {
        this.state.showHostOverlay = true;
        this.state.hostsLimit = this._computeHostPageSize();
        this.state.hostsOffset = 0;
        await Promise.all([this.loadDepartments(), this.loadHosts()]);
    }

    closeHostOverlay() {
        this.state.showHostOverlay = false;
    }

    async loadDepartments() {
        try {
            const res = await rpc(
                `/frontdesk/${this.props.kiosk_id}/${this.props.token}/get_departments`,
                {}
            );
            this.state.departments = res.departments || [];
            this.state.totalHostsAll = res.total || 0;
        } catch {
            this.state.departments = [];
        }
    }

    async loadHosts() {
        this.state.hostsLoading = true;
        try {
            const domain = [];
            if (this.state.selectedDepartmentId) {
                domain.push(["department_id", "=", this.state.selectedDepartmentId]);
            }
            const query = (this.state.hostSearch || "").trim();
            if (query) {
                domain.push(["display_name", "ilike", query]);
            }
            const res = await rpc(
                `/frontdesk/${this.props.kiosk_id}/${this.props.token}/hosts_infos`,
                {
                    domain,
                    limit: this.state.hostsLimit,
                    offset: this.state.hostsOffset,
                }
            );
            this.state.hosts = res.hosts || [];
            this.state.hostsTotal = res.count || 0;
        } finally {
            this.state.hostsLoading = false;
        }
    }

    onSelectDepartment(deptId) {
        this.state.selectedDepartmentId = deptId || null;
        this.state.hostsOffset = 0;
        this.loadHosts();
    }

    onSelectDepartmentChange(ev) {
        const val = ev.target.value;
        this.onSelectDepartment(val ? Number(val) : null);
    }

    onHostSearchInput(ev) {
        this.state.hostSearch = ev.target.value;
        this._debouncedSearchHosts();
    }

    onPrevHosts() {
        if (!this.canPrevHosts) {
            return;
        }
        this.state.hostsOffset = Math.max(0, this.state.hostsOffset - this.state.hostsLimit);
        this.loadHosts();
    }

    onNextHosts() {
        if (!this.canNextHosts) {
            return;
        }
        this.state.hostsOffset += this.state.hostsLimit;
        this.loadHosts();
    }

    onChooseHost(host) {
        this.state.selectedHost = host;
        this.state.showHostOverlay = false;
        this.state.validationError = "";
    }

    _validateForm() {
        const st = this.props.station;
        if (!(this.state.visitorName || "").trim()) {
            return _t("Please enter your full name.");
        }
        if (st.authenticate_guest) {
            if (st.ask_email && !(this.state.visitorEmail || "").trim()) {
                return _t("Please enter your email address.");
            }
            if (st.ask_phone && !(this.state.visitorPhone || "").trim()) {
                return _t("Please enter your phone number.");
            }
            if (st.ask_company && !(this.state.visitorCompany || "").trim()) {
                return _t("Please enter your organization.");
            }
        }
        if (st.host_selection && !this.state.selectedHost) {
            return _t("Please choose who you are visiting.");
        }
        return "";
    }

    async onSubmitCheckIn(ev) {
        if (ev) {
            ev.preventDefault();
        }
        const formEl = document.querySelector(".o_frontdesk_kiosk_form");
        if (formEl && !formEl.reportValidity()) {
            return;
        }
        const err = this._validateForm();
        if (err) {
            this.state.validationError = err;
            return;
        }
        if (this.state.submitting) {
            return;
        }
        this.state.submitting = true;
        this.state.validationError = "";
        try {
            const res = await rpc(
                `/frontdesk/${this.props.kiosk_id}/${this.props.token}/prepare_visitor_data`,
                {
                    name: this.state.visitorName.trim(),
                    email: this.state.visitorEmail.trim(),
                    phone: this.state.visitorPhone.trim(),
                    company: this.state.visitorCompany.trim(),
                    host_id: this.state.selectedHost?.id || false,
                }
            );
            if (this.props.is_mobile_kiosk && window.sessionStorage) {
                window.sessionStorage.setItem(
                    this.storageKey,
                    JSON.stringify({
                        visitorId: res.visitor_id,
                        hostName: res.host_name || this.state.selectedHost?.name || "",
                    })
                );
            }
            this.state.screen = "done";
            if (!this.props.is_mobile_kiosk) {
                this._scheduleInactivityReset();
            }
        } catch (exc) {
            this.state.validationError =
                exc?.data?.message || exc?.message || _t("Unable to complete check-in right now.");
        } finally {
            this.state.submitting = false;
        }
    }

    _clearInactivityTimer() {
        if (this._inactivityTimer) {
            window.clearTimeout(this._inactivityTimer);
            this._inactivityTimer = null;
        }
    }

    _scheduleInactivityReset() {
        this._clearInactivityTimer();
        if (this.state.screen !== "done" || this.props.is_mobile_kiosk) {
            return;
        }
        this._inactivityTimer = window.setTimeout(() => {
            this.onResetKiosk();
        }, INACTIVITY_RESET_MS);
    }

    onResetKiosk() {
        this._clearInactivityTimer();
        this.state.screen = "welcome";
        this.state.visitorName = "";
        this.state.visitorEmail = "";
        this.state.visitorPhone = "";
        this.state.visitorCompany = "";
        this.state.selectedHost = null;
        this.state.validationError = "";
        this.state.showHostOverlay = false;
        this.state.showPrivacyModal = false;
        this.state.showQrModal = false;
    }
}

registry.category("public_components").add("frontdesk", FrontdeskKioskApp);

export async function mountFrontdeskKiosk(targetEl, kioskData) {
    await whenReady();
    if (!targetEl) {
        return;
    }
    return mountComponent(FrontdeskKioskApp, targetEl, {
        props: kioskData,
    });
}

whenReady(() => {
    const rootEl = document.getElementById("frontdesk_kiosk_root");
    const dataEl = document.getElementById("frontdesk_kiosk_data");
    if (rootEl && dataEl) {
        try {
            const payload = JSON.parse(dataEl.textContent || "{}");
            mountComponent(FrontdeskKioskApp, rootEl, { props: payload });
        } catch (err) {
            console.error("Frontdesk kiosk bootstrap failed:", err);
        }
    }
});
