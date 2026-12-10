// Input grid (SPEC 5.7): paste a block of cells from Excel, and move between cells with the keyboard like a sheet
// (arrow keys, Enter, Shift+Enter; Tab works as usual). Nothing is saved here: the user checks the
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

  // Keyboard: Up/Down and Enter/Shift+Enter move to the same column in the row above or below. Left/Right move to the
  // previous or next field in the row when the cursor is at the start or end of the text. Enter never submits.
  function cells(row) {
    var c = controlsOf(row);
    return COLUMNS.map(function (k) { return c[k]; }).filter(Boolean);
  }

  function move(from, rowStep, colStep) {
    var row = from.closest("tr");
    var tbody = row && row.parentElement;
    if (!tbody) return false;
    var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr"));
    var kind = from.name.split("-")[0];
    var target = null;
    if (rowStep) {
      for (var i = rows.indexOf(row) + rowStep; i >= 0 && i < rows.length && !target; i += rowStep) {
        target = controlsOf(rows[i])[kind] || null;
      }
    } else {
      var list = cells(row);
      target = list[list.indexOf(from) + colStep] || null;
    }
    if (!target) return false;
    target.focus();
    if (target.select && target.tagName === "INPUT") target.select();
    return true;
  }

  function atEdge(el, toEnd) {
    if (el.tagName !== "INPUT" || el.selectionStart === null) return true;
    if (el.selectionStart !== el.selectionEnd) return el.selectionStart === 0 && el.selectionEnd === el.value.length;
    return toEnd ? el.selectionEnd === el.value.length : el.selectionStart === 0;
  }

  document.querySelectorAll("form[data-paste]").forEach(function (form) {
    form.addEventListener("keydown", function (event) {
      var el = event.target;
      if (!el.name || COLUMNS.indexOf(el.name.split("-")[0]) < 0 || event.altKey || event.ctrlKey || event.metaKey) return;
      var done = false;
      if (event.key === "Enter") {
        event.preventDefault();  // Enter moves on; it never sends the form
        move(el, event.shiftKey ? -1 : 1, 0);
        return;
      }
      if (event.key === "ArrowDown") done = move(el, 1, 0);
      else if (event.key === "ArrowUp") done = move(el, -1, 0);
      else if (event.key === "ArrowRight" && atEdge(el, true)) done = move(el, 0, 1);
      else if (event.key === "ArrowLeft" && atEdge(el, false)) done = move(el, 0, -1);
      if (done || ((event.key === "ArrowDown" || event.key === "ArrowUp") && el.tagName === "SELECT")) event.preventDefault();
    });
  });
})();
