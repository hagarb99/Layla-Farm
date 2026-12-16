/* ==========================================================================
   Layla Farm — SaaS Admin Dashboard Scripts (admin.js)
   ========================================================================== */

(function () {
  "use strict";

  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  document.addEventListener("DOMContentLoaded", () => {
    /* 1. Collapsible Sidebar Rail (persisted in localStorage) */
    const railToggle = document.getElementById("lfRailToggle");
    const body = document.body;
    if (railToggle) {
      if (localStorage.getItem("lf_admin_rail") === "1") {
        body.classList.add("is-rail");
      }
      railToggle.addEventListener("click", () => {
        body.classList.toggle("is-rail");
        localStorage.setItem("lf_admin_rail", body.classList.contains("is-rail") ? "1" : "0");
      });
    }

    /* 2. Bootstrap Tooltips on Rail Links */
    if (window.bootstrap) {
      document.querySelectorAll("[data-bs-toggle='tooltip']").forEach((el) => {
        new window.bootstrap.Tooltip(el);
      });
    }

    /* 3. Stat Count-Ups (prefers-reduced-motion safe) */
    document.querySelectorAll(".js-admin-counter").forEach((el) => {
      const target = parseInt(el.getAttribute("data-target") || "0", 10);
      if (prefersReducedMotion || target === 0) {
        el.textContent = String(target);
        return;
      }
      const start = performance.now();
      const duration = 550;
      function step(now) {
        const t = Math.min(1, (now - start) / duration);
        el.textContent = String(Math.round(target * t));
        if (t < 1) window.requestAnimationFrame(step);
      }
      window.requestAnimationFrame(step);
    });

    /* 4. Toast Auto-Dismiss */
    const toastStack = document.getElementById("lfToastStack");
    if (toastStack) {
      toastStack.querySelectorAll(".lf-toast").forEach((toast) => {
        const closeBtn = toast.querySelector(".btn-close");
        if (closeBtn) closeBtn.addEventListener("click", () => toast.remove());
        window.setTimeout(() => toast.remove(), 4200);
      });
    }

    /* 5. Reusable Confirmation Modal (Delete & User Toggle) */
    const deleteModal = document.getElementById("lfDeleteConfirmModal");
    if (deleteModal) {
      const form = document.getElementById("lfDeleteConfirmForm");
      const itemNameEl = document.getElementById("lfDeleteModalItemName");
      const titleEl = document.getElementById("lfDeleteModalTitle");
      const messageEl = document.getElementById("lfDeleteModalMessage");
      const hintEl = document.getElementById("lfDeleteModalHint");
      const submitBtn = document.getElementById("lfDeleteModalSubmitBtn");
      const submitLabel = document.getElementById("lfDeleteModalSubmitLabel");
      const submitIcon = document.getElementById("lfDeleteModalSubmitIcon");

      const defaults = {
        title: titleEl ? titleEl.textContent : "",
        message: messageEl ? messageEl.textContent : "",
        hint: hintEl ? hintEl.textContent : "",
        submitLabel: submitLabel ? submitLabel.textContent : "",
        submitClass: submitBtn ? submitBtn.className : "btn btn-danger",
        iconClass: submitIcon ? submitIcon.className : "bi bi-trash",
      };

      deleteModal.addEventListener("show.bs.modal", (event) => {
        const trigger = event.relatedTarget;
        if (!trigger) return;
        if (form) form.action = trigger.getAttribute("data-delete-url") || "";
        if (itemNameEl) itemNameEl.textContent = trigger.getAttribute("data-item-name") || "";
        if (titleEl) titleEl.textContent = trigger.getAttribute("data-delete-title") || defaults.title;
        if (messageEl) messageEl.textContent = trigger.getAttribute("data-delete-message") || defaults.message;
        if (hintEl) hintEl.textContent = trigger.getAttribute("data-delete-hint") || defaults.hint;
        if (submitLabel) submitLabel.textContent = trigger.getAttribute("data-confirm-label") || defaults.submitLabel;
        if (submitBtn) submitBtn.className = trigger.getAttribute("data-confirm-class") || defaults.submitClass;
        if (submitIcon) submitIcon.className = trigger.getAttribute("data-confirm-icon") || defaults.iconClass;
      });
    }

    /* 6. Image Dropzone Preview + Drag-Over Highlight */
    document.querySelectorAll(".js-dropzone").forEach((zone) => {
      const input = zone.querySelector("input[type='file']");
      const preview = zone.querySelector(".js-dropzone-preview");
      if (!input) return;

      const showPreview = (file) => {
        if (!file || !preview || !file.type.startsWith("image/")) return;
        const reader = new FileReader();
        reader.onload = (e) => {
          preview.src = e.target.result;
          preview.classList.remove("d-none");
        };
        reader.readAsDataURL(file);
      };

      input.addEventListener("change", () => {
        if (input.files && input.files[0]) showPreview(input.files[0]);
      });

      ["dragenter", "dragover"].forEach((evt) => {
        zone.addEventListener(evt, (e) => {
          e.preventDefault();
          zone.classList.add("is-dragover");
        });
      });

      ["dragleave", "drop"].forEach((evt) => {
        zone.addEventListener(evt, (e) => {
          e.preventDefault();
          zone.classList.remove("is-dragover");
        });
      });

      zone.addEventListener("drop", (e) => {
        const files = e.dataTransfer?.files;
        if (files && files.length) {
          input.files = files;
          input.dispatchEvent(new Event("change", { bubbles: true }));
        }
      });
    });

    /* 7. Sticky Dirty-Form Save Bar */
    document.querySelectorAll(".js-dirty-form").forEach((form) => {
      const bar = form.querySelector(".js-sticky-save-bar");
      if (!bar) return;
      const markDirty = () => bar.classList.add("is-visible");
      form.addEventListener("input", markDirty);
      form.addEventListener("change", markDirty);
    });
  });
})();
