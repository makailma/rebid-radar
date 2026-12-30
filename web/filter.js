// W14. Filters and orders the rows of the contract table on this page.
// It hides rows and moves rows. It changes no value. With scripts off the form stays hidden and every row shows.
(function () {
  var form = document.querySelector("form.filters");
  var body = document.querySelector("table.ledger tbody");
  if (!form || !body) return;
  var rows = Array.prototype.slice.call(body.querySelectorAll("tr[data-record]"));
  var shown = form.querySelector("[data-shown]");

  function number(tr, name) {
    var text = tr.getAttribute("data-" + name);
    return text === "" || text === null ? null : Number(text);
  }
  rows.forEach(function (tr, i) {
    var vendor = tr.querySelector('[data-q="vendor"]');
    tr.at = i;
    tr.under = tr.nextElementSibling && tr.nextElementSibling.className === "printed" ? tr.nextElementSibling : null;
    tr.text = tr.textContent.toLowerCase();
    tr.vendor = vendor ? vendor.textContent.toLowerCase() : "";
    tr.days = number(tr, "days");
    tr.amount = number(tr, "amount");
    tr.trades = " " + tr.getAttribute("data-trades") + " ";
  });

  function keeps(tr, f) {
    var words = f.q.toLowerCase().split(/\s+/).filter(Boolean);
    if (words.some(function (word) { return tr.text.indexOf(word) < 0; })) return false;
    if (f.end === "open" && !(tr.days !== null && tr.days >= 0)) return false;
    if (f.end === "passed" && !(tr.days !== null && tr.days < 0)) return false;
    if (f.end === "none" && tr.days !== null) return false;
    if (/^\d+$/.test(f.end) && !(tr.days !== null && tr.days >= 0 && tr.days <= Number(f.end))) return false;
    if (f.trade === "none" && tr.trades.trim() !== "") return false;
    if (f.trade && f.trade !== "none" && tr.trades.indexOf(" " + f.trade + " ") < 0) return false;
    if (f.agency && tr.getAttribute("data-agency") !== f.agency) return false;
    return true;
  }

  // Rows without the value an order needs go last. Equal rows keep the order of the page.
  var orders = {
    "": function (a, b) { return a.at - b.at; },
    end: function (a, b) {
      var rank = function (tr) { return tr.days === null ? 2 : tr.days < 0 ? 1 : 0; };
      if (rank(a) !== rank(b)) return rank(a) - rank(b);
      return (rank(a) === 0 ? a.days - b.days : rank(a) === 1 ? b.days - a.days : 0) || a.at - b.at;
    },
    amount: function (a, b) {
      if ((a.amount === null) !== (b.amount === null)) return a.amount === null ? 1 : -1;
      return (b.amount - a.amount) || a.at - b.at;
    },
    vendor: function (a, b) { return a.vendor.localeCompare(b.vendor) || a.at - b.at; }
  };

  function value(name) { return form.elements[name] ? form.elements[name].value : ""; }

  function apply() {
    var f = { q: value("q"), end: value("end"), trade: value("trade"), agency: value("agency") };
    var count = 0;
    rows.slice().sort(orders[value("order")] || orders[""]).forEach(function (tr) {
      tr.hidden = !keeps(tr, f);
      if (!tr.hidden) count += 1;
      body.appendChild(tr);
      if (tr.under) {  // the row as the file prints it stays under its row
        tr.under.hidden = tr.hidden;
        body.appendChild(tr.under);
      }
    });
    shown.textContent = count;
    var query = ["q", "end", "trade", "agency", "order"].filter(value).map(function (name) {
      return name + "=" + encodeURIComponent(value(name));
    }).join("&");
    history.replaceState(null, "", location.pathname + (query ? "?" + query : "") + location.hash);
  }

  // A link can carry a filter, such as ?end=90.
  new URLSearchParams(location.search).forEach(function (text, name) {
    if (form.elements[name]) form.elements[name].value = text;
  });
  form.addEventListener("input", apply);
  form.addEventListener("reset", function (event) {
    event.preventDefault();
    Array.prototype.forEach.call(form.elements, function (field) { if (field.name) field.value = ""; });
    apply();
  });
  form.addEventListener("submit", function (event) { event.preventDefault(); });
  form.hidden = false;
  apply();
})();
