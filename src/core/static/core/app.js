/* Small helpers for every page (step 51). The pages also work without this script.
   - data-autosubmit: a choice that applies at once (period, number format), so no separate Apply button.
   - details.menu: the menus in the top bar close on Escape and on a click outside.
   - form[data-warn-unsaved]: the browser asks before the user leaves the page with changes that are not saved. */
(function () {
  "use strict";

  document.addEventListener("change", function (event) {
    var input = event.target;
    if (input.matches && input.matches("[data-autosubmit]") && input.form) {
      input.form.submit();
    }
  });

  function closeMenus(except) {
    document.querySelectorAll("details.menu[open]").forEach(function (menu) {
      if (menu !== except) { menu.removeAttribute("open"); }
    });
  }
  document.addEventListener("click", function (event) {
    closeMenus(event.target.closest ? event.target.closest("details.menu") : null);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      var open = document.querySelector("details.menu[open]");
      closeMenus(null);
      if (open) { open.querySelector("summary").focus(); }
    }
  });

  // IRO form: "actual or potential" and "positive or negative" only apply to an impact. The server checks this too.
  document.querySelectorAll("form.iro-add").forEach(function (form) {
    var type = form.elements.iro_type;
    var dependent = [form.elements.actuality, form.elements.effect];
    if (!type) { return; }
    function update() {
      var isImpact = type.value === "impact";
      dependent.forEach(function (select) {
        if (!select) { return; }
        select.disabled = !isImpact;
        if (!isImpact) { select.value = ""; }
      });
    }
    type.addEventListener("change", update);
    update();
  });

  var dirty = false;
  document.querySelectorAll("form[data-warn-unsaved]").forEach(function (form) {
    form.addEventListener("input", function () { dirty = true; });
    form.addEventListener("change", function () { dirty = true; });
    form.addEventListener("submit", function () { dirty = false; });
  });
  window.addEventListener("beforeunload", function (event) {
    if (dirty) { event.preventDefault(); event.returnValue = ""; }
  });

  // Collapsible sidebar (step 54): the choice is kept in this browser.
  var collapse = document.querySelector("[data-nav-collapse]");
  if (collapse) {
    var setCollapsed = function (on) {
      document.body.classList.toggle("nav-collapsed", on);
      var label = on ? collapse.dataset.labelExpand : collapse.dataset.labelCollapse;
      collapse.setAttribute("aria-label", label);
    };
    try { setCollapsed(localStorage.getItem("navCollapsed") === "1"); } catch (e) { /* storage not available */ }
    collapse.addEventListener("click", function () {
      var on = !document.body.classList.contains("nav-collapsed");
      setCollapsed(on);
      try { localStorage.setItem("navCollapsed", on ? "1" : "0"); } catch (e) { /* ignore */ }
    });
  }
})();
