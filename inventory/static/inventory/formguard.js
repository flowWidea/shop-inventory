/* SmartStock form guard.
   Checks a form while the person types, shows a clear message under each wrong field,
   keeps the submit button disabled until everything is valid, and never lets the Enter key
   submit a form by accident. The server still validates everything again. */
(function () {
  "use strict";

  function isBlank(el) {
    return !el || (el.value.trim() === "" && !(el.validity && el.validity.badInput));
  }

  /* Reads a number field. state: "blank" | "bad" | "ok". */
  function number(el) {
    if (!el) return { state: "blank", value: null };
    if (el.validity && el.validity.badInput) return { state: "bad", value: null };
    var text = el.value.trim();
    if (text === "") return { state: "blank", value: null };
    var value = Number(text);
    if (!isFinite(value)) return { state: "bad", value: null };
    return { state: "ok", value: value };
  }
  function twoDecimals(v) { return Math.abs(Math.round(v * 100) - v * 100) < 1e-7; }

  /* Returns "" when fine, otherwise the message to show.
     opts: required, gt (must be greater than), min, max, label */
  function checkNumber(el, opts) {
    var n = number(el), label = opts.label || "a number";
    if (n.state === "blank") return opts.required ? "Enter " + label + "." : "";
    if (n.state === "bad") return "Enter a valid number.";
    if (opts.gt !== undefined && !(n.value > opts.gt)) return "Enter " + label + " greater than " + opts.gt + ".";
    if (opts.min !== undefined && n.value < opts.min) return "Enter " + label + " of " + opts.min + " or more.";
    if (opts.max !== undefined && n.value > opts.max) return "Enter " + label + " of " + opts.max + " or less.";
    if (!twoDecimals(n.value)) return "Use at most 2 decimal places.";
    if (Math.abs(n.value) >= 1e8) return "That number is too large.";
    return "";
  }

  function fieldOf(el) { return el && el.ssCombo ? el.ssCombo.input : el; }

  function attach(form, cfg) {
    if (!form) return null;
    var submit = cfg.submit || form.querySelector('button[type="submit"], button:not([type])');
    var summary = document.createElement("div");
    summary.className = "guard-summary small";
    summary.setAttribute("role", "status");
    summary.setAttribute("aria-live", "polite");
    if (submit && submit.parentNode) submit.parentNode.insertBefore(summary, submit.nextSibling);

    var touched = [];
    var messages = [];   // [{field, node}]
    var attempted = false;
    var errors = [];
    var sending = false;

    function isTouched(el) { return touched.indexOf(el) !== -1; }
    function touch(el) { if (el && !isTouched(el)) touched.push(el); }

    function clearMessages() {
      messages.forEach(function (m) {
        m.field.classList.remove("is-invalid");
        m.field.removeAttribute("aria-invalid");
        m.field.removeAttribute("aria-describedby");
        if (m.node.parentNode) m.node.parentNode.removeChild(m.node);
      });
      messages = [];
    }

    function run() {
      var ctx = {};
      var found = [];
      var rowsFound = 0;
      var rows = cfg.rows ? Array.prototype.slice.call(form.querySelectorAll(cfg.rows)) : [form];
      rows.forEach(function (row, index) {
        var result = cfg.validateRow(row, index, ctx) || { blank: false, errors: [] };
        if (result.blank) return;
        rowsFound++;
        result.errors.forEach(function (e) { found.push({ el: e.el, msg: e.msg, row: cfg.rows ? index + 1 : 0 }); });
      });
      if (cfg.validateForm) {
        cfg.validateForm(ctx).forEach(function (e) { found.push({ el: e.el, msg: e.msg, row: 0 }); });
      }
      if (cfg.requireRow && rowsFound === 0) found.push({ el: null, msg: cfg.emptyMessage || "Add at least one item to continue.", row: 0 });
      errors = found;

      clearMessages();
      var seen = [];
      found.forEach(function (e) {
        if (!e.el) return;
        var field = fieldOf(e.el);
        if (seen.indexOf(field) !== -1) return; // one message per field
        seen.push(field);
        if (!(attempted || isTouched(e.el) || isTouched(field))) return;
        var node = document.createElement("div");
        node.className = "guard-error text-danger small";
        node.id = "guard-" + Math.random().toString(36).slice(2, 9);
        node.textContent = e.msg;
        var anchor = e.el.closest(".ss-combo") || e.el;
        anchor.parentNode.insertBefore(node, anchor.nextSibling);
        field.classList.add("is-invalid");
        field.setAttribute("aria-invalid", "true");
        field.setAttribute("aria-describedby", node.id);
        messages.push({ field: field, node: node });
      });

      if (found.length) {
        var first = found[0];
        summary.textContent = (first.row ? "Row " + first.row + ": " : "") + first.msg +
          (found.length > 1 ? " (" + (found.length - 1) + " more to fix)" : "");
        summary.classList.add("text-danger");
      } else {
        summary.textContent = "";
      }
      if (submit) submit.disabled = found.length > 0 || sending;
    }

    function onEvent(e) {
      var t = e.target;
      if (!t || !form.contains(t)) return;
      if (e.type === "focusout" || e.type === "change" || e.type === "input") touch(t);
      run();
    }
    form.addEventListener("input", onEvent);
    form.addEventListener("change", onEvent);
    form.addEventListener("focusout", onEvent);

    /* Enter moves to the next field instead of submitting. */
    if (cfg.enterMovesNext !== false) {
      form.addEventListener("keydown", function (e) {
        if (e.key !== "Enter" || e.defaultPrevented) return;
        var t = e.target;
        if (!t || t.tagName !== "INPUT" || t.type === "submit" || t.type === "button" || t.type === "radio" || t.type === "checkbox") return;
        e.preventDefault();
        var all = Array.prototype.filter.call(
          form.querySelectorAll("input, select, textarea, button"),
          function (f) {
            return !f.disabled && f.type !== "hidden" && f.tabIndex !== -1 && f.offsetParent !== null;
          });
        var at = all.indexOf(t);
        if (at > -1 && all[at + 1]) all[at + 1].focus();
      });
    }

    form.addEventListener("submit", function (e) {
      run();
      if (errors.length || sending) {
        e.preventDefault();
        attempted = true;
        run();
        var bad = errors.filter(function (x) { return x.el; })[0];
        if (bad) fieldOf(bad.el).focus();
        return;
      }
      sending = true;           // stop a double click from sending twice
      if (submit) submit.disabled = true;
    });

    window.addEventListener("pageshow", function () { sending = false; run(); }); // back button
    run();
    return { run: run };
  }

  window.SSGuard = { attach: attach, number: number, checkNumber: checkNumber, isBlank: isBlank };
})();