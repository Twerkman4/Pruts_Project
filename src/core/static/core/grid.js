// Input grid (SPEC 5.7): paste a block of cells from Excel, and move between cells with the keyboard like a sheet
// (arrow keys, Enter, Shift+Enter; Tab works as usual). Nothing is saved here: the user checks the
// values and clicks Save; the server checks every value again. Texts come from data attributes (language file).
// Step 33: help panel per row, filter "Show only open rows" (paste and arrow keys skip hidden rows), a warning
// before leaving with unsaved changes, and the cursor on the first row with an error after a failed Save.
(function () {
  "use strict";
  // The editable columns in screen order, by the first letter of their input names. Input grid: value, text, label,
  // source and reason (step 68). A page can give its own (data-columns), such as the scope 3 grid (step 34). One grid per page.
  var gridForm = document.querySelector("form[data-paste]");
  var COLUMNS = (gridForm && gridForm.dataset.columns ? gridForm.dataset.columns : "v,x,l,r,s").split(",");

  // Step 68: the explanation of a row sits in its help row (opened with ?), so a paste still fills it.
  // Step 72: a row with a number and a text has the text on its own line (tr.detail-line) right under it.
  function isAttached(tr) {
    return tr && (tr.classList.contains("help-row") || tr.classList.contains("detail-line"));
  }
  function ownerRow(tr) {
    while (isAttached(tr)) tr = tr.previousElementSibling;
    return tr;
  }
  function partsOf(row) {
    var parts = [row];
    for (var r = row.nextElementSibling; isAttached(r); r = r.nextElementSibling) parts.push(r);
    return parts;
  }

  function controlsOf(row) {
    var found = {};
    partsOf(row).forEach(function (part) {
      part.querySelectorAll("input[name], select[name]").forEach(function (el) {
        var kind = el.name.split("-")[0];
        if (COLUMNS.indexOf(kind) >= 0 && !el.disabled && !found[kind]) found[kind] = el;
      });
    });
    return found;
  }

  // The input rows of a table body that the user can see: help rows and rows hidden by the filter are skipped.
  function dataRows(tbody) {
    return Array.prototype.slice.call(tbody.querySelectorAll("tr[data-row]")).filter(function (r) {
      return !r.hidden && !r.hasAttribute("data-group-off");  // hidden by the filter or by a closed group
    });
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

  // Step 56: "None of these" puts an explicit 0 in every empty value cell of one question at one location, for a
  // question with several kinds (for example seven refrigerants). Nothing is saved until the user clicks Save.
  document.querySelectorAll("form[data-paste]").forEach(function (form) {
    form.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-none]");
      if (!button) return;
      var filled = 0;
      form.querySelectorAll('tr[data-none-group="' + button.dataset.none + '"]').forEach(function (row) {
        row.querySelectorAll('input[name^="v-"]').forEach(function (input) {  // a matrix line has several (step 69)
          if (!input.disabled && input.value.trim() === "") {
            input.value = "0";
            input.classList.add("pasted");
            filled++;
          }
        });
      });
      if (filled) {
        markDirty(form);
        show(form, form.dataset.noneDone, false);
      }
    });
  });

  document.querySelectorAll("form[data-paste]").forEach(function (form) {
    form.addEventListener("paste", function (event) {
      var start = event.target;
      if (!start.name) return;
      var text = (event.clipboardData || window.clipboardData).getData("text");
      if (text.indexOf("\t") < 0 && text.replace(/\r?\n$/, "").indexOf("\n") < 0) return; // one cell: normal paste
      if (start.closest("tr[data-mrow]")) { event.preventDefault(); pasteMatrix(form, start, text); return; }
      var row = ownerRow(start.closest("tr"));
      var tbody = row && row.parentElement;
      if (!tbody) return;
      event.preventDefault();
      var rows = dataRows(tbody);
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
      markDirty(form);
    });
  });

  // Step 69: a matrix (two axes) takes a rectangular paste, exactly as the block is laid out in Excel.
  function matrixGrid(start) {
    var table = start.closest("table[data-matrix]");
    return Array.prototype.slice.call(table.querySelectorAll("tr[data-mrow]")).map(function (r) {
      return Array.prototype.slice.call(r.querySelectorAll('input[name^="v-"]')).filter(function (el) { return !el.disabled; });
    });
  }

  function pasteMatrix(form, start, text) {
    var grid = matrixGrid(start);
    var r0 = -1, c0 = -1;
    grid.forEach(function (cells, r) { var c = cells.indexOf(start); if (c >= 0) { r0 = r; c0 = c; } });
    var skipped = false;
    parseClipboard(text).forEach(function (cells, i) {
      cells.forEach(function (cell, j) {
        var el = grid[r0 + i] && grid[r0 + i][c0 + j];
        if (!el) { if (cell.trim() !== "") skipped = true; return; }
        el.value = cell.trim();
        el.classList.add("pasted");
      });
    });
    var msg = form.dataset.pasteDone;
    if (skipped) msg += " " + form.dataset.pasteSkipped;
    show(form, msg, skipped);
    markDirty(form);
  }

  function moveMatrix(from, rowStep, colStep) {
    var grid = matrixGrid(from);
    for (var r = 0; r < grid.length; r++) {
      var c = grid[r].indexOf(from);
      if (c < 0) continue;
      var target = grid[r + rowStep] && grid[r + rowStep][c + colStep];
      if (!target) return false;
      target.focus();
      target.select();
      return true;
    }
    return false;
  }

  // Keyboard: Up/Down and Enter/Shift+Enter move to the same column in the row above or below. Left/Right move to the
  // previous or next field in the row when the cursor is at the start or end of the text. Enter never submits.
  function cells(row) {  // the fields the keyboard can reach: not the explanation while its help row is closed
    var c = controlsOf(row);
    return COLUMNS.map(function (k) { return c[k]; }).filter(function (el) { return el && el.offsetParent !== null; });
  }

  function move(from, rowStep, colStep) {
    if (from.name && from.name.indexOf("v-") === 0 && from.closest("tr[data-mrow]")) return moveMatrix(from, rowStep, colStep);
    var row = ownerRow(from.closest("tr"));  // the explanation (step 68) or the text line (step 72)
    var tbody = row && row.parentElement;
    if (!tbody) return false;
    var rows = dataRows(tbody);
    var kind = from.name.split("-")[0];
    var target = null;
    if (rowStep) {
      for (var i = rows.indexOf(row) + rowStep; i >= 0 && i < rows.length && !target; i += rowStep) {
        target = controlsOf(rows[i])[kind] || null;
        if (target && target.offsetParent === null) target = null;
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

  // Unsaved changes: warn before leaving, and block a file upload (it opens the page again) until the user saves.
  var dirty = false;
  function markDirty(form) {
    if (dirty) return;
    dirty = true;
    document.querySelectorAll("button[form^='ev-']").forEach(function (b) { b.disabled = true; });
    document.querySelectorAll("[data-evidence-file]").forEach(function (input) {
      input.disabled = true;
      input.closest("label").classList.add("disabled");
    });
    document.querySelectorAll(".evidence-dirty").forEach(function (el) { el.hidden = false; });
  }

  // Step 64: a file chosen in the evidence column of a row is sent at once (upload or replace).
  document.querySelectorAll("[data-evidence-file]").forEach(function (input) {
    input.addEventListener("change", function () {
      if (dirty || !input.files.length) { input.value = ""; return; }
      var target = document.getElementById(input.getAttribute("form"));
      if (target) target.submit();
    });
  });

  document.querySelectorAll("form[data-paste]").forEach(function (form) {
    form.addEventListener("input", function (event) { if (event.target.type !== "file") markDirty(form); });
    form.addEventListener("change", function (event) { if (event.target.name && event.target.type !== "file") markDirty(form); });
    form.addEventListener("submit", function () { dirty = false; });
    window.addEventListener("beforeunload", function (event) {
      if (!dirty) return undefined;
      event.preventDefault();
      event.returnValue = form.dataset.unsaved;  // most browsers show their own text
      return form.dataset.unsaved;
    });

    // Help panel per row. Step 75: it opens as a side panel on the right; one panel at a time.
    function toggleHelp(button, open) {
      var panel = document.getElementById(button.getAttribute("aria-controls"));
      if (!panel) return;
      var show = open === undefined ? panel.hidden : open;
      if (show) {
        form.querySelectorAll(".help-toggle[aria-expanded='true']").forEach(function (other) {
          if (other !== button) toggleHelp(other, false);
        });
      }
      panel.hidden = !show;
      button.setAttribute("aria-expanded", show ? "true" : "false");
      var row = button.closest("tr");
      if (row) row.classList.toggle("help-active", show);
      document.body.classList.toggle("help-open", !!form.querySelector(".help-toggle[aria-expanded='true']"));
    }
    form.querySelectorAll(".help-toggle").forEach(function (button) {
      button.addEventListener("click", function () { toggleHelp(button); });
    });
    form.querySelectorAll("[data-help-close]").forEach(function (close) {
      close.addEventListener("click", function () {
        var panel = close.closest(".help-row");
        var opener = panel && form.querySelector(".help-toggle[aria-controls='" + panel.id + "']");
        if (opener) { toggleHelp(opener, false); opener.focus(); }
      });
    });
    document.addEventListener("keydown", function (event) {
      if (event.key !== "Escape") return;
      form.querySelectorAll(".help-toggle[aria-expanded='true']").forEach(function (b) { toggleHelp(b, false); });
    });
    if (location.hash.indexOf("#help-") === 0) {  // back from adding a file: open that panel again
      var opener = form.querySelector(".help-toggle[aria-controls='" + location.hash.slice(1) + "']");
      if (opener) { toggleHelp(opener, true); opener.closest("tr").scrollIntoView({ block: "center" }); }
    }

    // Filter: only rows that are still open (no answer, evidence missing or an error).
    var filter = form.querySelector("input[data-only-open]");
    if (filter) {
      filter.addEventListener("change", function () {
        form.querySelectorAll("tr[data-row], tr[data-block]").forEach(function (row) {
          row.hidden = filter.checked && !row.hasAttribute("data-open");
          var next = row.nextElementSibling;
          if (next && next.classList.contains("detail-line")) next.hidden = row.hidden;  // step 72
          var button = row.querySelector(".help-toggle");
          if (row.hidden && button) toggleHelp(button, false);
        });
      });
    }

    // Step 65: tabs per location and accordion groups. Without this script every row is visible. A tab or group that
    // is hidden is skipped by paste and the arrow keys (they only use the visible rows of the active tab).
    var tabBar = form.querySelector("[data-tabs]");
    var bodies = Array.prototype.slice.call(form.querySelectorAll("tbody[data-tab]"));
    function showTab(id) {
      bodies.forEach(function (b) { b.hidden = bodies.length > 1 && tabBar ? b.dataset.tab !== id : false; });
      if (tabBar) tabBar.querySelectorAll("[data-tab-for]").forEach(function (b) {
        b.setAttribute("aria-selected", b.dataset.tabFor === id ? "true" : "false");
      });
    }
    function toggleGroup(button, open) {
      var header = button.closest("tr");
      var show = open === undefined ? button.getAttribute("aria-expanded") !== "true" : open;
      button.setAttribute("aria-expanded", show ? "true" : "false");
      for (var r = header.nextElementSibling; r && !r.hasAttribute("data-group-row"); r = r.nextElementSibling) {
        if (show) r.removeAttribute("data-group-off"); else r.setAttribute("data-group-off", "");
      }
    }
    form.querySelectorAll("[data-group-toggle]").forEach(function (button) {
      button.addEventListener("click", function () { toggleGroup(button); });
    });
    if (tabBar) {
      tabBar.hidden = false;
      tabBar.addEventListener("click", function (event) {
        var tab = event.target.closest("[data-tab-for]");
        if (tab) showTab(tab.dataset.tabFor);
      });
      var badTab = form.querySelector("tbody[data-tab] tr.error[data-row]");
      showTab(badTab ? badTab.closest("tbody").dataset.tab : bodies[0].dataset.tab);
    }
    // A group with nothing left to do starts closed, unless it holds an error or the user jumped to a row of it.
    form.querySelectorAll("[data-group-row]").forEach(function (header) {
      var rows = [], r;
      for (r = header.nextElementSibling; r && !r.hasAttribute("data-group-row"); r = r.nextElementSibling) {
        if (r.hasAttribute("data-row") || r.hasAttribute("data-block")) rows.push(r);
      }
      var needsWork = rows.some(function (x) { return x.hasAttribute("data-open") || x.classList.contains("error"); });
      var target = location.hash && rows.some(function (x) { return "#" + x.id === location.hash || ("#help-" + x.id.slice(4)) === location.hash; });
      if (!needsWork && !target) toggleGroup(header.querySelector("[data-group-toggle]"), false);
    });
    if (location.hash.indexOf("#row-") === 0 || location.hash.indexOf("#help-") === 0 || location.hash.indexOf("#group-") === 0) {
      var hit = document.getElementById(location.hash.slice(1));
      var body = hit && hit.closest("tbody[data-tab]");
      if (body && tabBar) showTab(body.dataset.tab);
    }

    // After a failed Save: put the cursor in the first row with an error.
    var wrong = form.querySelector("tr.error[data-row]");
    if (wrong) {
      var first = cells(wrong)[0];
      wrong.scrollIntoView({ block: "center" });
      if (first) first.focus();
    }
  });
})();
