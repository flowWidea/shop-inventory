/* Lets a Django formset grow on the page: "Add another" copies a hidden template row,
   and the x on a row empties it (rows that were added are also hidden).
   The server reads whatever number of rows was sent and ignores blank ones. */
(function () {
  "use strict";

  function init(cfg) {
    var form = cfg.form;
    var list = form.querySelector(cfg.list);
    var template = form.querySelector(cfg.template);
    var button = form.querySelector(cfg.addButton);
    var total = form.querySelector('[name="' + cfg.prefix + '-TOTAL_FORMS"]');
    var max = cfg.max || 50;
    if (!list || !template || !button || !total) return;

    var note = document.createElement("div");
    note.className = "small text-muted mt-1";
    note.hidden = true;
    note.textContent = "You can have up to " + max + " rows. Record this one, then start another.";
    button.parentNode.insertBefore(note, button.nextSibling);

    function syncButton() {
      var full = Number(total.value) >= max;
      button.disabled = full;
      note.hidden = !full;
    }

    button.addEventListener("click", function () {
      var n = Number(total.value);
      if (n >= max) return;
      var holder = document.createElement("div");
      holder.innerHTML = template.innerHTML.split("__prefix__").join(String(n)).trim();
      var row = holder.firstElementChild;
      row.classList.add("line-added");
      list.appendChild(row);
      total.value = String(n + 1);
      if (window.SSCombo) window.SSCombo.enhanceAll(row);
      if (cfg.onChange) cfg.onChange();
      var field = row.querySelector(".ss-combo-input") || row.querySelector("select, input");
      if (field) field.focus();
      syncButton();
    });

    form.addEventListener("click", function (e) {
      var clearButton = e.target.closest("[data-clear-row]");
      if (!clearButton) return;
      var row = clearButton.closest(cfg.row);
      if (!row) return;
      row.querySelectorAll("select").forEach(function (s) {
        s.value = "";
        s.dispatchEvent(new Event("change", { bubbles: true }));
      });
      row.querySelectorAll("input").forEach(function (i) {
        if (i.type === "hidden") return;
        i.value = "";
        i.dispatchEvent(new Event("input", { bubbles: true }));
      });
      if (row.classList.contains("line-added")) row.classList.add("d-none");
      else { var first = row.querySelector(".ss-combo-input, select, input"); if (first) first.focus(); }
      if (cfg.onChange) cfg.onChange();
    });

    syncButton();
  }

  window.SSRows = { init: init };
})();