/* LKSS Internwebb — Material 3 micro-interactions (ripples, HTMX bar, toasts, clipboard) */
(function () {
    "use strict";

    var prefersReducedMotion =
        window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // 1. Material 3 pointer-origin ripple on any .lkss-ripple element (works across HTMX swaps)
    document.addEventListener("pointerdown", function (event) {
        if (prefersReducedMotion || event.button !== 0) {
            return;
        }
        var target = event.target.closest(".lkss-ripple");
        if (!target || target.disabled || target.getAttribute("aria-disabled") === "true") {
            return;
        }

        var rect = target.getBoundingClientRect();
        var size = Math.max(rect.width, rect.height) * 2.1;
        var x = event.clientX - rect.left - size / 2;
        var y = event.clientY - rect.top - size / 2;

        var wave = document.createElement("span");
        wave.className = "lkss-ripple-wave";
        wave.style.width = size + "px";
        wave.style.height = size + "px";
        wave.style.left = x + "px";
        wave.style.top = y + "px";

        target.appendChild(wave);
        wave.addEventListener(
            "animationend",
            function () {
                wave.remove();
            },
            { once: true }
        );
    });

    // 2. HTMX top progress bar
    function getProgressBar() {
        return document.getElementById("lkss-htmx-bar");
    }

    document.addEventListener("htmx:beforeRequest", function () {
        var bar = getProgressBar();
        if (bar) {
            bar.classList.remove("opacity-0");
            bar.classList.add("opacity-100");
        }
    });

    function hideProgressBar() {
        var bar = getProgressBar();
        if (bar) {
            bar.classList.remove("opacity-100");
            bar.classList.add("opacity-0");
        }
    }

    document.addEventListener("htmx:afterRequest", hideProgressBar);
    document.addEventListener("htmx:responseError", hideProgressBar);
    document.addEventListener("htmx:sendError", hideProgressBar);

    // 3. Auto-dismiss floating snackbar toasts after 5 seconds
    document.addEventListener("DOMContentLoaded", function () {
        var toasts = document.querySelectorAll(".lkss-toast");
        toasts.forEach(function (toast) {
            setTimeout(function () {
                toast.style.transition = "opacity 250ms ease, transform 250ms ease";
                toast.style.opacity = "0";
                toast.style.transform = "translateY(8px)";
                setTimeout(function () {
                    toast.remove();
                }, 260);
            }, 5000);
        });
    });

    // 4. One-click clipboard copy helper (e.g. .ics subscription URL)
    window.lkssCopyText = function (text, btn) {
        if (!navigator.clipboard) {
            return;
        }
        navigator.clipboard.writeText(text).then(function () {
            if (!btn) {
                return;
            }
            var labelEl = btn.querySelector("[data-copy-label]");
            var original = labelEl ? labelEl.textContent : btn.textContent;
            if (labelEl) {
                labelEl.textContent = "Kopierad!";
            } else {
                btn.textContent = "Kopierad!";
            }
            setTimeout(function () {
                if (labelEl) {
                    labelEl.textContent = original;
                } else {
                    btn.textContent = original;
                }
            }, 1800);
        });
    };
})();
