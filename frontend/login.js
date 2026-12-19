(function () {
  "use strict";

  const form = document.getElementById("login-form");
  const usernameInput = document.getElementById("username-input");
  const passwordInput = document.getElementById("password-input");
  const status = document.getElementById("login-status");
  const button = document.getElementById("sign-in-button");

  function setStatus(text, isError) {
    status.textContent = text || "";
    status.classList.toggle("status-error", Boolean(isError));
  }

  function setBusy(value) {
    button.disabled = value;
    button.textContent = value ? "Signing in..." : "Sign in";
  }

  async function readJson(response) {
    let body = null;
    try {
      body = await response.json();
    } catch (error) {
      body = null;
    }
    if (!response.ok) {
      const detail =
        body && typeof body.detail === "string"
          ? body.detail
          : "Could not sign in. Please try again.";
      throw new Error(detail);
    }
    return body;
  }

  async function signIn(event) {
    event.preventDefault();
    if (button.disabled) {
      return;
    }
    const username = usernameInput.value.trim();
    const password = passwordInput.value;
    if (!username || !password) {
      setStatus("Enter your username and password.", true);
      if (!username) {
        usernameInput.focus();
      } else {
        passwordInput.focus();
      }
      return;
    }
    setStatus("Signing in...", false);
    setBusy(true);
    try {
      const response = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: username,
          password: password,
        }),
      });
      await readJson(response);
      setStatus("Signed in. Opening the staff panel...", false);
      window.location.assign("/staff");
    } catch (error) {
      setStatus(error.message || "Could not sign in. Please try again.", true);
      passwordInput.value = "";
      passwordInput.focus();
    } finally {
      setBusy(false);
    }
  }

  function init() {
    form.addEventListener("submit", signIn);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
