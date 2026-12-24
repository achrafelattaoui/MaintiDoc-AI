/**
 * MaintiDocAudio — Enregistrement microphone, import audio (WAV/MP3/M4A/WebM),
 * transcription ASR locale, correction utilisateur et envoi au pipeline RAG existant.
 */
(function (global) {
    "use strict";

    var _mediaRecorder = null;
    var _mediaStream = null;
    var _chunks = [];
    var _timerInterval = null;
    var _recSeconds = 0;
    var _cancelled = false;
    var _state = "idle"; // idle | recording | processing | transcription_ready | error

    function _getCookie(name) {
        var match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
        return match ? decodeURIComponent(match[2]) : "";
    }

    function _setState(nextState, msg) {
        _state = nextState;
        var panel = document.getElementById("audioPanel");
        var micBtn = document.getElementById("micBtn");
        var cancelBtn = document.getElementById("micCancelBtn");
        var statusEl = document.getElementById("audioStatusText");
        var recBadge = document.getElementById("audioRecBadge");
        var box = document.getElementById("transcriptionBox");

        if (panel) panel.setAttribute("data-audio-state", nextState);
        if (micBtn) {
            micBtn.classList.toggle("recording", nextState === "recording");
            micBtn.textContent = nextState === "recording" ? "⏹ Arrêter" : "🎤 Dicter";
            micBtn.disabled = nextState === "processing";
        }
        if (cancelBtn) {
            cancelBtn.style.display = nextState === "recording" ? "inline-block" : "none";
        }
        if (recBadge) {
            recBadge.style.display = nextState === "recording" ? "inline-flex" : "none";
        }
        if (box) {
            box.style.display = nextState === "transcription_ready" ? "flex" : "none";
        }
        if (statusEl) {
            statusEl.textContent = msg || "";
            statusEl.className = "audio-status-text" + (nextState === "error" ? " audio-status-error" : "");
            statusEl.style.display = msg ? "block" : "none";
        }
    }

    function _formatSeconds(sec) {
        var m = Math.floor(sec / 60);
        var s = sec % 60;
        return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
    }

    function _stopStream() {
        if (_timerInterval) {
            clearInterval(_timerInterval);
            _timerInterval = null;
        }
        if (_mediaStream) {
            _mediaStream.getTracks().forEach(function (t) { t.stop(); });
            _mediaStream = null;
        }
    }

    async function toggleRecording() {
        if (_state === "recording" && _mediaRecorder) {
            _cancelled = false;
            _mediaRecorder.stop();
            return;
        }
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            _setState("error", "Microphone non supporté par ce navigateur. Utilisez l'import de fichier audio.");
            return;
        }
        try {
            _mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        } catch (err) {
            var reason = (err && err.name === "NotAllowedError")
                ? "Permission microphone refusée. Autorisez l'accès ou importez un fichier audio."
                : "Microphone indisponible (" + ((err && err.message) || "erreur matériel") + ").";
            _setState("error", reason);
            return;
        }

        _chunks = [];
        _cancelled = false;
        _recSeconds = 0;
        var timerEl = document.getElementById("audioRecTimer");
        if (timerEl) timerEl.textContent = "00:00";

        try {
            _mediaRecorder = new MediaRecorder(_mediaStream);
        } catch (_e) {
            _stopStream();
            _setState("error", "Impossible de démarrer l'enregistrement WebM.");
            return;
        }

        _mediaRecorder.ondataavailable = function (ev) {
            if (ev.data && ev.data.size > 0) _chunks.push(ev.data);
        };
        _mediaRecorder.onstop = async function () {
            _stopStream();
            if (_cancelled) {
                _setState("idle", "Enregistrement annulé.");
                return;
            }
            var blob = new Blob(_chunks, { type: "audio/webm" });
            await uploadAndTranscribe(blob, "micro_question.webm");
        };

        _mediaRecorder.start();
        _setState("recording", "");
        _timerInterval = setInterval(function () {
            _recSeconds += 1;
            if (timerEl) timerEl.textContent = _formatSeconds(_recSeconds);
        }, 1000);
    }

    function cancelRecording() {
        _cancelled = true;
        if (_mediaRecorder && _state === "recording") {
            _mediaRecorder.stop();
        } else {
            _stopStream();
            _setState("idle", "");
        }
    }

    async function handleFileSelect(inputEl) {
        if (!inputEl || !inputEl.files || !inputEl.files[0]) return;
        var file = inputEl.files[0];
        await uploadAndTranscribe(file, file.name);
        inputEl.value = "";
    }

    async function uploadAndTranscribe(fileOrBlob, filename) {
        _setState("processing", "Transcription locale en cours…");
        var formData = new FormData();
        formData.append("file", fileOrBlob, filename || "audio.webm");

        var headers = {};
        var csrf = _getCookie("maintidoc_csrf");
        if (csrf) headers["X-CSRF-Token"] = csrf;

        try {
            var res = await fetch("/api/audio/transcribe", {
                method: "POST",
                headers: headers,
                body: formData,
            });
            var data = null;
            try { data = await res.json(); } catch (_e) { data = null; }
            if (!res.ok) {
                throw new Error((data && data.detail) || "Échec de la transcription (HTTP " + res.status + ")");
            }

            var draft = document.getElementById("transcriptionDraft");
            var meta = document.getElementById("transcriptionMeta");
            if (draft) draft.value = data.text || "";
            if (meta) {
                var probPct = Math.round((data.language_probability || 0) * 100);
                var confText = data.confidence_label === "high"
                    ? "élevée"
                    : (data.confidence_label === "medium" ? "moyenne — relisez attentivement" : "incertaine — vérification requise");
                meta.textContent =
                    "Langue détectée : " + (data.language || "?") +
                    " (" + probPct + " %, confiance " + confText + ") · " +
                    "Durée : " + (data.duration_seconds ?? "-") + " s";
            }
            _setState("transcription_ready", "");
        } catch (err) {
            _setState("error", err.message || "Erreur lors de la transcription audio.");
        }
    }

    function focusEdit() {
        var draft = document.getElementById("transcriptionDraft");
        if (draft) {
            draft.focus();
            draft.setSelectionRange(draft.value.length, draft.value.length);
        }
    }

    function sendToRag() {
        var draft = document.getElementById("transcriptionDraft");
        var qBox = document.getElementById("question");
        if (!draft || !qBox) return;
        var text = draft.value.trim();
        if (!text) {
            _setState("error", "La transcription est vide. Veuillez saisir ou dicter une question.");
            return;
        }
        qBox.value = text;
        _setState("idle", "Question transcrite envoyée à MaintiDoc AI.");
        if (typeof global.submitQuery === "function") {
            global.submitQuery();
        }
    }

    global.MaintiDocAudio = {
        toggleRecording: toggleRecording,
        cancelRecording: cancelRecording,
        handleFileSelect: handleFileSelect,
        uploadAndTranscribe: uploadAndTranscribe,
        focusEdit: focusEdit,
        sendToRag: sendToRag,
        getState: function () { return _state; },
    };
})(typeof window !== "undefined" ? window : globalThis);
