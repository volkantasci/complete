// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { formatCallClock } from "./voip_utils";

export const voipPipService = {
    dependencies: ["voip"],
    start(_env, { voip }) {
        let pipWin = null;
        let pipTimer = null;

        async function openPip() {
            if (!voip.hasLiveSession() || pipWin) {
                return;
            }
            if (!window.documentPictureInPicture?.requestWindow) {
                return;
            }
            try {
                pipWin = await window.documentPictureInPicture.requestWindow({
                    width: 280,
                    height: 138,
                });
                renderPipContents();
                pipTimer = setInterval(renderPipContents, 500);
                pipWin.addEventListener("pagehide", () => {
                    closePip();
                });
            } catch {
                pipWin = null;
            }
        }

        function renderPipContents() {
            if (!pipWin || pipWin.closed) {
                closePip();
                return;
            }
            const sess = voip.getFrontSession();
            if (!sess) {
                closePip();
                return;
            }
            const doc = pipWin.document;
            const title = sess.partner?.name || sess.phoneNumber;
            const timer = formatCallClock(sess.elapsedSeconds);
            doc.body.style.cssText =
                "margin:0;padding:12px;background:#090C13;color:#fff;font-family:system-ui,sans-serif;display:flex;flex-direction:column;justify-content:space-between;height:100vh;box-sizing:border-box;";
            doc.body.innerHTML = `
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                    <strong style="font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${title}</strong>
                    <span style="font-size:13px;opacity:0.85;">${timer}</span>
                </div>
                <div style="display:flex;gap:8px;justify-content:space-between;margin-top:12px;">
                    <button id="pip_mute" style="flex:1;padding:8px;border:0;border-radius:8px;background:${sess.isMuted ? "#fff" : "#1F2937"};color:${sess.isMuted ? "#090C13" : "#fff"};cursor:pointer;">Mute</button>
                    <button id="pip_hold" style="flex:1;padding:8px;border:0;border-radius:8px;background:${sess.isHeld ? "#f59e0b" : "#1F2937"};color:#fff;cursor:pointer;">Hold</button>
                    <button id="pip_hangup" style="flex:1;padding:8px;border:0;border-radius:8px;background:#e53935;color:#fff;cursor:pointer;">End</button>
                </div>
            `;
            doc.getElementById("pip_mute")?.addEventListener("click", () => voip.toggleMute(sess.id));
            doc.getElementById("pip_hold")?.addEventListener("click", () => voip.toggleHold(sess.id));
            doc.getElementById("pip_hangup")?.addEventListener("click", () => voip.hangupSession(sess.id));
        }

        function closePip() {
            if (pipTimer) {
                clearInterval(pipTimer);
                pipTimer = null;
            }
            if (pipWin && !pipWin.closed) {
                try {
                    pipWin.close();
                } catch {
                    // ignore
                }
            }
            pipWin = null;
        }

        document.addEventListener("visibilitychange", () => {
            if (document.hidden && voip.hasLiveSession()) {
                openPip();
            } else if (!document.hidden && pipWin) {
                closePip();
            }
        });

        return { openPip, closePip };
    },
};

registry.category("services").add("voip.pip", voipPipService);
