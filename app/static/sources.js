/**
 * MaintiDocSources — Citations interactives et panneau de consultation documentaire.
 * Aucun HTML brut non échappé n'est injecté (protection XSS).
 */
(function (global) {
    "use strict";

    var _currentCitations = [];
    var _currentQuery = "";

    function _el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
    }

    function _renderHighlightedExcerpt(container, text, query) {
        container.innerHTML = "";
        if (!text) {
            container.appendChild(_el("span", "source-empty-text", "Aucun extrait textuel enregistré pour cette référence."));
            return;
        }
        var tokens = (query || "")
            .split(/\s+/)
            .map(function (t) { return t.replace(/[^A-Za-z0-9À-ÿ_-]/g, ""); })
            .filter(function (t) { return t.length >= 3; })
            .slice(0, 6);

        if (tokens.length === 0) {
            container.textContent = text;
            return;
        }

        var escaped = tokens.map(function (t) {
            return t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        });
        var re = new RegExp("(" + escaped.join("|") + ")", "gi");
        var parts = text.split(re);
        parts.forEach(function (part) {
            if (!part) return;
            if (re.test(part)) {
                re.lastIndex = 0;
                container.appendChild(_el("mark", "source-highlight", part));
            } else {
                container.appendChild(document.createTextNode(part));
            }
        });
    }

    function renderCitationsUI(citations, query) {
        _currentCitations = Array.isArray(citations) ? citations : [];
        _currentQuery = query || "";

        var inlineRow = document.getElementById("inlineCitationsRow");
        var toggleBtn = document.getElementById("sourcesToggleBtn");
        var srcSec = document.getElementById("sourcesSection");
        var srcBody = document.getElementById("sourcesBody");

        if (inlineRow) inlineRow.innerHTML = "";
        if (srcBody) srcBody.innerHTML = "";

        if (_currentCitations.length === 0) {
            if (toggleBtn) toggleBtn.style.display = "none";
            if (inlineRow) inlineRow.style.display = "none";
            if (srcSec) srcSec.style.display = "none";
            return;
        }

        if (toggleBtn) {
            toggleBtn.style.display = "inline-flex";
            toggleBtn.textContent = "Sources utilisées (" + _currentCitations.length + ")";
            toggleBtn.setAttribute("aria-expanded", "true");
        }
        if (inlineRow) {
            inlineRow.style.display = "flex";
            _currentCitations.forEach(function (c, idx) {
                var btn = _el(
                    "button",
                    "citation-pill",
                    "[" + (c.evidence_id || ("E" + (idx + 1))) + "] " + (c.document_id || "-") + " · p." + (c.page ?? "-")
                );
                btn.type = "button";
                btn.title = "Consulter la source " + (c.element_id || "");
                btn.addEventListener("click", function () {
                    openSourceModal(c);
                });
                inlineRow.appendChild(btn);
            });
        }

        if (srcSec && srcBody) {
            srcSec.style.display = "block";
            _currentCitations.forEach(function (c, idx) {
                var tr = document.createElement("tr");
                tr.className = "source-row-interactive";

                var tdRef = _el("td", "", c.evidence_id || ("E" + (idx + 1)));
                var tdDoc = _el("td", "", c.document_id || "-");
                var tdVer = _el("td", "", c.version || "-");
                var tdPage = _el("td", "", c.page ?? "-");
                var tdElem = _el("td", "", c.element_id || "-");

                var tdAction = document.createElement("td");
                var viewBtn = _el("button", "source-view-btn", "Consulter");
                viewBtn.type = "button";
                viewBtn.addEventListener("click", function (ev) {
                    ev.stopPropagation();
                    openSourceModal(c);
                });
                tdAction.appendChild(viewBtn);

                tr.addEventListener("click", function () {
                    openSourceModal(c);
                });

                tr.appendChild(tdRef);
                tr.appendChild(tdDoc);
                tr.appendChild(tdVer);
                tr.appendChild(tdPage);
                tr.appendChild(tdElem);
                tr.appendChild(tdAction);
                srcBody.appendChild(tr);
            });
        }
    }

    function toggleSourcesSection() {
        var srcSec = document.getElementById("sourcesSection");
        var toggleBtn = document.getElementById("sourcesToggleBtn");
        if (!srcSec || !toggleBtn) return;
        var isHidden = srcSec.style.display === "none";
        srcSec.style.display = isHidden ? "block" : "none";
        toggleBtn.setAttribute("aria-expanded", isHidden ? "true" : "false");
    }

    function closeSourceModal() {
        var modal = document.getElementById("sourceViewerModal");
        if (modal) {
            modal.style.display = "none";
            var frame = document.getElementById("sourcePdfFrame");
            if (frame) frame.src = "about:blank";
        }
    }

    async function openSourceModal(citation) {
        var modal = document.getElementById("sourceViewerModal");
        if (!modal || !citation) return;

        var loadingEl = document.getElementById("sourceViewerLoading");
        var errorEl = document.getElementById("sourceViewerError");
        var errorMsgEl = document.getElementById("sourceViewerErrorMsg");
        var bodyEl = document.getElementById("sourceViewerBody");
        var titleEl = document.getElementById("sourceModalTitle");
        var metaEl = document.getElementById("sourceViewerMeta");
        var excerptEl = document.getElementById("sourceViewerExcerpt");
        var imgWrap = document.getElementById("sourceViewerImageWrap");
        var imgEl = document.getElementById("sourceViewerImage");
        var imgCaption = document.getElementById("sourceViewerImageCaption");
        var pdfWrap = document.getElementById("sourceViewerPdfWrap");
        var pdfFrame = document.getElementById("sourcePdfFrame");
        var pdfFallback = document.getElementById("sourcePdfFallback");

        modal.style.display = "flex";
        if (loadingEl) loadingEl.style.display = "block";
        if (errorEl) errorEl.style.display = "none";
        if (bodyEl) bodyEl.style.display = "none";

        var docId = citation.document_id || "";
        var page = citation.page || 1;
        var elemId = citation.element_id || "";
        var refId = citation.evidence_id || "E1";

        if (titleEl) {
            titleEl.textContent = "[" + refId + "] " + docId + " — Page " + page;
        }

        try {
            var url =
                "/api/documents/" +
                encodeURIComponent(docId) +
                "/evidence?element_id=" +
                encodeURIComponent(elemId) +
                "&page=" +
                encodeURIComponent(page);

            var res = await fetch(url, { method: "GET", credentials: "same-origin" });
            if (res.status === 401 && window.MaintiDocAuth) {
                window.MaintiDocAuth.openLoginModal();
            }
            var data = null;
            try { data = await res.json(); } catch (_e) { data = null; }
            if (!res.ok) {
                throw new Error((data && data.detail) || "Accès refusé ou document indisponible (HTTP " + res.status + ")");
            }

            if (loadingEl) loadingEl.style.display = "none";
            if (bodyEl) bodyEl.style.display = "flex";

            var docMeta = (data && data.document) || {};
            if (metaEl) {
                metaEl.textContent =
                    "Document : " + (docMeta.title || docId) +
                    " · Version : " + (docMeta.version || citation.version || "-") +
                    " · Référence : " + (elemId || "-") +
                    (docMeta.equipment_family ? " · Famille : " + docMeta.equipment_family : "");
            }

            var excerptText = (data && data.excerpt) || citation.excerpt || "";
            if (excerptEl) {
                _renderHighlightedExcerpt(excerptEl, excerptText, _currentQuery);
            }

            if (imgWrap && imgEl && data && data.image_name) {
                imgWrap.style.display = "block";
                imgEl.src = "/api/images/" + encodeURIComponent(data.image_name);
                imgEl.alt = "Figure technique " + docId + " page " + page;
                if (imgCaption) {
                    imgCaption.textContent = "Image associée (" + data.image_name + ") — Page " + page;
                }
            } else if (imgWrap) {
                imgWrap.style.display = "none";
            }

            if (pdfWrap && pdfFrame && pdfFallback) {
                if (data && data.pdf_available) {
                    pdfWrap.style.display = "block";
                    pdfFallback.style.display = "none";
                    pdfFrame.src =
                        "/api/documents/" +
                        encodeURIComponent(docId) +
                        "/pdf?page=" +
                        encodeURIComponent(page) +
                        "#page=" +
                        encodeURIComponent(page);
                } else {
                    pdfWrap.style.display = "none";
                    pdfFallback.style.display = "block";
                }
            }
        } catch (err) {
            if (loadingEl) loadingEl.style.display = "none";
            if (bodyEl) bodyEl.style.display = "none";
            if (errorEl) errorEl.style.display = "block";
            if (errorMsgEl) errorMsgEl.textContent = err.message || "Impossible de charger la source.";
        }
    }

    if (typeof document !== "undefined") {
        document.addEventListener("keydown", function (ev) {
            if (ev.key === "Escape") closeSourceModal();
        });
    }

    global.MaintiDocSources = {
        render: renderCitationsUI,
        toggle: toggleSourcesSection,
        open: openSourceModal,
        close: closeSourceModal,
    };
})(typeof window !== "undefined" ? window : globalThis);
