// Consolidation tree like OneStream (SPEC 5.1, step 45): expand and collapse a node to hide or show everything
// under it. Only the screen changes; nothing is saved.
(function () {
  "use strict";
  var table = document.querySelector("table[data-tree]");
  if (!table) return;
  var rows = Array.prototype.slice.call(table.querySelectorAll("tbody tr[data-key]"));

  function childrenOf(key) {
    return rows.filter(function (r) { return r.dataset.parent === key; });
  }

  function setHidden(key, hidden) {
    childrenOf(key).forEach(function (r) {
      r.hidden = hidden;
      var button = r.querySelector("[data-toggle]");
      // a collapsed child keeps its own children hidden when the parent opens again
      if (hidden || !button || button.getAttribute("aria-expanded") === "true") setHidden(r.dataset.key, hidden);
    });
  }

  function toggle(button, open) {
    button.setAttribute("aria-expanded", open ? "true" : "false");
    button.textContent = open ? "▾" : "▸";
    setHidden(button.dataset.toggle, !open);
  }

  table.addEventListener("click", function (event) {
    var button = event.target.closest("[data-toggle]");
    if (button) toggle(button, button.getAttribute("aria-expanded") !== "true");
  });
  document.querySelectorAll("[data-tree-all]").forEach(function (b) {
    b.addEventListener("click", function () {
      var open = b.dataset.treeAll === "open";
      table.querySelectorAll("[data-toggle]").forEach(function (button) {
        if (open || button.dataset.toggle !== "g") toggle(button, open);
      });
    });
  });
})();
