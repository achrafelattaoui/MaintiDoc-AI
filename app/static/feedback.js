/**
 * MaintiDocFeedback — Feedback utilisateur (👍/👎, catégories, commentaire)
 * et Dashboard Qualité réservé au rôle responsables.
 */
(function (global) {
    "use strict";

    var _currentResponseId = null;
    var _currentResponseStatus = null;
    var _currentCitationCount = 0;
    var _activeRating = null;

    function _getCookie(name) {
        var match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
        return match ? decodeURIComponent(match[2]) : "";
    }

    function _csrfHeaders() {
        var h = { "Content-Type": "application/json" };
        var csrf = _getCookie("maintidoc_csrf");
        if (csrf) h["X-CSRF-Token"] = csrf;
        return h;
    }

    function _el(tag, className, text) {
        var n = document.createElement(tag);
        if (className) n.className = className;
        if (text !== undefined && text !== null) n.textContent = String(text);
        return n;
    }

    function resetForResponse(data) {
        _currentResponseId = (data && data.response_id) || null;
        _currentResponseStatus = (data && data.status) || "answered";
        _currentCitationCount = (data && Array.isArray(data.citations)) ? data.citations.length : 0;
        _activeRating = null;

        var bar = document.getElementById("feedbackBar");
        var form = document.getElementById("negativeFeedbackForm");
        var msg = document.getElementById("feedbackStatusMsg");
        var removeBtn = document.getElementById("btnFeedbackRemove");
        var upBtn = document.getElementById("btnThumbUp");
        var downBtn = document.getElementById("btnThumbDown");
        var commentEl = document.getElementById("feedbackComment");

        if (form) form.style.display = "none";
        if (msg) { msg.style.display = "none"; msg.textContent = ""; }
        if (removeBtn) removeBtn.style.display = "none";
        if (upBtn) upBtn.classList.remove("active");
        if (downBtn) downBtn.classList.remove("active");
        if (commentEl) commentEl.value = "";

        if (bar) {
            bar.style.display = _currentResponseId ? "flex" : "none";
        }
    }

    function _applySavedState(rating, msgText) {
        _activeRating = rating;
        var upBtn = document.getElementById("btnThumbUp");
        var downBtn = document.getElementById("btnThumbDown");
        var removeBtn = document.getElementById("btnFeedbackRemove");
        var msg = document.getElementById("feedbackStatusMsg");
        var form = document.getElementById("negativeFeedbackForm");

        if (upBtn) upBtn.classList.toggle("active", rating === "positive");
        if (downBtn) downBtn.classList.toggle("active", rating === "negative");
        if (removeBtn) removeBtn.style.display = rating ? "inline-block" : "none";
        if (form && rating !== "negative") form.style.display = "none";
        if (msg) {
            msg.textContent = msgText || "";
            msg.style.display = msgText ? "inline-block" : "none";
        }
    }

    async function sendPositive() {
        if (!_currentResponseId) return;
        await _submit({
            response_id: _currentResponseId,
            rating: "positive",
            response_status: _currentResponseStatus,
            citation_count: _currentCitationCount,
        });
    }

    function openNegativeForm() {
        var form = document.getElementById("negativeFeedbackForm");
        if (form) form.style.display = "flex";
    }

    function closeNegativeForm() {
        var form = document.getElementById("negativeFeedbackForm");
        if (form) form.style.display = "none";
    }

    async function sendNegative() {
        if (!_currentResponseId) return;
        var catEl = document.getElementById("feedbackCategory");
        var commentEl = document.getElementById("feedbackComment");
        var category = catEl ? catEl.value : "autre";
        var comment = commentEl ? commentEl.value.trim() : "";

        await _submit({
            response_id: _currentResponseId,
            rating: "negative",
            category: category,
            comment: comment || null,
            response_status: _currentResponseStatus,
            citation_count: _currentCitationCount,
        });
        closeNegativeForm();
    }

    async function _submit(payload) {
        try {
            var res = await fetch("/api/feedback", {
                method: "POST",
                credentials: "same-origin",
                headers: _csrfHeaders(),
                body: JSON.stringify(payload),
            });
            if (res.status === 401 && window.MaintiDocAuth) {
                window.MaintiDocAuth.openLoginModal();
            }
            var data = null;
            try { data = await res.json(); } catch (_e) { data = null; }
            if (!res.ok) {
                _applySavedState(_activeRating, (data && data.detail) || "Erreur d'enregistrement.");
                return;
            }
            _applySavedState(payload.rating, "Merci, votre avis a été enregistré.");
        } catch (_err) {
            _applySavedState(_activeRating, "Impossible d'enregistrer le feedback.");
        }
    }

    async function removeFeedback() {
        if (!_currentResponseId) return;
        try {
            var res = await fetch("/api/feedback/" + encodeURIComponent(_currentResponseId), {
                method: "DELETE",
                credentials: "same-origin",
                headers: _csrfHeaders(),
            });
            if (res.status === 401 && window.MaintiDocAuth) {
                window.MaintiDocAuth.openLoginModal();
                return;
            }
            if (res.ok) {
                _applySavedState(null, "Avis retiré.");
            }
        } catch (_err) {
            _applySavedState(_activeRating, "Erreur lors du retrait.");
        }
    }

    function closeDashboard() {
        var modal = document.getElementById("qualityDashboardModal");
        if (modal) modal.style.display = "none";
    }

    async function openDashboard() {
        var modal = document.getElementById("qualityDashboardModal");
        var body = document.getElementById("qualityDashboardBody");
        var errBox = document.getElementById("qualityDashboardError");
        var errMsg = document.getElementById("qualityDashboardErrorMsg");
        if (!modal || !body || !errBox) return;

        modal.style.display = "flex";
        body.innerHTML = "";
        errBox.style.display = "none";

        try {
            var res = await fetch("/api/feedback/dashboard", {
                method: "GET",
                credentials: "same-origin",
            });
            if (res.status === 401 && window.MaintiDocAuth) {
                window.MaintiDocAuth.openLoginModal();
            }
            var data = null;
            try { data = await res.json(); } catch (_e) { data = null; }
            if (!res.ok) {
                errBox.style.display = "block";
                if (errMsg) errMsg.textContent = (data && data.detail) || "Accès refusé (HTTP " + res.status + ")";
                return;
            }
            _renderDashboard(body, data);
        } catch (_err) {
            errBox.style.display = "block";
            if (errMsg) errMsg.textContent = "Erreur de chargement du dashboard.";
        }
    }

    function _renderDashboard(container, data) {
        if (data.sample_warning) {
            container.appendChild(_el("div", "dashboard-warning", data.sample_warning));
        }

        var kpiGrid = _el("div", "dashboard-kpi-grid");
        var ratioPct = Math.round((data.positive_ratio || 0) * 100) + " %";
        [
            ["Total observations", String(data.total_feedbacks || 0)],
            ["Positifs (👍)", String(data.positive_count || 0)],
            ["Négatifs (👎)", String(data.negative_count || 0)],
            ["Ratio positif", ratioPct],
        ].forEach(function (pair) {
            var card = _el("div", "dashboard-kpi-card");
            card.appendChild(_el("div", "dashboard-kpi-label", pair[0]));
            card.appendChild(_el("div", "dashboard-kpi-value", pair[1]));
            kpiGrid.appendChild(card);
        });
        container.appendChild(kpiGrid);

        if (Array.isArray(data.negative_categories) && data.negative_categories.length > 0) {
            container.appendChild(_el("label", "", "Principales catégories de feedback négatif :"));
            var ul = _el("ul", "info-list unc");
            data.negative_categories.forEach(function (item) {
                ul.appendChild(_el("li", "", item.label + " : " + item.count));
            });
            container.appendChild(ul);
        }

        if (Array.isArray(data.timeline) && data.timeline.length > 0) {
            container.appendChild(_el("label", "", "Évolution temporelle :"));
            var tbl = _el("table", "sources-table");
            tbl.innerHTML = "<thead><tr><th>Date</th><th>👍</th><th>👎</th><th>Total</th></tr></thead>";
            var tb = document.createElement("tbody");
            data.timeline.forEach(function (row) {
                var tr = document.createElement("tr");
                tr.appendChild(_el("td", "", row.date));
                tr.appendChild(_el("td", "", row.positive));
                tr.appendChild(_el("td", "", row.negative));
                tr.appendChild(_el("td", "", row.total));
                tb.appendChild(tr);
            });
            tbl.appendChild(tb);
            container.appendChild(tbl);
        }

        if (data.rag_evaluation_reference && data.rag_evaluation_reference.run_id) {
            var ref = data.rag_evaluation_reference;
            container.appendChild(
                _el(
                    "div",
                    "source-meta-banner",
                    "Référence évaluation RAG (" + ref.run_id + ") — Faithfulness : " +
                    (ref.faithfulness ?? "-") + " · Answer Relevance : " + (ref.answer_relevance ?? "-") +
                    " · Citation Validity : " + (ref.citation_validity_rate ?? "-") +
                    " · Hallucination : " + (ref.hallucination_rate ?? "-")
                )
            );
        }

        container.appendChild(
            _el("p", "meta-line", "Gouvernance : les feedbacks alimentent l'analyse continue sans réentraînement automatique.")
        );
    }

    global.MaintiDocFeedback = {
        resetForResponse: resetForResponse,
        sendPositive: sendPositive,
        openNegativeForm: openNegativeForm,
        closeNegativeForm: closeNegativeForm,
        sendNegative: sendNegative,
        removeFeedback: removeFeedback,
        openDashboard: openDashboard,
        closeDashboard: closeDashboard,
    };
})(typeof window !== "undefined" ? window : globalThis);
