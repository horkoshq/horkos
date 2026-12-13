// The sign-in page: turns the one-time code in the address's fragment into a browser session.
// The fragment is never sent to a server. The code leaves the address bar before any request,
// so it isn't kept in history or shown again. The session is kept in localStorage, which only
// pages of this exact origin (scheme, host and port) can read. Never inline: the page's
// Content-Security-Policy allows scripts from the room itself only. A browser test comes with P4.11.
// credentials is "same-origin", fetch's default: the room sets and reads no cookies, and a proxy
// in front of it that logs in with HTTP authentication or a cookie of its own still sees its
// login on this request; "omit" would drop it. Source, checked 13 Dec 2026:
// https://fetch.spec.whatwg.org/#http-network-or-cache-fetch (steps 8.3 and 8.21).
"use strict";

(function () {
  var status = document.getElementById("status");
  var STALE = "This sign-in link was already used or is more than a minute old. Run horkos open again.";

  function say(text) {
    status.textContent = text;
  }

  var match = /(?:^#|&)code=([^&]+)/.exec(window.location.hash);
  history.replaceState(null, "", window.location.pathname);
  if (!match) {
    say("This page needs a sign-in link. Run horkos open to get one.");
    return;
  }

  fetch("/api/auth/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code: decodeURIComponent(match[1]) }),
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error"
  })
    .then(function (response) {
      if (!response.ok) {
        throw new Error("refused");
      }
      return response.json();
    })
    .then(function (answer) {
      if (typeof answer.session !== "string") {
        throw new Error("refused");
      }
      window.localStorage.setItem("horkos.session", answer.session);
      say("Signed in to this room. You can close this tab.");
    })
    .catch(function () {
      say(STALE);
    });
})();
