// Consolidation tree (step 53): drag an entity or a sub-consolidation onto the group or a sub-consolidation to move it.
// The move is a normal form post; the server checks it (same group, no unit under itself) and logs it.
// Without this script, "Move to" in each row does the same.
(function () {
  "use strict";
  var form = document.getElementById("drag-move");
  var table = document.querySelector("table.entity-tree");
  if (!form || !table) return;
  var dragged = null;

  table.addEventListener("dragstart", function (event) {
    var row = event.target.closest("tr[data-node]");
    if (!row) return;
    dragged = row.dataset.node;
    row.classList.add("dragging");
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", dragged);
  });
  table.addEventListener("dragend", function (event) {
    var row = event.target.closest("tr[data-node]");
    if (row) row.classList.remove("dragging");
    table.querySelectorAll(".drop-target").forEach(function (r) { r.classList.remove("drop-target"); });
    dragged = null;
  });
  table.addEventListener("dragover", function (event) {
    var row = event.target.closest("tr[data-drop]");
    if (!row || !dragged || row.dataset.drop === dragged) return;
    event.preventDefault();
    table.querySelectorAll(".drop-target").forEach(function (r) { if (r !== row) r.classList.remove("drop-target"); });
    row.classList.add("drop-target");
  });
  table.addEventListener("drop", function (event) {
    var row = event.target.closest("tr[data-drop]");
    if (!row || !dragged || row.dataset.drop === dragged) return;
    event.preventDefault();
    form.elements.node.value = dragged;
    form.elements.target.value = row.dataset.drop;
    form.submit();
  });
})();
