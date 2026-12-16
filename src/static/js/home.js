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

    /* 4. GSAP Hero Staggered Blur-to-Sharp Reveal + Counters + Parallax */
    if (window.gsap) {
      if (window.ScrollTrigger) {
        window.gsap.registerPlugin(window.ScrollTrigger);
      }

      const heroItems = document.querySelectorAll(".js-hero-reveal");
      if (heroItems.length) {
        window.gsap.from(heroItems, {
          y: 30,
          opacity: 0,
          filter: "blur(8px)",
          duration: 0.75,
          stagger: 0.12,
          ease: "power3.out",
          clearProps: "filter,transform",
        });
      }

      counterEls.forEach((el) => {
        const target = parseInt(el.getAttribute("data-target") || "0", 10);
        const state = { val: 0 };
        window.gsap.to(state, {
          val: target,
          duration: 1.5,
          ease: "power2.out",
          scrollTrigger: window.ScrollTrigger
            ? { trigger: el, start: "top 95%", once: true }
            : undefined,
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
