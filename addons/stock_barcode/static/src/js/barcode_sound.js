// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

let audioCtx = null;
let audioBlocked = false;

function getAudioContext() {
    if (audioBlocked || typeof window === "undefined") {
        return null;
    }
    const Ctor = window.AudioContext || window.webkitAudioContext;
    if (!Ctor) {
        return null;
    }
    if (!audioCtx) {
        try {
            audioCtx = new Ctor();
        } catch {
            audioBlocked = true;
            return null;
        }
    }
    return audioCtx;
}

function playTone(freq, durationMs, type = "sine", gainPeak = 0.08) {
    const ctx = getAudioContext();
    if (!ctx) {
        return;
    }
    try {
        if (ctx.state === "suspended") {
            ctx.resume().catch(() => {
                audioBlocked = true;
            });
        }
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, ctx.currentTime);
        gain.gain.setValueAtTime(gainPeak, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + durationMs / 1000);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + durationMs / 1000);
    } catch {
        audioBlocked = true;
    }
}

export function playBarcodeSound(kind, muted = false) {
    if (muted || audioBlocked) {
        return;
    }
    if (kind === "success") {
        playTone(880, 110, "sine", 0.07);
    } else if (kind === "notice") {
        playTone(620, 130, "triangle", 0.06);
    } else if (kind === "error") {
        playTone(220, 220, "sawtooth", 0.08);
    }
}

export function triggerHapticAndFlash(rootEl) {
    if (typeof window !== "undefined" && window.navigator && "vibrate" in window.navigator) {
        try {
            window.navigator.vibrate(100);
        } catch {
            // Ignore unsupported vibration environments
        }
    }
    if (rootEl) {
        rootEl.classList.remove("o_cb_scan_flash");
        void rootEl.offsetWidth;
        rootEl.classList.add("o_cb_scan_flash");
        window.setTimeout(() => rootEl.classList.remove("o_cb_scan_flash"), 200);
    }
}
