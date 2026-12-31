(function () {
  "use strict";

  function clampHeight(value) {
    var height = Number(value);
    if (!isFinite(height) || height <= 0) {
      return null;
    }
    return Math.max(140, Math.min(4000, Math.ceil(height) + 28));
  }

  window.addEventListener("message", function (event) {
    if (!event.data || event.data.type !== "anki-web-height") {
      return;
    }
    var frames = document.querySelectorAll("iframe.card-frame");
    for (var i = 0; i < frames.length; i += 1) {
      if (event.source === frames[i].contentWindow) {
        var height = clampHeight(event.data.height);
        if (height !== null) {
          frames[i].style.height = height + "px";
        }
      }
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.ctrlKey || event.metaKey || event.altKey) {
      return;
    }
    var target = event.target || {};
    var tag = (target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable) {
      return;
    }
    var form = document.querySelector(".rating-form");
    if (!form || !/^[1-4]$/.test(event.key)) {
      return;
    }
    var button = form.querySelector('button[data-rating="' + event.key + '"]');
    if (button) {
      event.preventDefault();
      button.click();
    }
  });

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form || !form.classList || !form.classList.contains("confirm-form")) {
      return;
    }
    var submitter = event.submitter || form.querySelector('button[type="submit"]');
    var message = submitter && submitter.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
      event.preventDefault();
    }
  });
})();
