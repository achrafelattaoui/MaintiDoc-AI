/**
 * Composant réutilisable MaintiDocAvatar
 * Gère l'affichage de l'avatar MaintiDoc AI, le fallback SVG inline en cas d'indisponibilité
 * de l'asset graphique, et les 4 états visuels : idle, thinking, responding, error.
 */
(function (global) {
    "use strict";

    var AVATAR_SRC = "/static/maintidoc-avatar.svg";
    var VALID_STATES = ["idle", "thinking", "responding", "error"];

    var FALLBACK_SVG =
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" class="maintidoc-avatar-svg" role="img" aria-label="MaintiDoc AI">' +
        '<rect x="14" y="14" width="36" height="24" rx="7" fill="#ffffff" stroke="#1f4e79" stroke-width="3"/>' +
        '<rect x="19" y="19" width="26" height="12" rx="4" fill="#1f4e79"/>' +
        '<circle cx="27" cy="25" r="2.6" fill="#7ec4ff"/>' +
        '<circle cx="37" cy="25" r="2.6" fill="#7ec4ff"/>' +
        '<rect x="21" y="40" width="22" height="17" rx="3" fill="#ffffff" stroke="#1f4e79" stroke-width="2.5"/>' +
        '<line x1="25" y1="47" x2="39" y2="47" stroke="#1f4e79" stroke-width="2"/>' +
        '<line x1="25" y1="52" x2="36" y2="52" stroke="#4a90d9" stroke-width="2"/>' +
        "</svg>";

    function normalizeState(state) {
        return VALID_STATES.indexOf(state) !== -1 ? state : "idle";
    }

    function createAvatar(options) {
        var opts = options || {};
        var size = opts.size || "md"; // "sm" | "md" | "lg"
        var state = normalizeState(opts.state || "idle");
        var src = opts.src || AVATAR_SRC;
        var label = opts.label || "MaintiDoc AI";

        var wrapper = document.createElement("span");
        wrapper.className = "maintidoc-avatar maintidoc-avatar--" + size + " avatar--" + state;
        wrapper.setAttribute("data-avatar-state", state);
        wrapper.setAttribute("title", label);

        var img = document.createElement("img");
        img.className = "maintidoc-avatar-img";
        img.src = src;
        img.alt = "Avatar " + label;
        img.decoding = "async";

        img.addEventListener("error", function handleImgError() {
            if (wrapper.getAttribute("data-fallback-active") === "true") {
                return;
            }
            wrapper.setAttribute("data-fallback-active", "true");
            img.remove();
            var fallback = document.createElement("span");
            fallback.className = "maintidoc-avatar-fallback";
            fallback.innerHTML = FALLBACK_SVG;
            wrapper.insertBefore(fallback, wrapper.firstChild);
        });

        wrapper.appendChild(img);

        var badge = document.createElement("span");
        badge.className = "maintidoc-avatar-status-dot";
        badge.setAttribute("aria-hidden", "true");
        wrapper.appendChild(badge);

        return wrapper;
    }

    function setAvatarState(element, state) {
        if (!element) {
            return;
        }
        var next = normalizeState(state);
        VALID_STATES.forEach(function (s) {
            element.classList.remove("avatar--" + s);
        });
        element.classList.add("avatar--" + next);
        element.setAttribute("data-avatar-state", next);
    }

    function mountAll() {
        var nodes = document.querySelectorAll("[data-maintidoc-avatar]");
        nodes.forEach(function (node) {
            if (node.getAttribute("data-mounted") === "true") {
                return;
            }
            var size = node.getAttribute("data-size") || "md";
            var state = node.getAttribute("data-state") || "idle";
            var avatarEl = createAvatar({ size: size, state: state });
            node.appendChild(avatarEl);
            node.setAttribute("data-mounted", "true");
        });
    }

    if (typeof document !== "undefined") {
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", mountAll);
        } else {
            mountAll();
        }
    }

    global.MaintiDocAvatar = {
        create: createAvatar,
        setState: setAvatarState,
        mountAll: mountAll,
        AVATAR_SRC: AVATAR_SRC,
        FALLBACK_SVG: FALLBACK_SVG,
    };
})(typeof window !== "undefined" ? window : globalThis);
