// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/**
 * Clean-room RFC 3261 / RFC 7118 SIP-over-WebSocket + WebRTC UserAgent adapter
 * for Production VoIP providers.
 */
function randomToken(len = 12) {
    const chars = "abcdefghijklmnopqrstuvwxyz0123456789";
    let out = "";
    for (let i = 0; i < len; i++) {
        out += chars[Math.floor(Math.random() * chars.length)];
    }
    return out;
}

export class ProdVoipUserAgent {
    constructor(config, callbacks = {}) {
        this.config = config;
        this.callbacks = callbacks;
        this.mode = "prod";
        this.ws = null;
        this.cseq = 1;
        this.tabInstanceId = randomToken(10);
        this.registered = false;
        this.stopped = false;
        this.reconnectAttempt = 0;
        this.reconnectTimer = null;
        this.peers = new Map();
    }

    get sipAor() {
        return `sip:${this.config.username}@${this.config.pbxAddress}`;
    }

    get contactUri() {
        return `<sip:${this.config.username}@${this.tabInstanceId}.invalid;transport=ws>;+sip.ice`;
    }

    async start() {
        this.stopped = false;
        if (!this.config.webSocketUrl || !this.config.pbxAddress) {
            this.callbacks.onError?.("missing_server");
            return;
        }
        if (!this.config.username || !this.config.hasSecret) {
            this.callbacks.onError?.("missing_credentials");
            return;
        }
        this._connect();
    }

    _connect() {
        if (this.stopped) {
            return;
        }
        try {
            this.ws = new WebSocket(this.config.webSocketUrl, "sip");
        } catch {
            this._scheduleReconnect();
            return;
        }
        this.ws.onopen = () => {
            this.reconnectAttempt = 0;
            this._sendRegister();
        };
        this.ws.onmessage = (ev) => {
            this._handleSipFrame(String(ev.data || ""));
        };
        this.ws.onerror = () => {
            this.callbacks.onTransportError?.();
        };
        this.ws.onclose = () => {
            this.registered = false;
            if (!this.stopped) {
                this._scheduleReconnect();
            }
        };
    }

    _scheduleReconnect() {
        if (this.stopped || this.reconnectTimer) {
            return;
        }
        const delay = Math.min(30000, 1500 * Math.pow(2, this.reconnectAttempt++));
        this.reconnectTimer = setTimeout(() => {
            this.reconnectTimer = null;
            this._connect();
        }, delay);
    }

    async stop() {
        this.stopped = true;
        if (this.reconnectTimer) {
            clearTimeout(this.reconnectTimer);
            this.reconnectTimer = null;
        }
        for (const sid of [...this.peers.keys()]) {
            this._closePeer(sid);
        }
        if (this.ws) {
            try {
                this.ws.close();
            } catch {
                // ignore
            }
            this.ws = null;
        }
        this.registered = false;
    }

    _sendRaw(frame) {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(frame);
        }
    }

    _sendRegister() {
        const callId = `${randomToken(16)}@${this.config.pbxAddress}`;
        const branch = `z9hG4bK${randomToken(10)}`;
        const tag = randomToken(8);
        const cseq = this.cseq++;
        const msg = [
            `REGISTER sip:${this.config.pbxAddress} SIP/2.0`,
            `Via: SIP/2.0/WSS ${this.tabInstanceId}.invalid;branch=${branch}`,
            `Max-Forwards: 70`,
            `To: <${this.sipAor}>`,
            `From: <${this.sipAor}>;tag=${tag}`,
            `Call-ID: ${callId}`,
            `CSeq: ${cseq} REGISTER`,
            `Contact: ${this.contactUri}`,
            `Expires: 600`,
            `Content-Length: 0`,
            "",
            "",
        ].join("\r\n");
        this._sendRaw(msg);
    }

    _handleSipFrame(frame) {
        const lines = frame.split("\r\n");
        const startLine = lines[0] || "";
        const headers = {};
        for (let i = 1; i < lines.length; i++) {
            if (!lines[i]) {
                break;
            }
            const idx = lines[i].indexOf(":");
            if (idx > 0) {
                headers[lines[i].slice(0, idx).trim().toLowerCase()] = lines[i].slice(idx + 1).trim();
            }
        }
        const callId = headers["call-id"] || "";

        if (startLine.startsWith("SIP/2.0 200")) {
            const cseqHeader = headers["cseq"] || "";
            if (cseqHeader.includes("REGISTER")) {
                this.registered = true;
                this.callbacks.onRegistered?.();
            } else if (cseqHeader.includes("INVITE")) {
                const entry = this._findByCallId(callId);
                if (entry) {
                    const sdpSplit = frame.split("\r\n\r\n");
                    const remoteSdp = sdpSplit[1] || "";
                    if (remoteSdp && entry.pc) {
                        entry.pc
                            .setRemoteDescription({ type: "answer", sdp: remoteSdp })
                            .catch(() => {});
                    }
                    this.callbacks.onAccepted?.(entry.sessionId, {
                        localStream: entry.localStream,
                        remoteStream: entry.remoteStream,
                    });
                }
            }
        } else if (startLine.startsWith("SIP/2.0 4") || startLine.startsWith("SIP/2.0 6")) {
            const entry = this._findByCallId(callId);
            if (entry) {
                this._closePeer(entry.sessionId);
                this.callbacks.onRejected?.(entry.sessionId);
            }
        } else if (startLine.startsWith("BYE ")) {
            const entry = this._findByCallId(callId);
            if (entry) {
                this._closePeer(entry.sessionId);
                this.callbacks.onTerminated?.(entry.sessionId);
            }
        } else if (startLine.startsWith("INVITE ")) {
            const fromHeader = headers["from"] || "";
            const m = fromHeader.match(/sip:([^@>;]+)@/);
            const caller = m ? m[1] : "Unknown";
            const sdpSplit = frame.split("\r\n\r\n");
            this.callbacks.onIncoming?.({
                phoneNumber: caller,
                controlHandle: callId,
                remoteSdp: sdpSplit[1] || "",
            });
        }
    }

    _findByCallId(callId) {
        for (const entry of this.peers.values()) {
            if (entry.callId === callId) {
                return entry;
            }
        }
        return null;
    }

    async invite(sessionId, targetNumber) {
        const callId = `${randomToken(16)}@${this.config.pbxAddress}`;
        const pc = new RTCPeerConnection({
            iceServers: [{ urls: "stun:stun.l.google.com:19302" }],
        });
        let localStream = null;
        if (navigator.mediaDevices?.getUserMedia) {
            localStream = await navigator.mediaDevices.getUserMedia({ audio: true });
            for (const track of localStream.getAudioTracks()) {
                pc.addTrack(track, localStream);
            }
        }
        const remoteStream = new MediaStream();
        pc.ontrack = (ev) => {
            for (const track of ev.streams[0]?.getTracks() || [ev.track]) {
                remoteStream.addTrack(track);
            }
        };
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        const sdp = offer.sdp || "";
        const targetUri = `sip:${encodeURIComponent(targetNumber)}@${this.config.pbxAddress}`;
        const branch = `z9hG4bK${randomToken(10)}`;
        const tag = randomToken(8);
        const cseq = this.cseq++;
        const frame = [
            `INVITE ${targetUri} SIP/2.0`,
            `Via: SIP/2.0/WSS ${this.tabInstanceId}.invalid;branch=${branch}`,
            `Max-Forwards: 70`,
            `To: <${targetUri}>`,
            `From: <${this.sipAor}>;tag=${tag}`,
            `Call-ID: ${callId}`,
            `CSeq: ${cseq} INVITE`,
            `Contact: ${this.contactUri}`,
            `Content-Type: application/sdp`,
            `Content-Length: ${sdp.length}`,
            "",
            sdp,
        ].join("\r\n");

        this.peers.set(sessionId, {
            sessionId,
            callId,
            targetUri,
            tag,
            pc,
            localStream,
            remoteStream,
        });
        this._sendRaw(frame);
        return { controlHandle: callId, localStream, remoteStream };
    }

    async hangup(sessionId, wasAnswered) {
        const entry = this.peers.get(sessionId);
        if (entry) {
            const method = wasAnswered ? "BYE" : "CANCEL";
            const branch = `z9hG4bK${randomToken(10)}`;
            const frame = [
                `${method} ${entry.targetUri} SIP/2.0`,
                `Via: SIP/2.0/WSS ${this.tabInstanceId}.invalid;branch=${branch}`,
                `Max-Forwards: 70`,
                `To: <${entry.targetUri}>`,
                `From: <${this.sipAor}>;tag=${entry.tag}`,
                `Call-ID: ${entry.callId}`,
                `CSeq: ${this.cseq++} ${method}`,
                `Content-Length: 0`,
                "",
                "",
            ].join("\r\n");
            this._sendRaw(frame);
            this._closePeer(sessionId);
        }
        if (wasAnswered) {
            this.callbacks.onTerminated?.(sessionId);
        } else {
            this.callbacks.onAborted?.(sessionId);
        }
    }

    async setHold(sessionId, held) {
        const entry = this.peers.get(sessionId);
        if (entry?.localStream) {
            for (const track of entry.localStream.getAudioTracks()) {
                track.enabled = !held;
            }
        }
        this.callbacks.onHoldChanged?.(sessionId, Boolean(held));
    }

    async setMute(sessionId, muted) {
        const entry = this.peers.get(sessionId);
        if (entry?.localStream) {
            for (const track of entry.localStream.getAudioTracks()) {
                track.enabled = !muted;
            }
        }
        this.callbacks.onMuteChanged?.(sessionId, Boolean(muted));
    }

    async sendDtmf(sessionId, digit) {
        const entry = this.peers.get(sessionId);
        const sender = entry?.pc?.getSenders().find((s) => s.track?.kind === "audio");
        if (sender?.dtmf) {
            try {
                sender.dtmf.insertDTMF(String(digit), 120, 60);
                return true;
            } catch {
                // fallback to SIP INFO below
            }
        }
        if (entry) {
            const body = `Signal=${digit}\r\nDuration=120\r\n`;
            const frame = [
                `INFO ${entry.targetUri} SIP/2.0`,
                `Via: SIP/2.0/WSS ${this.tabInstanceId}.invalid;branch=z9hG4bK${randomToken(10)}`,
                `To: <${entry.targetUri}>`,
                `From: <${this.sipAor}>;tag=${entry.tag}`,
                `Call-ID: ${entry.callId}`,
                `CSeq: ${this.cseq++} INFO`,
                `Content-Type: application/dtmf-relay`,
                `Content-Length: ${body.length}`,
                "",
                body,
            ].join("\r\n");
            this._sendRaw(frame);
        }
        return true;
    }

    async blindTransfer(sessionId, targetNumber) {
        const entry = this.peers.get(sessionId);
        if (entry) {
            const referTo = `sip:${encodeURIComponent(targetNumber)}@${this.config.pbxAddress}`;
            const frame = [
                `REFER ${entry.targetUri} SIP/2.0`,
                `Via: SIP/2.0/WSS ${this.tabInstanceId}.invalid;branch=z9hG4bK${randomToken(10)}`,
                `To: <${entry.targetUri}>`,
                `From: <${this.sipAor}>;tag=${entry.tag}`,
                `Call-ID: ${entry.callId}`,
                `CSeq: ${this.cseq++} REFER`,
                `Refer-To: <${referTo}>`,
                `Content-Length: 0`,
                "",
                "",
            ].join("\r\n");
            this._sendRaw(frame);
            this._closePeer(sessionId);
        }
        this.callbacks.onTerminated?.(sessionId, { transferred: true });
    }

    async attendedTransfer(primarySessionId, consultSessionId) {
        const primary = this.peers.get(primarySessionId);
        const consult = this.peers.get(consultSessionId);
        if (primary && consult) {
            const replaces = encodeURIComponent(consult.callId);
            const referTo = `${consult.targetUri}?Replaces=${replaces}`;
            const frame = [
                `REFER ${primary.targetUri} SIP/2.0`,
                `Via: SIP/2.0/WSS ${this.tabInstanceId}.invalid;branch=z9hG4bK${randomToken(10)}`,
                `To: <${primary.targetUri}>`,
                `From: <${this.sipAor}>;tag=${primary.tag}`,
                `Call-ID: ${primary.callId}`,
                `CSeq: ${this.cseq++} REFER`,
                `Refer-To: <${referTo}>`,
                `Content-Length: 0`,
                "",
                "",
            ].join("\r\n");
            this._sendRaw(frame);
        }
        this._closePeer(primarySessionId);
        this._closePeer(consultSessionId);
        this.callbacks.onTerminated?.(primarySessionId, { transferred: true });
        this.callbacks.onTerminated?.(consultSessionId, { transferred: true });
    }

    _closePeer(sessionId) {
        const entry = this.peers.get(sessionId);
        if (!entry) {
            return;
        }
        try {
            entry.localStream?.getTracks().forEach((t) => t.stop());
            entry.pc?.close();
        } catch {
            // ignore
        }
        this.peers.delete(sessionId);
    }
}
