// Paste a block of cells from Excel into the input grid (SPEC 5.7). Nothing is saved here: the user checks the
// values and clicks Save; the server checks every value again. Texts come from data attributes (language file).
(function () {
  "use strict";
  var COLUMNS = ["v", "x", "l", "r"]; // value, text, label, reason: the editable columns in screen order

  function controlsOf(row) {
    var found = {};
    row.querySelectorAll("input[name], select[name]").forEach(function (el) {
      var kind = el.name.split("-")[0];
      if (COLUMNS.indexOf(kind) >= 0 && !el.disabled) found[kind] = el;
    });
    return found;
  }

  function parseClipboard(text) {
    var lines = text.replace(/\r\n?/g, "\n").split("\n");
    if (lines.length && lines[lines.length - 1] === "") lines.pop(); // Excel ends the block with a line break
    return lines.map(function (line) { return line.split("\t"); });
  }

  function setSelect(select, value) {
    var wanted = value.trim().toLowerCase();
    for (var i = 0; i < select.options.length; i++) {
      var o = select.options[i];
      if (o.value.toLowerCase() === wanted || o.text.trim().toLowerCase() === wanted) {
        select.value = o.value;
        return true;
      }
    }
    return false;
  }

  function show(form, text, warn) {
    var box = form.querySelector(".paste-message");
    if (!box) return;
    box.textContent = text;
    box.className = "paste-message " + (warn ? "warn" : "info");
    box.hidden = false;
  }

  document.querySelectorAll("form[data-paste]").forEach(function (form) {
    form.addEventListener("paste", function (event) {
      var start = event.target;
      if (!start.name) return;
      var text = (event.clipboardData || window.clipboardData).getData("text");
      if (text.indexOf("\t") < 0 && text.replace(/\r?\n$/, "").indexOf("\n") < 0) return; // one cell: normal paste
      var row = start.closest("tr");
      var tbody = row && row.parentElement;
      if (!tbody) return;
      event.preventDefault();
      var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr"));
      var firstRow = rows.indexOf(row);
      var firstCol = COLUMNS.indexOf(start.name.split("-")[0]);
      var skipped = false, unknown = false;
      parseClipboard(text).forEach(function (cells, i) {
        var target = rows[firstRow + i];
        if (!target) { skipped = true; return; }
        var controls = controlsOf(target);
        cells.forEach(function (cell, j) {
          var el = controls[COLUMNS[firstCol + j]];
          if (!el) { if (cell.trim() !== "") skipped = true; return; }
          if (el.tagName === "SELECT") {
            if (cell.trim() === "") return;
            if (!setSelect(el, cell)) { unknown = true; el.classList.add("paste-unknown"); return; }
          } else {
            el.value = cell.trim();
          }
          el.classList.add("pasted");
        });
      });
      var msg = form.dataset.pasteDone;
      if (skipped) msg += " " + form.dataset.pasteSkipped;
      if (unknown) msg += " " + form.dataset.pasteUnknown;
      show(form, msg, skipped || unknown);
    });
  });
})();
