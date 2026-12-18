"use strict";

// Sign-in with Firebase Authentication (email and password).
// SkillPulse is invite-only: an admin invites a person, who sets a password
// through a one-time link and then signs in here. The API checks the Firebase
// ID token on every request and maps it to the person's SkillPulse roles.
(() => {
  // Public web settings for the Firebase project. These are not secrets:
  // every Firebase website sends them to the browser.
  const firebaseConfig = {
    apiKey: "AIzaSyC9UGsK8NzBRFMxI07iy6vgbmxQlnYa8yA",
    authDomain: "skillpulse-d79a7.firebaseapp.com",
    projectId: "skillpulse-d79a7",
    storageBucket: "skillpulse-d79a7.firebasestorage.app",
    messagingSenderId: "734354679186",
    appId: "1:734354679186:web:287e64d0ed1f9b0bc28d4b"
  };
  const firebaseSdk = "https://www.gstatic.com/firebasejs/11.0.2";

  // Local development talks to the local API; the live site to Render.
  const isLocal = ["localhost", "127.0.0.1"].includes(location.hostname);
  const apiBase = isLocal
    ? "http:" + "//localhost:8000/api/v1"
    : "https://skillpulse-api-2u74.onrender.com/api/v1";

  // The free API server sleeps after 15 minutes without visitors. Start waking
  // it as soon as the page opens, so it is usually ready by the time someone
  // has typed their password. The answer is not needed, only the wake-up.
  const apiRoot = apiBase.replace(/\/api\/v1$/, "");
  fetch(apiRoot + "/ready", { mode: "no-cors", cache: "no-store" }).catch(() => {});

  // While the server (or the database behind it) is waking up, requests can
  // fail with a network error or 502/503/504. Keep trying for this long.
  const wakeUpWaitMs = 90000;
  const wakeUpRetryMs = 3000;
  const isWakingUp = (error) =>
    error.status === undefined || [502, 503, 504].includes(error.status);
  const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  const status = document.getElementById("login-status");
  const account = document.querySelector(".account-status");
  const loginPage = document.getElementById("login-page");
  const loginActions = document.getElementById("login-actions");
  const appShell = document.querySelector(".app-shell");

  let auth = null;
  let firebase = null;
  let currentUser = null;
  let profileLoaded = false;

  // ---- Sign-in form -------------------------------------------------------
  const form = document.createElement("form");
  form.className = "login-form";
  form.noValidate = false;

  const email = document.createElement("input");
  email.type = "email";
  email.required = true;
  email.autocomplete = "username";
  email.maxLength = 254;

  const password = document.createElement("input");
  password.type = "password";
  password.required = true;
  password.autocomplete = "current-password";
  password.minLength = 6;

  const signInButton = document.createElement("button");
  signInButton.type = "submit";
  signInButton.textContent = "Sign in";

  const forgot = document.createElement("button");
  forgot.type = "button";
  forgot.className = "link-button";
  forgot.textContent = "Forgot your password?";

  function labelled(text, input) {
    const label = document.createElement("label");
    label.textContent = text;
    label.append(input);
    return label;
  }

  form.append(
    labelled("Email address", email),
    labelled("Password", password),
    signInButton,
    forgot
  );
  loginActions.append(form);

  const signOutButton = document.createElement("button");
  signOutButton.type = "button";
  signOutButton.textContent = "Sign out";
  signOutButton.style.marginTop = "0";

  function setSignedInView(isSignedIn) {
    loginPage.hidden = isSignedIn;
    appShell.hidden = !isSignedIn;
    if (isSignedIn) account.after(signOutButton);
    else signOutButton.remove();
  }

  function setBusy(isBusy) {
    signInButton.disabled = isBusy;
    forgot.disabled = isBusy;
  }

  setSignedInView(false);

  // ---- Firebase -----------------------------------------------------------
  async function loadFirebase() {
    if (firebase) return firebase;
    const [appModule, authModule] = await Promise.all([
      import(`${firebaseSdk}/firebase-app.js`),
      import(`${firebaseSdk}/firebase-auth.js`)
    ]);
    const app = appModule.initializeApp(firebaseConfig);
    auth = authModule.getAuth(app);
    firebase = authModule;
    return firebase;
  }

  function friendlyError(error) {
    switch (error?.code) {
      case "auth/invalid-credential":
      case "auth/invalid-email":
      case "auth/user-not-found":
      case "auth/wrong-password":
        return "Email or password is incorrect.";
      case "auth/user-disabled":
        return "This account has been disabled. Please contact your admin.";
      case "auth/too-many-requests":
        return "Too many attempts. Please wait a few minutes and try again.";
      case "auth/network-request-failed":
        return "Network problem. Check your connection and try again.";
      default:
        return error?.message || "Something went wrong. Please try again.";
    }
  }

  // ---- API calls ----------------------------------------------------------
  async function request(path, options = {}) {
    if (!path.startsWith("/") || path.startsWith("//")) {
      throw new Error("Invalid API path.");
    }
    if (!currentUser) {
      throw new Error("Please sign in again.");
    }

    // Firebase refreshes the ID token automatically when it is near expiry.
    const token = await currentUser.getIdToken();
    const headers = new Headers(options.headers);
    headers.set("Authorization", `Bearer ${token}`);

    const response = await fetch(apiBase + path, {
      ...options,
      headers,
      redirect: "error"
    });

    if (!response.ok) {
      if (response.status === 401) {
        account.textContent = "Session expired";
        await signOut();
      }

      let message = `API request failed (${response.status}).`;
      try {
        const payload = await response.clone().json();
        if (typeof payload.detail === "string") {
          message = payload.detail;
        } else if (Array.isArray(payload.detail)) {
          message = payload.detail
            .map((item) => item.msg || JSON.stringify(item))
            .join("; ");
        }
      } catch {
        // Keep the generic message if the response has no JSON detail.
      }
      const error = new Error(message);
      error.status = response.status;
      throw error;
    }

    return response.status === 204 ? null : response.json();
  }

  // Other dashboard code can call the API without reading the token.
  window.skillpulseAuth = { request };

  async function signOut() {
    currentUser = null;
    profileLoaded = false;
    setSignedInView(false);
    if (firebase && auth) await firebase.signOut(auth);
  }

  async function loadProfile() {
    status.textContent =
      "Signing you in… The server may take up to a minute to wake up.";
    const started = Date.now();
    let user;
    for (;;) {
      try {
        user = await request("/auth/me");
        break;
      } catch (error) {
        const waited = Date.now() - started;
        if (!currentUser || !isWakingUp(error) || waited >= wakeUpWaitMs) throw error;
        status.textContent =
          `Waking up the server… (${Math.round(waited / 1000)} seconds so far). ` +
          "This only happens on the first visit after a quiet spell.";
        await pause(wakeUpRetryMs);
      }
    }
    profileLoaded = true;
    setSignedInView(true);
    account.textContent = user.full_name;
    status.textContent = `Signed in as ${user.full_name}.`;
    window.dispatchEvent(new CustomEvent("skillpulse:signed-in", {
      detail: { user }
    }));
  }

  // ---- Events -------------------------------------------------------------
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    setBusy(true);
    status.textContent = "Signing in…";
    try {
      const sdk = await loadFirebase();
      await sdk.signInWithEmailAndPassword(auth, email.value.trim(), password.value);
      password.value = "";
      // onAuthStateChanged loads the SkillPulse profile.
    } catch (error) {
      status.textContent = friendlyError(error);
      setBusy(false);
    }
  });

  forgot.addEventListener("click", async () => {
    if (!email.value.trim() || !email.checkValidity()) {
      status.textContent = "Enter your email address first, then choose Forgot your password?";
      email.focus();
      return;
    }
    setBusy(true);
    try {
      const sdk = await loadFirebase();
      await sdk.sendPasswordResetEmail(auth, email.value.trim());
      // Same message whether or not the account exists, so emails can't be probed.
      status.textContent =
        "If that email has a SkillPulse account, a reset link is on its way. " +
        "Check your inbox and spam folder.";
    } catch (error) {
      status.textContent = friendlyError(error);
    } finally {
      setBusy(false);
    }
  });

  signOutButton.addEventListener("click", async () => {
    signOutButton.disabled = true;
    try {
      await signOut();
      status.textContent = "You have signed out.";
    } finally {
      signOutButton.disabled = false;
    }
  });

  // Firebase remembers the signed-in person between visits.
  loadFirebase()
    .then((sdk) => {
      sdk.onAuthStateChanged(auth, async (user) => {
        currentUser = user;
        if (!user) {
          profileLoaded = false;
          setSignedInView(false);
          setBusy(false);
          return;
        }
        if (profileLoaded) return;
        try {
          await loadProfile();
        } catch (error) {
          // Signed in to Firebase but not (or no longer) invited to SkillPulse.
          const message = error.status === 403 || error.status === 401
            ? "This account does not have access to SkillPulse. Please contact your admin."
            : `Could not load your account: ${error.message}`;
          await signOut();
          status.textContent = message;
        } finally {
          setBusy(false);
        }
      });
    })
    .catch(() => {
      status.textContent = "Could not load sign-in. Check your connection and refresh the page.";
    });
})();
