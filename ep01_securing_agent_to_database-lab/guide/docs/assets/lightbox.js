// Click-to-zoom lightbox + top-bar Home link for Lab 01 (compatible with Zensical navigation.instant).
(function () {
  var HOME_URL = "https://evekhm.github.io/all-about-agents/";

  function ensureHomeLink() {
    var header = document.querySelector(".md-header__inner");
    if (!header || header.querySelector(".lab-home-link")) return;
    var link = document.createElement("a");
    link.className = "lab-home-link";
    link.href = HOME_URL;
    link.textContent = "← All About Agents Home";
    var search = header.querySelector(".md-search") || header.querySelector(".md-header__source");
    if (search && search.parentNode === header) {
      header.insertBefore(link, search);
    } else {
      header.appendChild(link);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", ensureHomeLink);
  } else {
    ensureHomeLink();
  }
  new MutationObserver(ensureHomeLink).observe(document.documentElement, { childList: true, subtree: true });
  function ensureOverlay() {
    var el = document.getElementById("lab-lightbox");
    if (el) return el;
    el = document.createElement("div");
    el.id = "lab-lightbox";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.setAttribute("aria-label", "Expanded diagram");
    el.innerHTML =
      '<div class="lb-bar">' +
      '  <span class="lb-cap"></span>' +
      '  <span class="lb-actions">' +
      '    <a class="lb-open" target="_blank" rel="noopener">Open full size ↗</a>' +
      '    <button type="button" class="lb-close" aria-label="Close">✕ Close (Esc)</button>' +
      "  </span>" +
      "</div>" +
      '<img alt="">';
    el.addEventListener("click", function (e) {
      if (e.target === el || e.target.tagName === "IMG" || e.target.classList.contains("lb-close")) {
        el.classList.remove("is-open");
      }
    });
    document.body.appendChild(el);
    return el;
  }

  document.addEventListener("click", function (e) {
    var img = e.target && e.target.closest ? e.target.closest("article img") : null;
    if (!img || img.closest("#lab-lightbox")) return;
    var overlay = ensureOverlay();
    var targetImg = overlay.querySelector("img");
    var cap = overlay.querySelector(".lb-cap");
    var openLink = overlay.querySelector(".lb-open");
    var src = img.currentSrc || img.src;
    targetImg.src = src;
    targetImg.alt = img.alt || "";
    cap.textContent = img.alt || "Diagram";
    openLink.href = src;
    overlay.classList.add("is-open");
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      var overlay = document.getElementById("lab-lightbox");
      if (overlay) overlay.classList.remove("is-open");
    }
  });
})();
