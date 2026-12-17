/* ==========================================================================
   Layla Farm — Storefront Core Interactions & Mini-Cart (main.js)
   ========================================================================== */

(function () {
  "use strict";

  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* 1. Branded Logo Splash Preloader (first load only, ~850ms) */
  const preloader = document.getElementById("lfPreloader");
  if (preloader) {
    const alreadySeen = sessionStorage.getItem("lf_preloaded") === "1";
    if (alreadySeen || prefersReducedMotion) {
      preloader.remove();
    } else {
      sessionStorage.setItem("lf_preloaded", "1");
      const hidePreloader = () => {
        preloader.classList.add("is-hidden");
        window.setTimeout(() => preloader.remove(), 380);
      };
      window.setTimeout(hidePreloader, 850);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    /* 2. Scroll Progress Bar + Glass Navbar after 40px */
    const navbar = document.getElementById("lfNavbar");
    const progressBar = document.getElementById("lfScrollProgressBar");
    let ticking = false;

    function updateOnScroll() {
      const scrollY = window.scrollY || window.pageYOffset || 0;
      if (navbar) navbar.classList.toggle("is-scrolled", scrollY > 40);
      if (progressBar) {
        const docHeight = document.documentElement.scrollHeight - window.innerHeight;
        const ratio = docHeight > 0 ? Math.min(1, Math.max(0, scrollY / docHeight)) : 0;
        progressBar.style.transform = `scaleX(${ratio})`;
      }
      ticking = false;
    }

    window.addEventListener(
      "scroll",
      () => {
        if (!ticking) {
          window.requestAnimationFrame(updateOnScroll);
          ticking = true;
        }
      },
      { passive: true }
    );
    updateOnScroll();

    /* 3. AOS Initialization (direction-aware RTL/LTR) */
    const isRtl = document.documentElement.dir === "rtl";
    document.querySelectorAll("[data-aos-dir='start']").forEach((el) => {
      el.setAttribute("data-aos", isRtl ? "fade-left" : "fade-right");
    });
    document.querySelectorAll("[data-aos-dir='end']").forEach((el) => {
      el.setAttribute("data-aos", isRtl ? "fade-right" : "fade-left");
    });

    if (window.AOS) {
      window.AOS.init({
        once: true,
        duration: 800,
        easing: "ease-out-cubic",
        offset: 80,
        disable: () => prefersReducedMotion,
      });
    }

    /* 4. Toast Helper + Auto-dismiss Django messages */
    const toastStack = document.getElementById("lfToastStack");

    function showToast(message, variant = "success") {
      if (!toastStack || !message) return;
      const toast = document.createElement("div");
      toast.className = `lf-toast ${variant === "danger" || variant === "error" ? "is-danger" : ""}`;
      toast.setAttribute("role", "status");
      toast.innerHTML = `
        <div class="d-flex align-items-center gap-2 small fw-medium">
          <i class="bi ${variant === "danger" || variant === "error" ? "bi-exclamation-circle text-danger" : "bi-check-circle-fill lf-text-leaf"}"></i>
          <span class="lf-toast-text"></span>
        </div>
        <button type="button" class="btn-close btn-sm shadow-none" aria-label="Close"></button>
      `;
      toast.querySelector(".lf-toast-text").textContent = message;
      toast.querySelector(".btn-close").addEventListener("click", () => toast.remove());
      toastStack.appendChild(toast);
      window.setTimeout(() => toast.remove(), 3600);
    }

    window.LaylaToast = { show: showToast };

    if (toastStack) {
      toastStack.querySelectorAll(".lf-toast").forEach((existingToast) => {
        const closeBtn = existingToast.querySelector(".btn-close");
        if (closeBtn) closeBtn.addEventListener("click", () => existingToast.remove());
        window.setTimeout(() => existingToast.remove(), 4200);
      });
    }

    /* 5. Quantity Steppers (Card & Detail) */
    function bindSteppers(scope = document) {
      scope.querySelectorAll(".js-qty-stepper").forEach((stepper) => {
        if (stepper.dataset.bound === "1") return;
        stepper.dataset.bound = "1";
        const input = stepper.querySelector(".js-qty-input");
        const dec = stepper.querySelector(".js-qty-dec");
        const inc = stepper.querySelector(".js-qty-inc");
        const maxVal = parseInt(stepper.getAttribute("data-max") || "999", 10);
        if (!input) return;

        if (dec) {
          dec.addEventListener("click", () => {
            const cur = parseInt(input.value || "1", 10);
            input.value = String(Math.max(1, cur - 1));
            input.dispatchEvent(new Event("change", { bubbles: true }));
          });
        }
        if (inc) {
          inc.addEventListener("click", () => {
            const cur = parseInt(input.value || "1", 10);
            input.value = String(Math.min(maxVal, cur + 1));
            input.dispatchEvent(new Event("change", { bubbles: true }));
          });
        }
      });
    }
    bindSteppers();

    function updateCartBadges(count) {
      ["nav-cart-badge", "nav-cart-badge-mobile", "mobile-cart-badge"].forEach((id) => {
        const badge = document.getElementById(id);
        if (!badge) return;
        badge.textContent = count;
        badge.classList.toggle("d-none", count === 0);
        badge.classList.remove("lf-badge-pop");
        void badge.offsetWidth;
        badge.classList.add("lf-badge-pop");
      });
    }

    window.LaylaCartUI = { updateBadges: updateCartBadges };

    /* 6. Mini-Cart Drawer (hydrates via existing orders:cart_detail & mutates via cart_update / cart_remove) */
    const drawerEl = document.getElementById("lfMiniCartDrawer");
    const drawerBody = document.getElementById("lfMiniCartBody");
    const drawerFooter = document.getElementById("lfMiniCartFooter");
    const drawerSubtotal = document.getElementById("lfMiniCartSubtotal");
    let lastCartTrigger = null;

    function animateSubtotal(targetNum, currencyLabel) {
      if (!drawerSubtotal) return;
      const numeric = parseFloat(targetNum) || 0;
      if (prefersReducedMotion) {
        drawerSubtotal.textContent = `${numeric.toFixed(2)} ${currencyLabel}`;
        return;
      }
      const startVal = parseFloat(drawerSubtotal.dataset.val || "0") || 0;
      drawerSubtotal.dataset.val = String(numeric);
      const startTime = performance.now();
      const duration = 260;

      function tick(now) {
        const t = Math.min(1, (now - startTime) / duration);
        const cur = startVal + (numeric - startVal) * t;
        drawerSubtotal.textContent = `${cur.toFixed(2)} ${currencyLabel}`;
        if (t < 1) window.requestAnimationFrame(tick);
      }
      window.requestAnimationFrame(tick);
    }

    async function refreshMiniCart() {
      if (!drawerEl || !drawerBody) return;
      const cartUrl = drawerEl.getAttribute("data-cart-url");
      const currency = drawerEl.getAttribute("data-currency") || "EGP";
      try {
        const res = await fetch(cartUrl, { headers: { "X-Requested-With": "XMLHttpRequest" } });
        const html = await res.text();
        const doc = new DOMParser().parseFromString(html, "text/html");
        const src = doc.getElementById("lfCartDrawerSource");

        if (!src || !src.children.length) {
          drawerBody.innerHTML = `
            <div class="my-auto text-center py-5">
              <i class="bi bi-basket2 fs-1 lf-text-forest d-block mb-3"></i>
              <p class="fw-semibold lf-text-deep mb-3">${drawerEl.getAttribute("data-empty-title")}</p>
              <a href="${drawerEl.getAttribute("data-shop-url")}" class="btn lf-btn-primary px-4">${drawerEl.getAttribute("data-empty-cta")}</a>
            </div>
          `;
          if (drawerFooter) drawerFooter.classList.add("d-none");
          updateCartBadges(0);
          return;
        }

        const totalAttr = src.getAttribute("data-total") || "0";
        const countAttr = parseInt(src.getAttribute("data-count") || "0", 10);
        drawerBody.innerHTML = src.innerHTML;
        if (drawerFooter) drawerFooter.classList.remove("d-none");
        animateSubtotal(totalAttr, currency);
        updateCartBadges(countAttr);
        bindSteppers(drawerBody);
        bindMiniCartActions();
      } catch (err) {
        window.location.href = cartUrl;
      }
    }

    function bindMiniCartActions() {
      if (!drawerBody) return;
      drawerBody.querySelectorAll(".js-mini-cart-update").forEach((form) => {
        const input = form.querySelector(".js-qty-input");
        const submitUpdate = async () => {
          await fetch(form.action, { method: "POST", body: new FormData(form) });
          await refreshMiniCart();
        };
        if (input) input.addEventListener("change", submitUpdate);
        form.addEventListener("submit", (e) => {
          e.preventDefault();
          submitUpdate();
        });
      });

      drawerBody.querySelectorAll(".js-mini-cart-remove").forEach((form) => {
        form.addEventListener("submit", async (e) => {
          e.preventDefault();
          const row = form.closest(".lf-mini-cart-item");
          if (row && !prefersReducedMotion) {
            row.classList.add("is-removing");
            await new Promise((r) => window.setTimeout(r, 240));
          }
          await fetch(form.action, { method: "POST", body: new FormData(form) });
          await refreshMiniCart();
        });
      });
    }

    if (drawerEl && window.bootstrap) {
      const offcanvas = new window.bootstrap.Offcanvas(drawerEl);
      document.querySelectorAll("[data-lf-cart-trigger]").forEach((trigger) => {
        trigger.addEventListener("click", (event) => {
          event.preventDefault();
          lastCartTrigger = trigger;
          offcanvas.show();
          refreshMiniCart();
        });
      });

      drawerEl.addEventListener("hidden.bs.offcanvas", () => {
        if (lastCartTrigger && typeof lastCartTrigger.focus === "function") {
          lastCartTrigger.focus();
        }
      });
    }

    /* 7. Progressive Add-to-Cart + Checkmark Morph */
    document.querySelectorAll(".js-add-to-cart-form").forEach((form) => {
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const submitBtn = form.querySelector("button[type='submit']");
        const originalHtml = submitBtn ? submitBtn.innerHTML : "";
        if (submitBtn) submitBtn.disabled = true;

        try {
          const response = await fetch(form.action, {
            method: "POST",
            headers: { "X-Requested-With": "XMLHttpRequest" },
            body: new FormData(form),
          });
          const data = await response.json();
          if (typeof data.cart_count === "number") {
            updateCartBadges(data.cart_count);
          }
          if (response.ok && submitBtn) {
            submitBtn.innerHTML = '<i class="bi bi-check2"></i>';
            window.setTimeout(() => {
              submitBtn.innerHTML = originalHtml;
            }, 1100);
          }
          showToast(data.message || "Updated cart.", response.ok ? "success" : "danger");
        } catch (err) {
          form.submit();
        } finally {
          if (submitBtn) submitBtn.disabled = false;
        }
      });
    });

    /* 8. Shop Client-Side Quick Sort + Skeleton Shimmer Feedback */
    const shopGrid = document.getElementById("lfShopGrid");
    const sortSelect = document.getElementById("lfShopSort");
    if (shopGrid && sortSelect) {
      sortSelect.addEventListener("change", () => {
        const items = Array.from(shopGrid.children);
        const mode = sortSelect.value;
        items.sort((a, b) => {
          const pa = parseFloat(a.getAttribute("data-price") || "0");
          const pb = parseFloat(b.getAttribute("data-price") || "0");
          const na = a.getAttribute("data-name") || "";
          const nb = b.getAttribute("data-name") || "";
          if (mode === "price_asc") return pa - pb;
          if (mode === "price_desc") return pb - pa;
          if (mode === "name") return na.localeCompare(nb);
          return 0;
        });
        items.forEach((item) => shopGrid.appendChild(item));
      });
    }

    /* 9. Product Detail Gallery Hover Zoom Lens + Thumbnails */
    const galleryStage = document.getElementById("lfGalleryStage");
    const galleryMainImg = document.getElementById("lfGalleryMainImg");
    if (galleryStage && galleryMainImg) {
      galleryStage.addEventListener("pointermove", (e) => {
        if (prefersReducedMotion) return;
        const rect = galleryStage.getBoundingClientRect();
        const xPct = ((e.clientX - rect.left) / rect.width) * 100;
        const yPct = ((e.clientY - rect.top) / rect.height) * 100;
        galleryStage.style.setProperty("--zx", `${xPct}%`);
        galleryStage.style.setProperty("--zy", `${yPct}%`);
      });

      document.querySelectorAll(".lf-gallery-thumb").forEach((thumb) => {
        thumb.addEventListener("click", () => {
          const src = thumb.getAttribute("data-src");
          if (src) galleryMainImg.src = src;
          document.querySelectorAll(".lf-gallery-thumb").forEach((t) => t.classList.remove("is-active"));
          thumb.classList.add("is-active");
        });
      });
    }

    /* 10. Checkout Inline Validation + Loading Spinner */
    const checkoutForm = document.getElementById("lfCheckoutForm");
    if (checkoutForm) {
      const submitBtn = document.getElementById("lfCheckoutSubmit");
      checkoutForm.querySelectorAll("input, textarea").forEach((field) => {
        field.addEventListener("blur", () => {
          if (field.required) {
            const ok = field.value.trim().length > 0;
            field.classList.toggle("is-valid", ok);
            field.classList.toggle("is-invalid", !ok);
          }
        });
      });

      checkoutForm.addEventListener("submit", (e) => {
        let valid = true;
        checkoutForm.querySelectorAll("[required]").forEach((field) => {
          if (!field.value.trim()) {
            valid = false;
            field.classList.add("is-invalid", "is-invalid-shake");
            window.setTimeout(() => field.classList.remove("is-invalid-shake"), 360);
          }
        });
        if (!valid) {
          e.preventDefault();
          return;
        }
        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.querySelector(".js-btn-label")?.classList.add("d-none");
          submitBtn.querySelector(".js-btn-spinner")?.classList.remove("d-none");
        }
      });
    }

    /* 10.5 Generic Auth & Account Loading Forms */
    document.querySelectorAll(".js-loading-form").forEach((form) => {
      const submitBtn = form.querySelector(".js-submit-btn");
      form.addEventListener("submit", (e) => {
        let valid = true;
        form.querySelectorAll("[required]").forEach((field) => {
          const isMissing = field.type === "checkbox" ? !field.checked : !field.value.trim();
          if (isMissing) {
            valid = false;
            field.classList.add("is-invalid", "is-invalid-shake");
            window.setTimeout(() => field.classList.remove("is-invalid-shake"), 360);
          } else {
            field.classList.remove("is-invalid");
          }
        });
        if (!valid) {
          e.preventDefault();
          return;
        }
        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.querySelector(".js-btn-label")?.classList.add("d-none");
          submitBtn.querySelector(".js-btn-spinner")?.classList.remove("d-none");
        }
      });
    });

    /* 11. Order Confirmation Copyable Order Number */
    const copyBtn = document.getElementById("lfCopyOrderBtn");
    if (copyBtn) {
      copyBtn.addEventListener("click", async () => {
        const orderNum = copyBtn.getAttribute("data-order-number") || "";
        const okMsg = copyBtn.getAttribute("data-copied-msg") || "Copied!";
        try {
          await navigator.clipboard.writeText(orderNum);
          showToast(okMsg, "success");
        } catch (err) {
          showToast(orderNum, "success");
        }
      });
    }
  });
})();
