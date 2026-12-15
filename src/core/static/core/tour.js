// Spotlight tour (step 63). The steps come from the server (json_script "tour-data"): texts and URLs of the user's
// own pages. Each step lights up the first element with data-tour="<key>" on its page; when the page does not have
// it (for example no rows yet), the text shows in the middle of the screen. Skip and Finish post to the server,
// which stores and logs the outcome once. The tour changes nothing else.
(function () {
  var data = document.getElementById("tour-data");
  var done = document.getElementById("tour-done");
  if (!data || !done) { return; }
  var tour = JSON.parse(data.textContent);
  var steps = tour.steps;
  var step = steps[tour.current - 1];
  var here = window.location.pathname;
  if (step.url !== here) { window.location.href = step.url + "?tour=" + step.number; return; }

  function go(number) {
    var next = steps[number - 1];
    window.location.href = next.url + "?tour=" + next.number;
  }
  function finish(outcome) {
    done.querySelector("input[name=outcome]").value = outcome;
    done.submit();
  }
  function button(label, cls, handler) {
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    if (cls) { b.className = cls; }
    b.addEventListener("click", handler);
    return b;
  }

  var target = document.querySelector('[data-tour="' + step.key + '"]');
  var shade = document.createElement("div");
  shade.className = "tour-shade" + (target ? "" : " tour-shade-full");
  var box = document.createElement("div");
  box.className = "tour-pop" + (target ? "" : " tour-pop-center");
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-modal", "false");
  box.setAttribute("aria-label", done.dataset.dialog);
  var count = document.createElement("p");
  count.className = "tour-count";
  count.textContent = done.dataset.stepOf.replace("{number}", step.number).replace("{count}", steps.length);
  var dots = document.createElement("span");
  dots.className = "tour-dots";
  dots.setAttribute("aria-hidden", "true");
  steps.forEach(function (s) {
    var dot = document.createElement("span");
    if (s.number <= step.number) { dot.className = "on"; }
    dots.appendChild(dot);
  });
  count.appendChild(dots);
  var title = document.createElement("h2");
  title.textContent = step.title;
  var body = document.createElement("p");
  body.textContent = step.body;
  var actions = document.createElement("div");
  actions.className = "tour-actions";
  if (step.number > 1) { actions.appendChild(button(done.dataset.back, "secondary", function () { go(step.number - 1); })); }
  if (step.number < steps.length) {
    actions.appendChild(button(done.dataset.next, "", function () { go(step.number + 1); }));
    actions.appendChild(button(done.dataset.skip, "link", function () { finish("skipped"); }));
  } else {
    actions.appendChild(button(done.dataset.finish, "", function () { finish("finished"); }));
  }
  box.appendChild(count);
  box.appendChild(title);
  box.appendChild(body);
  box.appendChild(actions);
  document.body.appendChild(shade);
  document.body.appendChild(box);

  function place() {
    if (!target) { return; }
    var r = target.getBoundingClientRect();
    var pad = 6;
    shade.style.top = (r.top - pad) + "px";
    shade.style.left = (r.left - pad) + "px";
    shade.style.width = (r.width + 2 * pad) + "px";
    shade.style.height = (r.height + 2 * pad) + "px";
    var below = r.bottom + 14;
    var top = below + box.offsetHeight < window.innerHeight ? below : Math.max(12, r.top - box.offsetHeight - 14);
    var left = Math.min(Math.max(12, r.left), window.innerWidth - box.offsetWidth - 12);
    box.style.top = top + "px";
    box.style.left = left + "px";
  }
  if (target) {
    target.classList.add("tour-target");
    target.scrollIntoView({ block: "center" });
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, { passive: true });
  }
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { finish("skipped"); }
    if (event.key === "ArrowRight" && step.number < steps.length) { go(step.number + 1); }
    if (event.key === "ArrowLeft" && step.number > 1) { go(step.number - 1); }
  });
  var first = actions.querySelector("button:not(.secondary)");
  if (first) { first.focus(); }
})();
