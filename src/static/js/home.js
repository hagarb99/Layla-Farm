/* ==========================================================================
   Layla Farm — Home Page GSAP Timeline, Counters, Parallax & Bento (home.js)
   ========================================================================== */

(function () {
  "use strict";

  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  document.addEventListener("DOMContentLoaded", () => {
    const isRtl = document.documentElement.dir === "rtl";

    /* 1. Cursor Flood Hover on Bento Pillars */
    document.querySelectorAll(".lf-bento-tile").forEach((tile) => {
      tile.addEventListener("pointermove", (event) => {
        const rect = tile.getBoundingClientRect();
        const x = event.clientX - rect.left;
        const y = event.clientY - rect.top;
        tile.style.setProperty("--mx", `${x}px`);
        tile.style.setProperty("--my", `${y}px`);
      });
    });

    /* 2. Category Horizontal Scroller Arrows */
    const catTrack = document.getElementById("lfCatScroller");
    const catPrev = document.getElementById("lfCatPrev");
    const catNext = document.getElementById("lfCatNext");
    if (catTrack && catPrev && catNext) {
      const step = 280;
      catPrev.addEventListener("click", () => {
        catTrack.scrollBy({ left: isRtl ? step : -step, behavior: prefersReducedMotion ? "auto" : "smooth" });
      });
      catNext.addEventListener("click", () => {
        catTrack.scrollBy({ left: isRtl ? -step : step, behavior: prefersReducedMotion ? "auto" : "smooth" });
      });
    }

    /* 3. Counters (show final values immediately when reduced motion is enabled) */
    const counterEls = document.querySelectorAll(".js-counter");
    if (prefersReducedMotion) {
      counterEls.forEach((el) => {
        el.textContent = el.getAttribute("data-target") || el.textContent;
      });
      return;
    }

    /* 4. GSAP Counters & Parallax (keep hero text/CTAs crisp & immediately visible) */
    if (window.gsap) {
      if (window.ScrollTrigger) {
        window.gsap.registerPlugin(window.ScrollTrigger);
      }

      counterEls.forEach((el) => {
        const target = parseInt(el.getAttribute("data-target") || "0", 10);
        const state = { val: 0 };
        window.gsap.to(state, {
          val: target,
          duration: 0.65,
          ease: "power2.out",
          onUpdate: () => {
            el.textContent = Math.round(state.val).toString();
          },
        });
      });

      if (window.ScrollTrigger) {
        const storyImg1 = document.querySelector(".lf-blob-mask-1");
        const storyImg2 = document.querySelector(".lf-blob-mask-2");
        if (storyImg1 && storyImg2) {
          window.gsap.to(storyImg1, {
            y: -26,
            ease: "none",
            scrollTrigger: { trigger: "#story", scrub: true },
          });
          window.gsap.to(storyImg2, {
            y: 26,
            ease: "none",
            scrollTrigger: { trigger: "#story", scrub: true },
          });
        }
      }
    }
  });
})();
