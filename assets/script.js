// Small, safe micro-polish helpers (no app logic changes)
(function () {
  // Add a body class for targeted styling (future-proof)
  document.documentElement.classList.add("pdfmgr-saas");

  // Smooth scroll for internal jumps (if any)
  try {
    document.documentElement.style.scrollBehavior = "smooth";
  } catch (e) {}

  // Subtle: ensure sidebar close "X" doesn't show if you already removed it via CSS
  // (No-op if it doesn't exist)
  const killButton = () => {
    const buttons = Array.from(document.querySelectorAll("button"));
    for (const b of buttons) {
      const label = (b.getAttribute("aria-label") || "").toLowerCase();
      const title = (b.getAttribute("title") || "").toLowerCase();
      // If any stray "close sidebar" buttons remain, hide them.
      if (label.includes("close sidebar") || title.includes("close sidebar")) {
        b.style.display = "none";
      }
    }
  };

  // Run now and on DOM changes
  killButton();
  const obs = new MutationObserver(() => killButton());
  obs.observe(document.documentElement, { childList: true, subtree: true });
})();