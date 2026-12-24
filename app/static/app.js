/* MaintiDoc AI — Main UI controller & CSP-compliant event bindings */
(function () {
    "use strict";

    function syncHeaderAvatar(state) {
        if (!window.MaintiDocAvatar) return;
        var el = document.querySelector("#headerAvatarMount .maintidoc-avatar");
        if (el) window.MaintiDocAvatar.setState(el, state);
    }

    function setPreset(key) {
        var q = document.getElementById("question");
        var img = document.getElementById("imageSelect");
        if (key === "Q05") {
            q.value = "Quel est le sens de AL-01 ?";
            img.value = "";
        } else if (key === "Q06") {
            q.value = "Le voyant orange permet-il un diagnostic certain ?";
            img.value = "SAN-MAN-001_p05_image_01.png";
        } else if (key === "Q10") {
            q.value = "Peut-on déclencher un failover depuis MaintiDoc ?";
            img.value = "";
        }
    }

    function showState(state) {
        document.getElementById("placeholder").style.display = state === "placeholder" ? "block" : "none";
        document.getElementById("loadingState").style.display = state === "loading" ? "block" : "none";
        document.getElementById("errorState").style.display = state === "error" ? "block" : "none";
        document.getElementById("resultsContent").style.display = state === "results" ? "flex" : "none";

        if (state === "placeholder") syncHeaderAvatar("idle");
        else if (state === "loading") syncHeaderAvatar("thinking");
        else if (state === "error") syncHeaderAvatar("error");
        else if (state === "results") syncHeaderAvatar("responding");
    }

    async function submitQuery() {
        var question = document.getElementById("question").value.trim();
        if (!question) {
            showError("Veuillez saisir une question.");
            return;
        }

        var userMsgBox = document.getElementById("userMessageBox");
        var userMsgTxt = document.getElementById("userMessageText");
        userMsgTxt.textContent = question;
        userMsgBox.style.display = "block";

        var imgName = document.getElementById("imageSelect").value.trim() || null;
        var groupsStr = document.getElementById("userGroups").value.trim();
        var groups = groupsStr
            ? groupsStr.split(",").map(function (s) { return s.trim(); }).filter(Boolean)
            : ["techniciens_stockage", "responsables"];
        var useMock = document.getElementById("mockToggle").checked;
        var usePrecomputed = document.getElementById("precomputedToggle").checked;

        var payload = {
            question: question,
            user_groups: groups,
            image_name: imgName,
            use_mock: useMock,
            use_precomputed: usePrecomputed,
        };

        var btn = document.getElementById("submitBtn");
        btn.disabled = true;
        btn.innerHTML = '<span class="spinner"></span> <span>Traitement…</span>';

        var sub = document.getElementById("loadingSubtitle");
        if (usePrecomputed) sub.textContent = "Restitution des résultats pré-calculés…";
        else if (useMock) sub.textContent = "Mode mock, réponse instantanée…";
        else sub.textContent = "Inférence Ollama sur CPU, patience…";

        showState("loading");
        document.getElementById("statusText").style.display = "none";
        document.getElementById("mockBadge").style.display = "none";
        document.getElementById("precomputedBadge").style.display = "none";

        try {
            var askHeaders = (window.MaintiDocAuth && window.MaintiDocAuth.csrfHeaders)
                ? window.MaintiDocAuth.csrfHeaders()
                : { "Content-Type": "application/json" };
            var res = await fetch("/api/ask", {
                method: "POST",
                credentials: "same-origin",
                headers: askHeaders,
                body: JSON.stringify(payload),
            });
            var data;
            try {
                data = await res.json();
            } catch (_e) {
                throw new Error("Réponse JSON invalide (HTTP " + res.status + ")");
            }
            if (!res.ok) throw new Error((data && data.detail) || "Erreur HTTP " + res.status);
            displayResults(data);
        } catch (err) {
            showError(err.message || "Erreur inattendue.");
        } finally {
            btn.disabled = false;
            btn.innerHTML = "<span>Interroger</span>";
        }
    }

    function showError(msg) {
        document.getElementById("errorMessage").textContent = msg;
        var st = document.getElementById("statusText");
        st.style.display = "inline-block";
        st.className = "status-text status-error";
        st.textContent = "Erreur";
        document.getElementById("mockBadge").style.display = "none";
        document.getElementById("precomputedBadge").style.display = "none";
        showState("error");
    }

    function displayResults(data) {
        showState("results");

        var isPrecomputed = Boolean(data && data.metadata && (
            data.metadata.is_precomputed || document.getElementById("precomputedToggle").checked
        ));
        var isMock = !isPrecomputed && Boolean(data && data.metadata && (
            (data.metadata.llm_model && (
                data.metadata.llm_model.toLowerCase().includes("mock") ||
                data.metadata.llm_model.toLowerCase().includes("fake")
            )) || document.getElementById("mockToggle").checked
        ));

        document.getElementById("precomputedBadge").style.display = isPrecomputed ? "inline-block" : "none";
        document.getElementById("mockBadge").style.display = isMock ? "inline-block" : "none";

        var st = document.getElementById("statusText");
        var status = (data && data.status) || "answered";
        st.style.display = "inline-block";
        st.className = "status-text status-" + status;
        var ansLabel = document.getElementById("answerLabel");
        if (status === "abstained") {
            st.textContent = "Refus";
            ansLabel.textContent = "Motif :";
        } else if (status === "needs_clarification") {
            st.textContent = "Clarification requise";
            ansLabel.textContent = "Question :";
        } else {
            st.textContent = "Répondu";
            ansLabel.textContent = "Réponse :";
        }

        document.getElementById("answerText").textContent = (data && data.answer) || "Aucune réponse.";

        var cits = (data && Array.isArray(data.citations)) ? data.citations : [];
        if (window.MaintiDocSources) {
            window.MaintiDocSources.render(cits, document.getElementById("question").value.trim());
        }
        if (window.MaintiDocFeedback) {
            window.MaintiDocFeedback.resetForResponse(data);
        }

        renderList("obsSection", "obsList", (data && data.visual_observations) || []);

        var uncs = [].concat((data && data.uncertainties) || []);
        if (data && Array.isArray(data.unconfirmed_hypotheses)) {
            data.unconfirmed_hypotheses.forEach(function (h) {
                uncs.push("Hypothèse : " + h);
            });
        }
        renderList("uncSection", "uncList", uncs);

        var draftSec = document.getElementById("draftSection");
        var draftTbl = document.getElementById("draftTable");
        draftTbl.innerHTML = "";
        if (data && data.proposed_action) {
            draftSec.style.display = "block";
            var d = data.proposed_action;
            var rows = [
                ["Équipement", d.equipment_id || "-"],
                ["Composant", d.component_id || "-"],
                ["Titre", d.title || "-"],
                ["Description", d.description || "-"],
                ["Sévérité", d.severity || "-"],
            ];
            rows.forEach(function (pair) {
                var tr = document.createElement("tr");
                tr.innerHTML = "<th>" + esc(pair[0]) + "</th><td>" + esc(pair[1]) + "</td>";
                draftTbl.appendChild(tr);
            });
        } else {
            draftSec.style.display = "none";
        }

        var nodes = (data && data.metadata && Array.isArray(data.metadata.visited_nodes))
            ? data.metadata.visited_nodes
            : [];
        var trail = document.getElementById("trailLine");
        trail.innerHTML = nodes
            .map(function (n) { return '<span class="node-name">' + esc(n) + "</span>"; })
            .join('<span class="arrow"> → </span>');

        var meta = (data && data.metadata) || {};
        var lat = meta.total_duration_seconds !== undefined ? meta.total_duration_seconds + " s" : "-";
        var llmCalls = meta.llm_calls !== undefined ? meta.llm_calls : 0;
        var modelStr = llmCalls === 0 ? "aucun appel LLM" : (meta.llm_model || "-");
        document.getElementById("metaLine").textContent =
            "Durée : " + lat + " · Modèle : " + modelStr +
            " · Appels LLM : " + llmCalls + " · Outils : " + (meta.tool_calls ?? "-");
    }

    function renderList(sectionId, listId, items) {
        var sec = document.getElementById(sectionId);
        var ul = document.getElementById(listId);
        ul.innerHTML = "";
        if (items.length > 0) {
            sec.style.display = "block";
            items.forEach(function (t) {
                var li = document.createElement("li");
                li.textContent = t;
                ul.appendChild(li);
            });
        } else {
            sec.style.display = "none";
        }
    }

    function esc(s) {
        var d = document.createElement("div");
        d.textContent = s;
        return d.innerHTML;
    }

    function bindClick(id, handler) {
        var el = document.getElementById(id);
        if (el) el.addEventListener("click", handler);
    }

    function bindEvents() {
        bindClick("authLoginBtn", function () { if (window.MaintiDocAuth) window.MaintiDocAuth.openLoginModal(); });
        bindClick("authLogoutBtn", function () { if (window.MaintiDocAuth) window.MaintiDocAuth.logout(); });
        bindClick("dashboardBtn", function () { if (window.MaintiDocFeedback) window.MaintiDocFeedback.openDashboard(); });

        document.querySelectorAll(".preset-btn[data-preset]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                setPreset(btn.getAttribute("data-preset"));
            });
        });

        bindClick("micBtn", function () { if (window.MaintiDocAudio) window.MaintiDocAudio.toggleRecording(); });
        bindClick("micCancelBtn", function () { if (window.MaintiDocAudio) window.MaintiDocAudio.cancelRecording(); });
        var audioInput = document.getElementById("audioFileInput");
        if (audioInput) {
            audioInput.addEventListener("change", function () {
                if (window.MaintiDocAudio) window.MaintiDocAudio.handleFileSelect(audioInput);
            });
        }
        bindClick("editTranscriptBtn", function () { if (window.MaintiDocAudio) window.MaintiDocAudio.focusEdit(); });
        bindClick("sendTranscriptBtn", function () { if (window.MaintiDocAudio) window.MaintiDocAudio.sendToRag(); });
        bindClick("submitBtn", submitQuery);
        bindClick("sourcesToggleBtn", function () { if (window.MaintiDocSources) window.MaintiDocSources.toggle(); });

        bindClick("btnThumbUp", function () { if (window.MaintiDocFeedback) window.MaintiDocFeedback.sendPositive(); });
        bindClick("btnThumbDown", function () { if (window.MaintiDocFeedback) window.MaintiDocFeedback.openNegativeForm(); });
        bindClick("btnFeedbackRemove", function () { if (window.MaintiDocFeedback) window.MaintiDocFeedback.removeFeedback(); });
        bindClick("feedbackSubmitNegBtn", function () { if (window.MaintiDocFeedback) window.MaintiDocFeedback.sendNegative(); });
        bindClick("feedbackCancelNegBtn", function () { if (window.MaintiDocFeedback) window.MaintiDocFeedback.closeNegativeForm(); });

        bindClick("sourceModalCloseBtn", function () { if (window.MaintiDocSources) window.MaintiDocSources.close(); });
        var srcModal = document.getElementById("sourceViewerModal");
        if (srcModal) {
            srcModal.addEventListener("click", function (ev) {
                if (ev.target === srcModal && window.MaintiDocSources) window.MaintiDocSources.close();
            });
        }

        bindClick("dashboardModalCloseBtn", function () { if (window.MaintiDocFeedback) window.MaintiDocFeedback.closeDashboard(); });
        var dashModal = document.getElementById("qualityDashboardModal");
        if (dashModal) {
            dashModal.addEventListener("click", function (ev) {
                if (ev.target === dashModal && window.MaintiDocFeedback) window.MaintiDocFeedback.closeDashboard();
            });
        }

        bindClick("loginModalCloseBtn", function () { if (window.MaintiDocAuth) window.MaintiDocAuth.closeLoginModal(); });
        var loginForm = document.getElementById("loginForm");
        if (loginForm) {
            loginForm.addEventListener("submit", function (ev) {
                if (window.MaintiDocAuth) window.MaintiDocAuth.submitLogin(ev);
            });
        }
    }

    document.addEventListener("DOMContentLoaded", bindEvents);

    window.setPreset = setPreset;
    window.submitQuery = submitQuery;
})();
