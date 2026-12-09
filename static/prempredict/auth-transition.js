// Login and register share one card. Following the link between them swaps the card's
// halves and turns the pitch (see site.css). This script only records which page the
// visitor came from, so the next page knows which way to turn the pitch.
// Loaded without defer so the attribute is set before the first paint.
const AUTH_FROM_KEY = "prempredict:auth-from";

const authFrom = sessionStorage.getItem(AUTH_FROM_KEY);
sessionStorage.removeItem(AUTH_FROM_KEY);
if (authFrom) document.documentElement.dataset.authFrom = authFrom;

// The sponsor reel runs on the wall clock, so it carries on from the same spot on the next page.
const SPONSOR_LOOP_MS = 40000;
document.documentElement.style.setProperty("--sponsor-offset", `${-(Date.now() % SPONSOR_LOOP_MS)}ms`);

document.addEventListener("click", (event) => {
  const link = event.target.closest("[data-auth-switch]");
  if (link) sessionStorage.setItem(AUTH_FROM_KEY, link.dataset.authSwitch);
});
