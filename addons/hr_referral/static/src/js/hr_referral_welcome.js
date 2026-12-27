// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, signal, t, useListener, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

export class HrReferralWelcome
    extends Component {
    static template = "hr_referral" + ".Welcome";
    static path = "referrals";

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    state = proxy({
        loading: true,
        mode: "loading",
        data: null,
        welcome: null,
        onboardingIndex: 0,
        chooseApplicant: false,
        isMobile: false,
    });

    busy = signal(false);
    rootRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notification = useService("notification");
        this.user = user;
        this.avatarCompleted = false;
        this.state.isMobile = window.innerWidth < 768;
        useListener(window, "resize", () => this.onResize());
        onWillStart(async () => {
            await this.bootstrap();
        });
    }

    get actionParams() {
        return (this.props.action && this.props.action.params) || {};
    }

    get onboardingSlides() {
        return (
            (this.state.data &&
                this.state.data.onboarding &&
                this.state.data.onboarding.slides) ||
            []
        );
    }

    get avatarFriends() {
        if (this.state.welcome && this.state.welcome.friends) {
            return this.state.welcome.friends;
        }
        return (this.state.data && this.state.data.friends) || [];
    }

    get avatarApplicantName() {
        const applicantId = this.state.chooseApplicant;
        const pending =
            (this.state.welcome && this.state.welcome.pending_avatar_applicants) || [];
        const applicants = (this.state.data && this.state.data.applicants) || [];
        const found = [...pending, ...applicants].find(
            (applicant) => applicant.id === applicantId
        );
        return found ? found.name : "";
    }

    get lineupLeftFriends() {
        const friends = this.hiredFriends;
        return friends.slice(0, Math.ceil(friends.length / 2));
    }

    get lineupRightFriends() {
        const friends = this.hiredFriends;
        return friends.slice(Math.ceil(friends.length / 2));
    }

    get hiredFriends() {
        return (this.state.data && this.state.data.hired_friends) || [];
    }

    imageDataUrl(payload) {
        if (!payload) {
            return "";
        }
        if (payload.startsWith("data:")) {
            return payload;
        }
        const compact = payload.replace(/\s+/g, "");
        let mime = "image/png";
        if (compact.startsWith("PHN2Zy") || compact.startsWith("PD94bWwg")) {
            mime = "image/svg+xml";
        } else if (compact.startsWith("/9j/")) {
            mime = "image/jpeg";
        } else if (compact.startsWith("R0lGOD")) {
            mime = "image/gif";
        } else if (compact.startsWith("UklGR")) {
            mime = "image/webp";
        }
        return `data:${mime};base64,${payload}`;
    }

    get backgroundStyle() {
        const background = this.state.data && this.state.data.background;
        if (!background) {
            return "";
        }
        return `background-image: url('${this.imageDataUrl(background)}')`;
    }

    get isDebugMode() {
        return Boolean(window.odoo && window.odoo.debug);
    }

    get userImageSrc() {
        const image = this.state.data && this.state.data.user && this.state.data.user.image;
        return this.imageDataUrl(image);
    }

    onResize() {
        this.state.isMobile = window.innerWidth < 768;
    }

    async fetchReferralData() {
        return this.orm.call("hr.applicant", "retrieve_referral_data", []);
    }

    async fetchWelcomeData() {
        return this.orm.call("hr.applicant", "retrieve_referral_welcome_screen", [8]);
    }

    async bootstrap() {
        this.state.loading = true;
        const params = this.actionParams;
        const wantsAvatar =
            Boolean(params.choose_avatar) &&
            Boolean(params.applicant_id) &&
            !this.avatarCompleted;
        if (wantsAvatar) {
            const [data, welcome] = await Promise.all([
                this.fetchReferralData(),
                this.fetchWelcomeData(),
            ]);
            this.state.data = data;
            this.state.welcome = welcome;
            this.state.chooseApplicant = Number(params.applicant_id);
            this.state.mode = "avatar";
            this.state.loading = false;
            return;
        }
        const data = await this.fetchReferralData();
        this.state.data = data;
        const onboarding = data.onboarding || { completed: true, slides: [] };
        const slides = onboarding.slides || [];
        if (!onboarding.completed && slides.length) {
            this.state.onboardingIndex = 0;
            this.state.mode = "onboarding";
        } else if (
            (data.pending_avatar_applicants || []).length &&
            (data.friends || []).length &&
            !this.avatarCompleted
        ) {
            const welcome = await this.fetchWelcomeData();
            this.state.welcome = welcome;
            this.state.chooseApplicant = data.pending_avatar_applicants[0].id;
            this.state.mode = "avatar";
        } else {
            this.state.mode = "dashboard";
        }
        this.state.loading = false;
    }

    nextSlide() {
        if (this.state.onboardingIndex < this.onboardingSlides.length - 1) {
            this.state.onboardingIndex += 1;
        } else {
            this.completeOnboarding();
        }
    }

    async completeOnboarding() {
        if (this.busy()) {
            return;
        }
        this.busy.set(true);
        await this.orm.call("res.users", "action_complete_onboarding", [
            [this.user.userId],
            true,
        ]);
        this.busy.set(false);
        await this.bootstrap();
    }

    skipOnboarding() {
        return this.completeOnboarding();
    }

    async selectFriend(friendId) {
        if (!this.state.chooseApplicant || this.busy()) {
            return;
        }
        this.busy.set(true);
        await this.orm.call("hr.applicant", "choose_a_friend", [
            [this.state.chooseApplicant],
            friendId,
        ]);
        this.avatarCompleted = true;
        this.busy.set(false);
        await this.bootstrap();
    }

    async backToDashboard() {
        this.avatarCompleted = true;
        await this.bootstrap();
    }

    async restartOnboarding() {
        if (this.busy()) {
            return;
        }
        this.busy.set(true);
        await this.orm.call("hr.referral.onboarding", "action_relaunch_onboarding", []);
        this.busy.set(false);
        await this.bootstrap();
    }

    async dismissAlert(alertId) {
        await this.orm.call("hr.referral.alert", "action_dismiss", [[alertId]]);
        if (this.state.data) {
            this.state.data.alerts = (this.state.data.alerts || []).filter(
                (alert) => alert.id !== alertId
            );
        }
    }

    async levelUp() {
        if (this.busy()) {
            return;
        }
        this.busy.set(true);
        const upgraded = await this.orm.call("hr.applicant", "upgrade_level", []);
        if (upgraded) {
            this.notification.add("Level up complete!", { type: "success" });
        }
        this.state.data = await this.fetchReferralData();
        this.busy.set(false);
    }

    async onAlertClick(alert) {
        if (alert.onclick === "all_jobs") {
            await this.openJobs();
        } else if (alert.onclick === "url" && alert.url) {
            window.open(alert.url, "_blank");
        }
    }

    async openJobs() {
        await this.actionService.doAction(
            "hr_referral.action_hr_referral_job_positions"
        );
    }

    async openRewards() {
        await this.actionService.doAction(
            "hr_referral.action_hr_referral_rewards_shop"
        );
    }

    async openMyReferrals() {
        await this.actionService.doAction(
            "hr_referral.action_hr_referral_my_referrals"
        );
    }

    async emailFriend() {
        await this.actionService.doAction("hr_referral.action_hr_referral_send_mail");
    }
}

registry.category("actions").add("hr_referral_welcome", HrReferralWelcome);
