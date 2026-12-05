// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { MobileCallMethodDialog } from "../softphone/mobile_call_method_dialog";

export const voipPhoneCallHandler = {
    isApplicable(env, params) {
        const voip = env.services?.voip;
        if (!voip || !params?.phoneNumber) {
            return false;
        }
        return voip.canPlaceCalls();
    },

    async execute(env, params, { fallback }) {
        const voip = env.services.voip;
        const isSmall = Boolean(env.services.ui?.isSmall);
        const dial = () =>
            voip.placeCall({
                phoneNumber: params.phoneNumber,
                activityId: params.activity?.id || false,
                resModel: params.resModel || false,
                resId: params.resId || false,
            });

        if (isSmall) {
            const pref = voip.state.config.howToCallOnMobile || "ask";
            if (pref === "phone") {
                return fallback();
            }
            if (pref === "ask") {
                env.services.dialog.add(MobileCallMethodDialog, {
                    phoneNumber: params.phoneNumber,
                    onChoose: async (method, remember) => {
                        if (remember) {
                            voip.state.config.howToCallOnMobile = method;
                            try {
                                const uid = user.userId;
                                if (uid) {
                                    await env.services.orm.write("res.users", [uid], {
                                        how_to_call_on_mobile: method,
                                    });
                                }
                            } catch {
                                // ignore persistence failure
                            }
                        }
                        if (method === "phone") {
                            fallback();
                        } else {
                            await dial();
                        }
                    },
                });
                return true;
            }
        }

        await dial();
        return true;
    },
};

registry.category("phone_call_handlers").add("voip", voipPhoneCallHandler);
