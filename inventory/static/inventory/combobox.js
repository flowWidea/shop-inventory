/* SmartStock searchable dropdown.
   Turns <select data-combobox> into a type-to-filter box. The real <select> stays in
   the page (hidden), so the form posts exactly what it did before and the server still
   validates it. Without JavaScript the plain dropdown keeps working. */
(function () {
  "use strict";

  var counter = 0;

  function normalise(text) {
    return String(text || "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").trim();
  }
  function escapeRegExp(text) { return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

  function enhance(select) {
    if (select.dataset.comboReady || select.multiple) return;
    select.dataset.comboReady = "1";

    var id = "ss-combo-" + (++counter);
    var wrap = document.createElement("div");
    wrap.className = "ss-combo";
    select.parentNode.insertBefore(wrap, select);
    wrap.appendChild(select);
    select.classList.add("ss-combo-native");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");

    var input = document.createElement("input");
    input.type = "text";
    input.className = "form-control ss-combo-input";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-haspopup", "listbox");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", id + "-list");
    input.placeholder = select.dataset.placeholder || "Search...";
    input.disabled = select.disabled;

    var label = select.id ? document.querySelector('label[for="' + select.id + '"]') : null;
    if (label) {
      if (!label.id) label.id = id + "-label";
      input.setAttribute("aria-labelledby", label.id);
    } else {
      input.setAttribute("aria-label", select.dataset.label || select.dataset.placeholder || "Choose an item");
    }

    var clear = document.createElement("button");
    clear.type = "button";
    clear.className = "ss-combo-clear";
    clear.setAttribute("aria-label", "Clear selection");
    clear.tabIndex = -1;
    clear.innerHTML = "&times;";
    clear.hidden = true;

    var caret = document.createElement("span");
    caret.className = "ss-combo-caret";
    caret.setAttribute("aria-hidden", "true");

    var list = document.createElement("ul");
    list.className = "ss-combo-list";
    list.id = id + "-list";
    list.setAttribute("role", "listbox");
    list.hidden = true;

    wrap.appendChild(input);
    wrap.appendChild(clear);
    wrap.appendChild(caret);
    wrap.appendChild(list);

    var emptyOption = null;
    var items = [];
    Array.prototype.forEach.call(select.options, function (opt) {
      if (opt.value === "") { emptyOption = opt; return; }
      items.push({
        value: opt.value,
        label: opt.text.trim(),
        code: opt.dataset.code || "",
        search: normalise(opt.text + " " + (opt.dataset.code || "")),
        option: opt
      });
    });

    var isOpen = false;
    var query = "";
    var shown = [];
    var active = -1;

    function selectedItem() {
      for (var i = 0; i < items.length; i++) if (items[i].value === select.value) return items[i];
      return null;
    }
    function syncFromSelect() {
      var item = selectedItem();
      input.value = item ? item.label : "";
      input.title = input.value;
      clear.hidden = !(item && emptyOption && !select.disabled);
      wrap.classList.toggle("has-value", !!item);
    }

    /* Items already picked in another row of the same group cannot be picked twice. */
    function takenElsewhere(value) {
      var group = select.dataset.uniqueGroup;
      if (!group || !select.form) return false;
      var peers = select.form.querySelectorAll('select[data-unique-group="' + group + '"]');
      for (var i = 0; i < peers.length; i++) {
        if (peers[i] !== select && peers[i].value === value) return true;
      }
      return false;
    }

    function matches(text) {
      var tokens = normalise(text).split(/\s+/).filter(Boolean);
      var out = [];
      items.forEach(function (item, index) {
        var ok = tokens.every(function (t) { return item.search.indexOf(t) !== -1; });
        if (!ok) return;
        var name = normalise(item.label);
        var rank = 3;
        if (tokens.length) {
          if (name.indexOf(tokens[0]) === 0) rank = 0;
          else if ((" " + name).indexOf(" " + tokens[0]) !== -1) rank = 1;
          else if (name.indexOf(tokens[0]) !== -1) rank = 2;
        }
        out.push({ item: item, rank: rank, index: index });
      });
      out.sort(function (a, b) { return a.rank - b.rank || a.index - b.index; });
      return out.map(function (m) { return m.item; });
    }

    function appendHighlighted(parent, text, tokens) {
      if (!tokens.length) { parent.appendChild(document.createTextNode(text)); return; }
      var pattern = new RegExp("(" + tokens.map(escapeRegExp).join("|") + ")", "gi");
      text.split(pattern).forEach(function (part, i) {
        if (!part) return;
        if (i % 2 === 1) {
          var mark = document.createElement("mark");
          mark.textContent = part;
          parent.appendChild(mark);
        } else {
          parent.appendChild(document.createTextNode(part));
        }
      });
    }

    function render() {
      shown = matches(query);
      list.textContent = "";
      var tokens = query.trim().split(/\s+/).filter(Boolean);
      shown.forEach(function (item, i) {
        var li = document.createElement("li");
        li.id = id + "-o" + i;
        li.setAttribute("role", "option");
        li.className = "ss-combo-option";
        var chosen = item.value === select.value;
        var taken = takenElsewhere(item.value);
        li.setAttribute("aria-selected", chosen ? "true" : "false");
        if (chosen) li.classList.add("is-selected");
        if (taken) { li.classList.add("is-disabled"); li.setAttribute("aria-disabled", "true"); }
        var name = document.createElement("span");
        name.className = "ss-combo-name";
        appendHighlighted(name, item.label, tokens);
        li.appendChild(name);
        var extra = taken ? "Already added" : item.code;
        if (extra) {
          var code = document.createElement("span");
          code.className = "ss-combo-code";
          code.textContent = extra;
          li.appendChild(code);
        }
        li._item = item;
        list.appendChild(li);
      });
      if (!shown.length) {
        var none = document.createElement("li");
        none.className = "ss-combo-empty";
        none.setAttribute("role", "presentation");
        none.textContent = "No matching items";
        list.appendChild(none);
      }
      setActive(firstAvailable(0, 1), false);
    }

    function available(i) {
      return i >= 0 && i < shown.length && !takenElsewhere(shown[i].value);
    }
    function firstAvailable(from, step) {
      for (var i = from; i >= 0 && i < shown.length; i += step) if (available(i)) return i;
      return -1;
    }
    function setActive(i, scroll) {
      var nodes = list.querySelectorAll(".ss-combo-option");
      if (active > -1 && nodes[active]) nodes[active].classList.remove("is-active");
      active = i;
      if (i > -1 && nodes[i]) {
        nodes[i].classList.add("is-active");
        input.setAttribute("aria-activedescendant", nodes[i].id);
        if (scroll !== false && nodes[i].scrollIntoView) nodes[i].scrollIntoView({ block: "nearest" });
      } else {
        input.removeAttribute("aria-activedescendant");
      }
    }

    function open(filterText) {
      if (input.disabled) return;
      query = filterText || "";
      render();
      if (!query) {
        var sel = selectedItem();
        var at = sel ? shown.indexOf(sel) : -1;
        if (at > -1 && available(at)) setActive(at, true);
      }
      list.hidden = false;
      isOpen = true;
      input.setAttribute("aria-expanded", "true");
      wrap.classList.add("is-open");
    }
    function close() {
      list.hidden = true;
      isOpen = false;
      active = -1;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      wrap.classList.remove("is-open");
    }

    function fire() {
      select.dispatchEvent(new Event("input", { bubbles: true }));
      select.dispatchEvent(new Event("change", { bubbles: true }));
    }
    function choose(item) {
      if (!item || takenElsewhere(item.value)) return false;
      var changed = select.value !== item.value;
      select.value = item.value;
      syncFromSelect();
      close();
      if (changed) fire();
      return true;
    }
    function clearSelection() {
      if (!emptyOption) return;
      var changed = select.value !== "";
      select.value = "";
      syncFromSelect();
      if (changed) fire();
    }

    /* On leaving the box: keep a typed name only if it is exactly one item, never guess. */
    function commitOrRevert() {
      var typed = input.value.trim();
      if (isOpen || typed !== (selectedItem() ? selectedItem().label : "")) {
        if (typed === "") {
          clearSelection();
        } else {
          var exact = items.filter(function (it) { return normalise(it.label) === normalise(typed) && !takenElsewhere(it.value); });
          if (exact.length === 1) choose(exact[0]);
        }
      }
      syncFromSelect();
    }

    input.addEventListener("input", function () { open(input.value); });
    input.addEventListener("focus", function () { input.select(); });
    input.addEventListener("click", function () { if (!isOpen) open(""); });
    input.addEventListener("blur", function () { commitOrRevert(); close(); });
    input.addEventListener("keydown", function (e) {
      var key = e.key;
      if (key === "ArrowDown" || key === "ArrowUp") {
        e.preventDefault();
        if (!isOpen) { open(""); return; }
        var step = key === "ArrowDown" ? 1 : -1;
        var next = firstAvailable(active === -1 ? (step === 1 ? 0 : shown.length - 1) : active + step, step);
        if (next > -1) setActive(next, true);
      } else if (key === "Enter") {
        e.preventDefault(); // never submit the form from here
        if (isOpen && active > -1) choose(shown[active]);
        else if (!isOpen) open("");
      } else if (key === "Escape") {
        if (isOpen) { e.preventDefault(); e.stopPropagation(); close(); syncFromSelect(); }
      } else if (key === "Tab") {
        if (isOpen) { commitOrRevert(); close(); }
      }
    });

    list.addEventListener("mousedown", function (e) { e.preventDefault(); }); // keep focus in the box
    list.addEventListener("click", function (e) {
      var li = e.target.closest(".ss-combo-option");
      if (li && li._item && !li.classList.contains("is-disabled")) {
        choose(li._item);
        input.focus();
      }
    });
    caret.addEventListener("mousedown", function (e) {
      e.preventDefault();
      if (document.activeElement !== input) input.focus();
      if (isOpen) close(); else open("");
    });
    clear.addEventListener("mousedown", function (e) {
      e.preventDefault();
      clearSelection();
      input.focus();
    });

    select.addEventListener("change", syncFromSelect);
    select.addEventListener("focus", function () { input.focus(); }); // labels and scripts that focus the select
    if (label) label.addEventListener("click", function () { input.focus(); });
    if (select.form) select.form.addEventListener("reset", function () { setTimeout(syncFromSelect, 0); });

    select.ssCombo = { input: input, wrap: wrap, sync: syncFromSelect };
    syncFromSelect();
  }

  function enhanceAll(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll("select[data-combobox]"), enhance);
  }
  window.SSCombo = { enhanceAll: enhanceAll };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { enhanceAll(); });
  else enhanceAll();
})();