// New-complaint form: AI suggestion (Art. 9.7) and category rules (Art. 9.2).
// Works without JavaScript too: the server enforces every rule.
(function () {
  "use strict";
  var form = document.getElementById("complaint-form");
  if (!form) return;
  var rules = JSON.parse(document.getElementById("category-rules").textContent || "{}");
  var title = form.querySelector("[name=title]");
  var description = form.querySelector("[name=description]");
  var category = form.querySelector("[name=category]");
  var priority = form.querySelector("[name=priority]");
  var confidential = form.querySelector("[name=is_confidential]");
  var anonymous = form.querySelector("[name=is_anonymous]");
  var otherWrap = document.getElementById("other-wrap");
  var box = document.getElementById("ai-suggestion");
  var csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  var timer = null;

  function applyCategoryRules() {
    var r = rules[category.value] || {};
    otherWrap.hidden = !r.sub;
    if (r.confidential) { confidential.checked = true; confidential.disabled = true; }
    else { confidential.disabled = false; }
    if (r.anonymous === false) { anonymous.checked = false; anonymous.disabled = true; }
    else { anonymous.disabled = false; }
  }

  function render(data) {
    box.textContent = "";
    if (!data || (!data.category_id && !data.priority)) { box.hidden = true; return; }
    var p = document.createElement("p");
    p.className = "mb-2";
    var parts = [];
    if (data.category_id) parts.push("Category: " + data.category + " (" + Math.round(data.confidence * 100) + "% sure)");
    if (data.priority) parts.push("Priority: " + data.priority.charAt(0) + data.priority.slice(1).toLowerCase());
    p.textContent = "Suggestion · " + parts.join(" · ");
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-sm btn-outline-secondary";
    btn.textContent = "Use suggestion";
    btn.setAttribute("data-testid", "ai-use-suggestion-btn");
    btn.addEventListener("click", function () {
      if (data.category_id) category.value = data.category_id;
      if (data.priority) priority.value = data.priority;
      applyCategoryRules();
      box.hidden = true;
    });
    box.appendChild(p);
    box.appendChild(btn);
    box.hidden = false;
  }

  function ask() {
    if ((title.value + description.value).trim().length < 15) return;
    fetch(form.dataset.suggestUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify({ title: title.value, description: description.value })
    }).then(function (r) { return r.ok ? r.json() : null; })
      .then(render)
      .catch(function () { box.hidden = true; });  // AI failure never blocks the form
  }

  function later() { clearTimeout(timer); timer = setTimeout(ask, 600); }
  title.addEventListener("input", later);
  description.addEventListener("input", later);
  category.addEventListener("change", applyCategoryRules);
  form.addEventListener("submit", function () {
    confidential.disabled = false;  // disabled fields are not posted
    var b = form.querySelector("[type=submit]");
    setTimeout(function () { b.disabled = true; }, 0);  // no double submit (Art. 8.3)
  });
  applyCategoryRules();
})();
