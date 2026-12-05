// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/**
 * Clean-room browser-only Demo Mode UserAgent for interactive softphone simulation.
 * Requires no external SIP server, WebSocket, or credentials.
 */
export class DemoVoipUserAgent {
    constructor(callbacks = {}) {
        this.callbacks = callbacks;
        this.mode = "demo";
        this.connected = true;
        this._timers = new Map();
    }

    async start() {
        this.connected = true;
        this.callbacks.onRegistered?.();
    }

    async stop() {
        for (const tid of this._timers.values()) {
            clearTimeout(tid);
        }
        this._timers.clear();
        this.connected = false;
    }

    async invite(sessionId, phoneNumber) {
        // Attempt optional microphone acquisition without blocking demo flow
        let localStream = null;
        if (navigator.mediaDevices?.getUserMedia) {
            try {
                localStream = await navigator.mediaDevices.getUserMedia({ audio: true });
            } catch {
                localStream = null;
            }
        }
        const tid = setTimeout(() => {
            this._timers.delete(sessionId);
            this.callbacks.onAccepted?.(sessionId, { localStream });
        }, 3000);
        this._timers.set(sessionId, tid);
        return { controlHandle: `demo-${sessionId}-${Date.now()}`, localStream };
    }

    async accept(sessionId) {
        this.callbacks.onAccepted?.(sessionId, {});
    }

    async reject(sessionId) {
        this._clearTimer(sessionId);
        this.callbacks.onRejected?.(sessionId);
    }

    async hangup(sessionId, wasAnswered) {
        this._clearTimer(sessionId);
        if (wasAnswered) {
            this.callbacks.onTerminated?.(sessionId);
        } else {
            this.callbacks.onAborted?.(sessionId);
        }
    }

    async setHold(sessionId, held) {
        this.callbacks.onHoldChanged?.(sessionId, Boolean(held));
    }

    async setMute(sessionId, muted) {
        this.callbacks.onMuteChanged?.(sessionId, Boolean(muted));
    }

    async sendDtmf(_sessionId, _digit) {
        // Handled acoustically by the softphone DTMF tone generator
        return true;
    }

    async blindTransfer(sessionId, _targetNumber) {
        this._clearTimer(sessionId);
        this.callbacks.onTerminated?.(sessionId, { transferred: true });
    }

    async attendedTransfer(primarySessionId, consultSessionId) {
        this._clearTimer(primarySessionId);
        this._clearTimer(consultSessionId);
        this.callbacks.onTerminated?.(primarySessionId, { transferred: true });
        this.callbacks.onTerminated?.(consultSessionId, { transferred: true });
    }

    _clearTimer(sessionId) {
        const tid = this._timers.get(sessionId);
        if (tid) {
            clearTimeout(tid);
            this._timers.delete(sessionId);
        }
    }
}
