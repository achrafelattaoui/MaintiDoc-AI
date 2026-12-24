/* MaintiDoc AI — Frontend Login / Logout / Session & CSRF helper */
(function () {
    "use strict";

    function getCookie(name) {
        var prefix = name + "=";
        var parts = document.cookie.split(";");
        for (var i = 0; i < parts.length; i++) {
            var c = parts[i].trim();
            if (c.indexOf(prefix) === 0) {
                return decodeURIComponent(c.substring(prefix.length));
            }
        }
        return "";
    }

    function csrfHeaders(base) {
        var headers = Object.assign({ "Content-Type": "application/json" }, base || {});
        var csrf = getCookie("maintidoc_csrf");
        if (csrf) {
            headers["X-CSRF-Token"] = csrf;
        }
        return headers;
    }

    function renderAuthState(user) {
        var badge = document.getElementById("authUserBadge");
        var loginBtn = document.getElementById("authLoginBtn");
        var logoutBtn = document.getElementById("authLogoutBtn");
        if (!badge || !loginBtn || !logoutBtn) return;

        if (!user) {
            badge.textContent = "Non connecté";
            loginBtn.style.display = "inline-block";
            logoutBtn.style.display = "none";
            return;
        }

        var groups = Array.isArray(user.user_groups) && user.user_groups.length ? user.user_groups.join(", ") : "-";
        if (user.auth_method === "demo") {
            badge.textContent = "Mode démo (" + groups + ")";
            loginBtn.style.display = "inline-block";
            logoutBtn.style.display = "none";
        } else {
            badge.textContent = user.user_id + " (" + groups + ")";
            loginBtn.style.display = "none";
            logoutBtn.style.display = "inline-block";
        }
    }

    async function refreshSession() {
        try {
            var res = await fetch("/api/me", { credentials: "same-origin" });
            if (res.status === 401) {
                renderAuthState(null);
                openLoginModal();
                return null;
            }
            if (!res.ok) {
                renderAuthState(null);
                return null;
            }
            var user = await res.json();
            renderAuthState(user);
            return user;
        } catch (_e) {
            renderAuthState(null);
            return null;
        }
    }

    function openLoginModal() {
        var modal = document.getElementById("loginModal");
        var errEl = document.getElementById("loginError");
        if (errEl) {
            errEl.style.display = "none";
            errEl.textContent = "";
        }
        if (modal) modal.style.display = "flex";
    }

    function closeLoginModal() {
        var modal = document.getElementById("loginModal");
        if (modal) modal.style.display = "none";
    }

    async function submitLogin(evt) {
        if (evt) evt.preventDefault();
        var userEl = document.getElementById("loginUsername");
        var passEl = document.getElementById("loginPassword");
        var errEl = document.getElementById("loginError");
        var username = userEl ? userEl.value.trim() : "";
        var password = passEl ? passEl.value : "";

        if (!username || !password) {
            if (errEl) {
                errEl.textContent = "Identifiant et mot de passe requis.";
                errEl.style.display = "block";
            }
            return;
        }

        try {
            var res = await fetch("/api/login", {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ username: username, password: password }),
            });
            var data = await res.json();
            if (!res.ok) {
                if (errEl) {
                    errEl.textContent = (data && data.detail) || "Échec d'authentification.";
                    errEl.style.display = "block";
                }
                return;
            }
            if (passEl) passEl.value = "";
            closeLoginModal();
            await refreshSession();
        } catch (_e) {
            if (errEl) {
                errEl.textContent = "Erreur réseau lors de la connexion.";
                errEl.style.display = "block";
            }
        }
    }

    async function logout() {
        try {
            await fetch("/api/logout", {
                method: "POST",
                credentials: "same-origin",
                headers: csrfHeaders(),
            });
        } finally {
            await refreshSession();
        }
    }

    document.addEventListener("DOMContentLoaded", refreshSession);

    window.MaintiDocAuth = {
        getCookie: getCookie,
        csrfHeaders: csrfHeaders,
        refreshSession: refreshSession,
        openLoginModal: openLoginModal,
        closeLoginModal: closeLoginModal,
        submitLogin: submitLogin,
        logout: logout,
    };
})();
