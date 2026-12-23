// What the page does in the browser (design 12.1, third version). Every page works without this
// file: links and forms then load whole pages. With it, a project opens in a window over the list,
// the windows of the bottom of the page open in place, each (i) explains its term on hover or on a
// tap, the last search stays until it is cleared, and the first page of a visit shows the name of
// the tool for a moment.
(function () {
  "use strict";
  var HOVER = window.matchMedia("(hover: hover) and (pointer: fine)");
  var FAILED = "The comparison with your idea could not be generated just now. " +
    "Everything else on this page is complete.";

  function $(id) { return document.getElementById(id); }
  function store(kind) { try { return window[kind]; } catch (error) { return null; } }

  // ---------------------------------------------------------------- the first screen of a visit
  function endSplash() {
    var root = document.documentElement;
    if (!root.classList.contains("hm-splash")) return;
    root.classList.remove("hm-splash");
    var session = store("sessionStorage");
    if (session) session.setItem("hm-seen", "1");
  }
  if (document.documentElement.classList.contains("hm-splash")) {
    window.setTimeout(endSplash, 1450);
    ["keydown", "pointerdown", "wheel", "touchstart"].forEach(function (name) {
      window.addEventListener(name, endSplash, { once: true, passive: true });
    });
  }

  // ---------------------------------------------------------------- the switch of the theme
  // The choice is kept in this browser; "auto" follows the computer, also when the computer
  // changes. The script in the head of the page applies it before the page is drawn.
  var DARK = window.matchMedia("(prefers-color-scheme: dark)");
  function chosenTheme() {
    var local = store("localStorage");
    var chosen = local && local.getItem("hm-theme");
    return chosen === "light" || chosen === "dark" ? chosen : "auto";
  }
  function applyTheme(choice) {
    var root = document.documentElement;
    var theme = (choice === "auto" ? DARK.matches : choice === "dark") ? "dark" : "light";
    document.querySelectorAll("input[name=hm-theme]").forEach(function (input) {
      input.checked = input.value === choice;
    });
    if (root.getAttribute("data-bs-theme") === theme) return;
    root.setAttribute("data-bs-theme", theme);
    if (!window.Chart) return;
    document.querySelectorAll("canvas[data-chart]").forEach(function (canvas) {
      var chart = window.Chart.getChart(canvas); // Chart.js 4.5.1: the chart drawn on this canvas
      if (chart) chart.destroy();
      delete canvas.dataset.drawn;
    });
    drawCharts(document); // the colours of the charts come from the theme
  }
  document.addEventListener("change", function (event) {
    if (!event.target.matches("input[name=hm-theme]")) return;
    var choice = event.target.value;
    try {
      if (choice === "auto") window.localStorage.removeItem("hm-theme");
      else window.localStorage.setItem("hm-theme", choice);
    } catch (error) { /* the browser keeps nothing: the choice holds for this page only */ }
    applyTheme(choice);
  });
  DARK.addEventListener("change", function () { if (chosenTheme() === "auto") applyTheme("auto"); });

  // ---------------------------------------------------------------- the last search is kept
  function remember(address) {
    var local = store("localStorage");
    if (!local) return;
    var url = new URL(address, window.location.origin);
    if (url.pathname !== "/") return;
    url.searchParams.delete("open");
    var query = url.searchParams.toString();
    if (query) local.setItem("hm-last", query); else local.removeItem("hm-last");
  }
  document.addEventListener("htmx:pushedIntoHistory", function (event) { remember(event.detail.path); });
  document.addEventListener("htmx:replacedInHistory", function (event) { remember(event.detail.path); });

  // ---------------------------------------------------------------- the box of the idea
  function box() { return $("idea"); }
  function showCount() {
    var idea = box(), out = $("idea-count");
    if (!idea || !out) return;
    var limit = Number(out.getAttribute("data-limit")) || idea.maxLength;
    var used = idea.value.length;
    out.textContent = used.toLocaleString("en") + " of " + limit.toLocaleString("en") + " characters";
    out.classList.toggle("near", used > limit * 0.9);
    var empty = !idea.value.trim();
    var ai = $("ai-button");
    if (ai) ai.disabled = empty;
    var examples = document.querySelector(".try");
    if (examples) examples.hidden = !empty;
  }
  document.addEventListener("input", function (event) {
    if (event.target === box()) showCount();
  });
  document.addEventListener("keydown", function (event) {
    var idea = box();
    // Enter shows the quick results at once; Shift and Enter makes a new line.
    if (event.target === idea && event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      if (idea.form && idea.form.requestSubmit) idea.form.requestSubmit();
    }
  });
  // "Clear the search": htmx loads the empty page; the browser forgets the last search first.
  document.addEventListener("click", function (event) {
    if (!event.target.closest("[data-clear-search]")) return;
    var local = store("localStorage");
    if (local) local.removeItem("hm-last");
  }, true);

  // "Check your GitHub link here", under the results: the box of the check takes the cursor.
  document.addEventListener("click", function (event) {
    if (!event.target.closest("[data-focus-check]")) return;
    var box = $("check-repo");
    if (!box) return;
    event.preventDefault();
    box.scrollIntoView({ block: "center" });
    box.focus({ preventScroll: true });
  });

  // ---------------------------------------------------------------- the check of a submission
  document.addEventListener("change", function (event) {
    if (event.target.id !== "check-event") return;
    var search = $("check-event-search");
    if (search && search.value) { // a choice ends the search: the whole list comes back
      search.value = "";
      searchHackathons(search);
    }
    showCampuses(event.target.value);
    var other = event.target.value === "other";
    var days = document.querySelector("[data-check-days]");
    if (!days) return;
    days.hidden = !other;
    days.querySelectorAll("input").forEach(function (input) { input.required = other; });
  });

  // The campuses of a hackathon held on many campuses (design 12.1, S3, 21 December 2026): their
  // list shows only while that hackathon is chosen, and a hidden list sends nothing.
  function showCampuses(chosen) {
    document.querySelectorAll("[data-check-campus]").forEach(function (box) {
      var shown = box.getAttribute("data-check-campus") === chosen;
      var list = box.querySelector("select");
      box.hidden = !shown;
      list.disabled = !shown;
      if (!shown) list.value = "";
    });
  }
  if ($("check-event")) showCampuses($("check-event").value);

  // The campus whose name holds all the words of the search box, in the list of this hackathon.
  function campusOf(value, words) {
    var box = document.querySelector('[data-check-campus="' + value + '"]');
    if (!box || !words.length) return null;
    var found = null;
    box.querySelectorAll("option").forEach(function (option) {
      var name = option.textContent.toLowerCase();
      if (!found && option.value && words.every(function (word) { return name.indexOf(word) !== -1; })) found = option;
    });
    return found;
  }

  // The box above the list of hackathons (design 12.1, S3): it keeps the hackathons whose name
  // holds its words and opens the list to show them; Enter picks the first, Escape empties the
  // box, and the down arrow goes into the list. "Find it in Jevadu's register", "None" and "Other
  // hackathon" always stay (1 November 2026; the first since 6 November).
  function searchHackathons(box) {
    var list = $("check-event");
    if (!list) return [];
    var words = box.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    var kept = [];
    list.querySelectorAll("option").forEach(function (option) {
      if (option.value === "" || option.value === "none" || option.value === "other") return;
      // a hackathon held on many campuses is found by the name of a campus too
      var name = (option.textContent + " " + (option.getAttribute("data-campuses") || "")).toLowerCase();
      var keep = words.every(function (word) { return name.indexOf(word) !== -1; });
      option.hidden = !keep;
      if (keep) kept.push(option);
    });
    var years = 0; // each year's heading takes a line of the list too
    list.querySelectorAll("optgroup").forEach(function (group) {
      group.hidden = !group.querySelector("option:not([hidden])");
      if (!group.hidden) years += 1;
    });
    if (words.length) list.size = Math.max(2, Math.min(10, kept.length + years + 2));
    else list.removeAttribute("size");
    return kept;
  }
  document.addEventListener("input", function (event) {
    if (event.target.id === "check-event-search") searchHackathons(event.target);
  });
  document.addEventListener("keydown", function (event) {
    if (event.target.id !== "check-event-search") return;
    var list = $("check-event");
    if (event.key === "Enter") {
      event.preventDefault(); // the box picks a hackathon; it does not send the check
      var words = event.target.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      var first = searchHackathons(event.target)[0];
      if (first && list) {
        list.value = first.value;
        list.dispatchEvent(new Event("change", { bubbles: true }));
        var campus = campusOf(first.value, words); // "fss" picks the challenge, then FSS
        if (campus) campus.parentNode.value = campus.value;
      }
    } else if (event.key === "Escape" && event.target.value) {
      event.preventDefault();
      event.target.value = "";
      searchHackathons(event.target);
    } else if (event.key === "ArrowDown" && list && list.size > 1) {
      event.preventDefault();
      list.focus();
    }
  });

  // ---------------------------------------------------------------- the charts
  // Each canvas carries its numbers; Chart.js draws them as horizontal bars, all the projects
  // and those with a Hedera prize. The same numbers stand in a list for screen readers.
  // Chart.js gives the labels of a horizontal chart at most half of its width; a longer label
  // is cut at the left edge (seen on 18 October 2026), so it breaks into lines here.
  // A label in lines of 22 characters at most. It breaks at spaces, and a long name with none,
  // such as a package name, after a "/" or a "-".
  function lines(label) {
    var words = [], out = [], line = "";
    String(label).split(" ").forEach(function (word) {
      if (word.length <= 22) words.push(word);
      else words.push.apply(words, word.match(/[^\/-]+[\/-]?|[\/-]/g));
    });
    words.forEach(function (word) {
      var joined = line + (line && !/[\/-]$/.test(line) ? " " : "") + word;
      if (line && joined.length > 22) { out.push(line); line = word; }
      else line = joined;
    });
    if (line) out.push(line);
    return out.length > 1 ? out : out[0];
  }
  function drawCharts(root) {
    if (!window.Chart) return;
    var style = window.getComputedStyle(document.body);
    var theme = window.getComputedStyle(document.documentElement);
    var all = theme.getPropertyValue("--hm-chart-all").trim() || "#007654";
    var won = theme.getPropertyValue("--hm-chart-won").trim() || "#a15c00";
    window.Chart.defaults.color = style.color;
    window.Chart.defaults.font.family = style.fontFamily;
    (root || document).querySelectorAll("canvas[data-chart]").forEach(function (canvas) {
      // A chart on a hidden tab has no size yet: it is drawn when its tab is shown.
      if (canvas.dataset.drawn || canvas.closest("[hidden]")) return;
      canvas.dataset.drawn = "1";
      var numbers = JSON.parse(canvas.getAttribute("data-chart"));
      var colours = { all: all, won: won };
      // A comparison gives its own series of shares; the other charts give two counts.
      var series = numbers.series || [
        { label: "Projects", data: numbers.all, color: "all" },
        { label: "With a Hedera prize", data: numbers.won, color: "won" }
      ];
      var unit = numbers.unit || "";
      new window.Chart(canvas, {
        type: "bar",
        data: {
          labels: numbers.labels,
          datasets: series.map(function (one) {
            // a chart of few rows is 140 pixels high (_parts.html): its bars stay bars
            return { label: one.label, data: one.data, backgroundColor: colours[one.color] || all, borderRadius: 3, barPercentage: 0.9, maxBarThickness: 20 };
          })
        },
        options: {
          indexAxis: "y", responsive: true, maintainAspectRatio: false, animation: false,
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 12 } },
            tooltip: { callbacks: { label: function (item) { return item.dataset.label + ": " + item.formattedValue + unit; } } }
          },
          scales: {
            x: unit ? { beginAtZero: true, max: 100, ticks: { callback: function (value) { return value + unit; } } }
                    : { beginAtZero: true, ticks: { precision: 0 } },
            y: { ticks: { autoSkip: false, callback: function (value) { return lines(this.getLabelForValue(value)); } } }
          }
        }
      });
    });
  }

  // ---------------------------------------------------------------- the tabs of the insights
  // Without this file the four parts show one under the other. With it, one part shows at a
  // time, the arrow keys move between the tabs, and the tab chosen stays for the visit.
  function showTab(tabs, key, focus) {
    var shown = null;
    tabs.querySelectorAll("[role=tab]").forEach(function (tab) {
      var on = tab.getAttribute("data-tab") === key;
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.classList.toggle("active", on);
      tab.tabIndex = on ? 0 : -1;
      if (on && focus) tab.focus();
      var panel = $(tab.getAttribute("aria-controls"));
      if (panel) panel.hidden = !on;
      if (on) shown = panel;
    });
    if (shown) drawCharts(shown);
    var session = store("sessionStorage");
    if (session) session.setItem("hm-tab", key);
  }
  function setUpTabs(root) {
    (root || document).querySelectorAll("[data-tabs]").forEach(function (tabs) {
      if (tabs.dataset.ready) return;
      tabs.dataset.ready = "1";
      var list = tabs.querySelector("[role=tablist]");
      if (list) list.hidden = false;
      var keys = Array.prototype.map.call(tabs.querySelectorAll("[role=tab]"), function (tab) {
        return tab.getAttribute("data-tab");
      });
      var session = store("sessionStorage");
      var kept = session && session.getItem("hm-tab");
      showTab(tabs, keys.indexOf(kept) >= 0 ? kept : keys[0], false);
    });
  }
  document.addEventListener("click", function (event) {
    var tab = event.target.closest("[data-tabs] [role=tab]");
    if (tab) showTab(tab.closest("[data-tabs]"), tab.getAttribute("data-tab"), false);
  });
  document.addEventListener("keydown", function (event) {
    var tab = event.target.closest && event.target.closest("[data-tabs] [role=tab]");
    if (!tab) return;
    var all = Array.prototype.slice.call(tab.closest("[role=tablist]").querySelectorAll("[role=tab]"));
    var at = all.indexOf(tab), next = null;
    if (event.key === "ArrowRight") next = all[(at + 1) % all.length];
    else if (event.key === "ArrowLeft") next = all[(at + all.length - 1) % all.length];
    else if (event.key === "Home") next = all[0];
    else if (event.key === "End") next = all[all.length - 1];
    if (!next) return;
    event.preventDefault();
    showTab(tab.closest("[data-tabs]"), next.getAttribute("data-tab"), true);
  });

  // ---------------------------------------------------------------- the (i) and its text
  // A number of the table of the Hedera services opens what it holds in the same way (design
  // 7.5, 3 November 2026); its note stays in its card, where the shared texts move.
  var home = null; // where the texts live when no window is open
  var OPENER = ".info, .hm-count";
  var openTimer = 0, closeTimer = 0, current = null;
  function place(tip, button) {
    var rect = button.getBoundingClientRect();
    tip.style.left = "0px"; tip.style.top = "0px";
    var width = tip.offsetWidth, height = tip.offsetHeight;
    var left = Math.min(Math.max(8, rect.left + rect.width / 2 - width / 2), window.innerWidth - width - 8);
    var below = rect.bottom + 8, above = rect.top - height - 8;
    // Below when it fits, else above when it fits. A text taller than both stands whole on the
    // screen, over its (i) if need be, and scrolls inside itself: it is never taller than the
    // screen (style.css). Before, it ran off the bottom (24 October 2026).
    var top = below + height <= window.innerHeight - 8 ? below : above >= 8 ? above :
      Math.max(8, window.innerHeight - height - 8);
    tip.style.left = Math.round(left) + "px";
    tip.style.top = Math.round(top) + "px";
  }
  function showTip(button) {
    var tip = $(button.getAttribute("data-tip"));
    if (!tip || !tip.showPopover) return;
    home = home || document.querySelector(".tips");
    var host = button.closest("dialog[open]") || home;
    if (!tip.hasAttribute("data-stay") && tip.parentElement !== host) {
      if (tip.matches(":popover-open")) tip.hidePopover();
      host.appendChild(tip);
    }
    current = { tip: tip, button: button };
    if (!tip.matches(":popover-open")) tip.showPopover();
    place(tip, button);
  }
  function hideTip() {
    if (current && current.tip.matches(":popover-open")) current.tip.hidePopover();
    current = null;
  }
  document.addEventListener("click", function (event) {
    var button = event.target.closest(OPENER);
    if (!button) return;
    event.preventDefault();
    window.clearTimeout(openTimer);
    if (current && current.button === button && current.tip.matches(":popover-open")) hideTip();
    else showTip(button);
  });
  document.addEventListener("pointerover", function (event) {
    if (!HOVER.matches) return;
    var button = event.target.closest(OPENER);
    if (button) {
      window.clearTimeout(closeTimer);
      window.clearTimeout(openTimer);
      openTimer = window.setTimeout(function () { showTip(button); }, 160);
    } else if (event.target.closest(".tip")) {
      window.clearTimeout(closeTimer);
    }
  });
  document.addEventListener("pointerout", function (event) {
    if (!HOVER.matches) return;
    var from = event.target.closest(OPENER + ", .tip");
    if (!from) return;
    var to = event.relatedTarget && event.relatedTarget.closest
      ? event.relatedTarget.closest(OPENER + ", .tip") : null;
    if (to) return; // from the (i) to its text, or back: it stays, so it can be read (WCAG 1.4.13)
    window.clearTimeout(openTimer);
    window.clearTimeout(closeTimer);
    closeTimer = window.setTimeout(hideTip, 260);
  });
  window.addEventListener("resize", hideTip);

  // ---------------------------------------------------------------- where the page says a word
  // A word of the page in the ledger story is a button (design 7.5): it marks each place where the
  // page's texts on the card say it, and brings the next one into view at each press, as a search
  // of the page would.
  // ------------------------------------------------------------- the days of the ledger
  // A square of the strip of days (design 7.5) names its day and its number in the line under
  // the strip, when the pointer rests on it or when it has the focus of the keyboard.
  function stripNote(event) {
    var square = event.target.closest && event.target.closest("[data-strip] a[data-note]");
    if (!square) return;
    var note = square.closest("[data-strip]").querySelector(".hm-strip-note");
    if (note) note.textContent = square.getAttribute("data-note");
  }
  document.addEventListener("mouseover", stripNote);
  document.addEventListener("focusin", stripNote);

  // The days widen (design 12.1, S2, 28 October 2026): Ctrl and the mouse wheel over the strip
  // (a pinch of a touchpad comes as the same) widen or narrow them around the pointer, and the
  // buttons + and - around the middle of what is in view. Only the places and the widths of the
  // shapes stretch, with the width of the drawing, so its words keep their size; the days scroll
  // sideways. Wide enough, a short date stands under every few days.
  var WHEEL_NOTCH = 50; // a step of the wheel this big or more is a notch of a mouse wheel
  var NOTCH_STEP = 1.5; // how much one notch widens the days
  var TICK_ROOM = 56; // pixels between two dates under the days
  var TICK_HALF = 22; // pixels from the middle of a date to its end
  var TICK_STEPS = [1, 2, 7, 14, 28]; // every day, every second day, every week...

  // The dates under the days, for what is in view: none at the first width, else every few days,
  // whole, and clear of "the event". A time cut out of the strip has no date (28 October 2026).
  function stripTicks(scroller) {
    var svg = scroller.querySelector(".hm-strip-svg");
    var group = svg && svg.querySelector(".hm-strip-ticks");
    if (!group) return;
    var zoom = Number(svg.getAttribute("data-zoom") || 1);
    var width = Number(svg.getAttribute("data-width"));
    var unit = scroller.clientWidth / width; // pixels of one unit of the drawing
    var day = Number(svg.getAttribute("data-step")) * zoom * unit; // pixels of one day
    var every = TICK_STEPS[TICK_STEPS.length - 1];
    for (var n = 0; n < TICK_STEPS.length; n++) {
      if (TICK_STEPS[n] * day >= TICK_ROOM) { every = TICK_STEPS[n]; break; }
    }
    var wide = zoom > 1;
    group.setAttribute("display", wide ? "inline" : "none");
    svg.querySelectorAll(".hm-strip-end").forEach(function (end) {
      end.setAttribute("display", wide ? "none" : "inline");
    });
    if (!wide) return;
    var label = svg.querySelector(".hm-strip-event-mark");
    var box = label ? label.getBBox() : null;
    var half = TICK_HALF / unit; // drawing units
    var from = scroller.scrollLeft / unit + half;
    var to = (scroller.scrollLeft + scroller.clientWidth) / unit - half;
    group.querySelectorAll("text").forEach(function (tick, number) {
      var x = Number(tick.getAttribute("data-x")) * zoom;
      var clear = !box || Math.abs(x - (box.x + box.width / 2)) > box.width / 2 + 2 * half;
      var whole = x >= from && x <= to;
      tick.setAttribute("display", number % every === 0 && clear && whole ? "inline" : "none");
    });
  }

  var ticking = null;
  document.addEventListener("scroll", function (event) { // scroll does not bubble: caught early
    var scroller = event.target;
    if (!scroller.classList || !scroller.classList.contains("hm-strip-scroll") || ticking) return;
    ticking = window.requestAnimationFrame(function () { ticking = null; stripTicks(scroller); });
  }, true);

  function widenStrip(figure, factor, at) {
    var scroller = figure && figure.querySelector(".hm-strip-scroll");
    var svg = scroller && scroller.querySelector(".hm-strip-svg");
    if (!svg) return false;
    var before = Number(svg.getAttribute("data-zoom") || 1);
    var most = Number(svg.getAttribute("data-most")) || 1;
    var zoom = Math.min(most, Math.max(1, before * factor));
    if (Math.abs(zoom - before) < 0.001) return false;
    if (at === undefined) at = scroller.clientWidth / 2;
    var share = (scroller.scrollLeft + at) / scroller.scrollWidth; // the place under `at` stays
    var width = Number(svg.getAttribute("data-width"));
    svg.setAttribute("data-zoom", String(zoom));
    svg.setAttribute("viewBox", "0 0 " + width * zoom + " " + svg.getAttribute("data-height"));
    svg.style.width = zoom * 100 + "%";
    svg.querySelectorAll("[data-x]").forEach(function (shape) {
      shape.setAttribute("x", Number(shape.getAttribute("data-x")) * zoom);
      var wide = shape.getAttribute("data-w");
      if (wide === null) return;
      var day = shape.classList.contains("hm-strip-day"); // a day keeps its gap of one unit
      shape.setAttribute("width", day ? Math.max((Number(wide) + 1) * zoom - 1, 1.5)
        : Number(wide) * zoom);
    });
    svg.querySelectorAll(".hm-strip-base").forEach(function (line) {
      line.setAttribute("x2", width * zoom);
    });
    scroller.scrollLeft = share * scroller.scrollWidth - at;
    stripTicks(scroller);
    figure.querySelector('[data-zoom="out"]').disabled = zoom <= 1;
    figure.querySelector('[data-zoom="in"]').disabled = zoom >= most;
    return true;
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-strip] .hm-strip-zoom");
    if (button) widenStrip(button.closest("[data-strip]"),
                           button.getAttribute("data-zoom") === "in" ? 2 : 0.5);
  });
  document.addEventListener("wheel", function (event) {
    if (!event.ctrlKey) return;
    var frame = event.target.closest && event.target.closest("[data-strip] .hm-strip-frame");
    if (!frame) return;
    event.preventDefault(); // over the strip, the wheel with Ctrl widens its days, not the page
    var scroller = frame.querySelector(".hm-strip-scroll");
    var delta = event.deltaY * (event.deltaMode === 1 ? 33 : (event.deltaMode === 2 ? 400 : 1));
    // A notch of a mouse wheel moves by about 100; a pinch of a touchpad sends many small steps,
    // and the days follow the fingers: Chrome sends a pinch of a scale s as -100 ln(s) in all.
    var factor = Math.abs(delta) >= WHEEL_NOTCH ? (delta < 0 ? NOTCH_STEP : 1 / NOTCH_STEP)
      : Math.exp(-delta / 100);
    var box = scroller.getBoundingClientRect();
    var at = Math.min(Math.max(event.clientX - box.left, 0), scroller.clientWidth);
    widenStrip(frame.closest("[data-strip]"), factor, at);
  }, { passive: false });

  var LESS_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)");
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-said-word]");
    var shown = button ? null : event.target.closest("mark.hm-said.is-shown");
    if (shown) { // a marked place in the text: the word that marked it goes on to the next place
      var home = shown.closest(".project");
      button = home ? home.querySelector("[data-said-word][data-at]") : null;
    }
    var card = button ? button.closest(".project") : null;
    if (!card) return;
    var word = button.getAttribute("data-said-word");
    var marks = Array.prototype.filter.call(card.querySelectorAll("mark.hm-said"), function (mark) {
      return mark.getAttribute("data-word") === word;
    });
    card.querySelectorAll("mark.hm-said.is-shown").forEach(function (mark) {
      mark.classList.remove("is-shown", "is-current");
      mark.removeAttribute("title");
    });
    card.querySelectorAll("[data-said-word][data-at]").forEach(function (other) {
      if (other !== button) other.removeAttribute("data-at");
    });
    if (!marks.length) return;
    var at = button.getAttribute("data-at");
    var next = at === null ? 0 : (Number(at) + 1) % marks.length;
    button.setAttribute("data-at", String(next));
    marks.forEach(function (mark) {
      mark.classList.add("is-shown");
      if (marks.length > 1) mark.title = "Next place";
    });
    marks[next].classList.add("is-current");
    var box = marks[next].closest("details"); // the lines of a README, shown when asked for
    if (box) box.open = true;
    marks[next].scrollIntoView({ block: "center", behavior: LESS_MOTION.matches ? "auto" : "smooth" });
    var status = card.querySelector(".hm-said-status");
    var story = button.closest("[data-said-in]");
    var where = story ? story.getAttribute("data-said-in") : "on the page";
    if (status) {
      status.textContent = "“" + marks[next].textContent + "” " + where + ": place " +
        (next + 1) + " of " + marks.length + "." +
        (marks.length > 1 ? " Press the word again, or a marked place, for the next one." : "");
    }
  });

  // ---------------------------------------------------------------- the graph of a list
  // A dot of the graph (design 8.6, S7) shows its project while the pointer rests on it, with the
  // line to its closest project, and opens its card on a click, through the link of the same
  // project in the lists under the graph. The click keeps the line and both dots lit after the card
  // is closed, until a click on an empty place. The name of a group opens the card of the project
  // it is named after. The words of a project are put in as text only.
  function graphDot(node) { return node && node.closest ? node.closest(".hm-dot") : null; }
  function graphName(node) { return node && node.closest ? node.closest("[data-graph-centre]") : null; }
  function graphOf(node) { return node.closest("[data-graph]"); }
  function dotOf(graph, id) { return graph.querySelector('.hm-dot[data-graph-id="' + id + '"]'); }
  function listLink(id) { return document.querySelector('[data-graph-link="' + id + '"]'); }
  function darkGraph(graph) { // what the pointer showed goes; the kept dot stays (keepDot)
    graph.querySelectorAll(".is-lit").forEach(function (one) { one.classList.remove("is-lit"); });
    var hover = graph.querySelector(".hm-graph-hover");
    if (hover) hover.setAttribute("visibility", "hidden");
    var tip = graph.querySelector(".hm-graph-tip");
    if (tip) tip.hidden = true;
  }
  function strongLines(graph, dot) {
    return graph.querySelectorAll('.hm-graph-lines line[data-ends~="' + dot.getAttribute("data-graph-id") + '"]');
  }
  // `line` joins the dot to its closest project; returns that project's dot, or null.
  function joinNearest(graph, dot, line) {
    var near = dot.getAttribute("data-near"), other = near ? dotOf(graph, near) : null;
    if (!other || !line) return null;
    var from = dot.querySelector(".hm-mark"), to = other.querySelector(".hm-mark");
    line.setAttribute("x1", from.getAttribute("cx"));
    line.setAttribute("y1", from.getAttribute("cy"));
    line.setAttribute("x2", to.getAttribute("cx"));
    line.setAttribute("y2", to.getAttribute("cy"));
    line.setAttribute("visibility", "visible");
    return other;
  }
  function lightGraph(graph, dot) {
    dot.classList.add("is-lit");
    strongLines(graph, dot).forEach(function (line) { line.classList.add("is-lit"); });
    var other = joinNearest(graph, dot, graph.querySelector(".hm-graph-hover"));
    if (other) other.classList.add("is-lit");
  }
  // The dot that a click kept has a line of its own: it stays lit, with its closest project,
  // while the pointer shows other dots, until a click on an empty place (24 October 2026: the
  // pointer took it away, and the dot had to be found again).
  function keepDot(graph, dot) {
    graph.querySelectorAll(".is-kept, .is-kept-near").forEach(function (one) {
      one.classList.remove("is-kept", "is-kept-near");
    });
    var kept = graph.querySelector(".hm-graph-kept");
    if (kept) kept.setAttribute("visibility", "hidden");
    if (!dot) { graph.removeAttribute("data-kept"); return; }
    graph.setAttribute("data-kept", dot.getAttribute("data-graph-id"));
    graph.hmKeptAt = clickOrder(graph);
    dot.classList.add("is-kept");
    strongLines(graph, dot).forEach(function (line) { line.classList.add("is-kept"); });
    var other = joinNearest(graph, dot, kept);
    if (other) other.classList.add("is-kept-near");
  }
  // A right click keeps a dot lit with its closest project and their line, for as many dots as
  // one likes, kept in the order of the clicks; a right click on it again lets it go (30 October
  // 2026). Each click on an empty place lets go of the latest pair, kept by a click or by a right
  // click, one at each click (30 October 2026, evening: it let them all go at once).
  function clickOrder(graph) {
    graph.hmClicks = (graph.hmClicks || 0) + 1;
    return graph.hmClicks;
  }
  function pinnedOf(graph) {
    return (graph.getAttribute("data-pinned") || "").split(" ").filter(Boolean);
  }
  function drawPins(graph) {
    graph.querySelectorAll(".is-pinned, .is-pinned-near").forEach(function (one) {
      one.classList.remove("is-pinned", "is-pinned-near");
    });
    var lines = graph.querySelector(".hm-graph-pins");
    if (lines) lines.replaceChildren();
    pinnedOf(graph).forEach(function (id) {
      var dot = dotOf(graph, id);
      if (!dot) return;
      dot.classList.add("is-pinned");
      strongLines(graph, dot).forEach(function (line) { line.classList.add("is-pinned"); });
      var line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      if (lines) lines.appendChild(line);
      var other = joinNearest(graph, dot, line);
      if (other) other.classList.add("is-pinned-near");
    });
  }
  function pin(graph, ids) {
    if (ids.length) graph.setAttribute("data-pinned", ids.join(" "));
    else graph.removeAttribute("data-pinned");
    drawPins(graph);
  }
  document.addEventListener("contextmenu", function (event) {
    var dot = graphDot(event.target);
    if (!dot) return;
    event.preventDefault(); // the menu of the browser has nothing to do on a dot
    var graph = graphOf(dot), id = dot.getAttribute("data-graph-id"), ids = pinnedOf(graph);
    if (ids.indexOf(id) >= 0) {
      pin(graph, ids.filter(function (one) { return one !== id; }));
      return;
    }
    graph.hmPinnedAt = graph.hmPinnedAt || {};
    graph.hmPinnedAt[id] = clickOrder(graph);
    pin(graph, ids.concat([id]));
  });
  function letGoOfTheLatest(graph) {
    var ids = pinnedOf(graph), last = ids[ids.length - 1];
    var pinnedAt = last ? (graph.hmPinnedAt || {})[last] || 0 : -1;
    var keptAt = graph.getAttribute("data-kept") ? graph.hmKeptAt || 0 : -1;
    if (keptAt < 0 && pinnedAt < 0) return;
    if (keptAt >= pinnedAt) keepDot(graph, null);
    else pin(graph, ids.slice(0, -1));
  }
  function showGraphTip(graph, dot) {
    var tip = graph.querySelector(".hm-graph-tip");
    if (!tip) return;
    tip.textContent = "";
    function line(text, kind, label) { // a label stands out from its value
      if (!text) return;
      var one = document.createElement("p");
      if (kind) one.className = kind;
      if (label) {
        var title = document.createElement("span");
        title.className = "hm-tip-label";
        title.textContent = label + " ";
        one.appendChild(title);
      }
      one.appendChild(document.createTextNode(text));
      tip.appendChild(one);
    }
    var rank = dot.getAttribute("data-rank"), near = dot.getAttribute("data-near");
    var other = near ? dotOf(graph, near) : null;
    line(dot.getAttribute("data-name"), "hm-tip-name");
    line((rank ? "Number " + rank + " in the list · " : "") + dot.getAttribute("data-event"), "hm-tip-small");
    line(dot.getAttribute("data-line"));
    line(dot.getAttribute("data-proof"), "hm-tip-small", "Proof:");
    line(dot.getAttribute("data-prize"), "hm-tip-small", "Won:");
    line(dot.getAttribute("data-group"), "hm-tip-small", "Group:");
    if (other) { // a project at the edge of its group can be closest to one of another group
      var apart = other.getAttribute("data-group") !== dot.getAttribute("data-group");
      line(other.getAttribute("data-name") + (apart ? ", in the group " + other.getAttribute("data-group") : ""),
        "hm-tip-small", "Closest in meaning:");
    }
    tip.hidden = false;
    var box = graph.getBoundingClientRect(), mark = dot.querySelector(".hm-mark").getBoundingClientRect();
    var x = mark.left + mark.width / 2 - box.left, y = mark.top + mark.height / 2 - box.top;
    var width = tip.offsetWidth, height = tip.offsetHeight;
    var left = x + width + 16 < box.width ? x + 14 : x - width - 14;
    var top = y + height + 16 < box.height ? y + 14 : y - height - 14;
    tip.style.left = Math.round(Math.max(4, left)) + "px";
    tip.style.top = Math.round(Math.max(4, top)) + "px";
  }
  document.addEventListener("pointerover", function (event) {
    if (dragging && dragging.moved) return;
    var dot = graphDot(event.target);
    var link = dot ? null : event.target.closest && event.target.closest("[data-graph-link]");
    if (link) dot = document.querySelector('.hm-dot[data-graph-id="' + link.getAttribute("data-graph-link") + '"]');
    if (!dot) return;
    var graph = graphOf(dot);
    darkGraph(graph);
    lightGraph(graph, dot);
    if (!link && HOVER.matches) showGraphTip(graph, dot);
  });
  document.addEventListener("pointerout", function (event) {
    var from = graphDot(event.target) || (event.target.closest && event.target.closest("[data-graph-link]"));
    if (!from || (event.relatedTarget && from.contains(event.relatedTarget))) return;
    document.querySelectorAll("[data-graph]").forEach(darkGraph);
  });
  document.addEventListener("focusin", function (event) { // a project of the lists, by keyboard
    var link = event.target.closest && event.target.closest("[data-graph-link]");
    var dot = link && document.querySelector('.hm-dot[data-graph-id="' + link.getAttribute("data-graph-link") + '"]');
    if (!dot) return;
    darkGraph(graphOf(dot));
    lightGraph(graphOf(dot), dot);
  });
  document.addEventListener("focusout", function (event) {
    if (event.target.closest && event.target.closest("[data-graph-link]")) {
      document.querySelectorAll("[data-graph]").forEach(darkGraph);
    }
  });
  document.addEventListener("click", function (event) {
    var dot = graphDot(event.target), name = dot ? null : graphName(event.target);
    var id = dot ? dot.getAttribute("data-graph-id") : name ? name.getAttribute("data-graph-centre") : null;
    if (!id || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey) return;
    var link = listLink(id);
    if (!link || !window.htmx) return; // the address of the dot then loads the whole page
    event.preventDefault();
    var graph = graphOf(dot || name);
    keepDot(graph, dot || dotOf(graph, id));
    // The picture is hidden from screen readers: the focus does not stay in it, so the window of
    // the card gives it back to the page, not to the dot.
    if (document.activeElement && graph.contains(document.activeElement)) document.activeElement.blur();
    window.htmx.trigger(link, "click");
  });
  document.addEventListener("click", function (event) { // a project of the lists keeps its dot too
    var link = event.target.closest && event.target.closest("[data-graph-link]");
    var dot = link && document.querySelector('.hm-dot[data-graph-id="' + link.getAttribute("data-graph-link") + '"]');
    if (dot && event.isTrusted) keepDot(graphOf(dot), dot);
  });
  document.addEventListener("click", function (event) { // an empty place lets go of the latest
    var svg = event.target.closest && event.target.closest(".hm-graph-svg");
    if (!svg) return;
    if (svg.hmDragged) { svg.hmDragged = false; return; } // the click that ends a drag
    if (!graphDot(event.target) && !graphName(event.target)) letGoOfTheLatest(graphOf(svg));
  });

  // Ctrl and the wheel, or the pinch of a touchpad, which the browser sends the same way, zoom the
  // graph around the pointer, up to 8 times; a drag, or two fingers on a touchpad, move the zoomed
  // graph, and three buttons zoom in, out and back. The dots, the lines and the names keep their
  // size on the screen (style.css divides them by --hm-zoom), so dots that touch come apart
  // (design 8.6).
  var ZOOM_MOST = 8, dragging = null;
  function zoomOf(svg) {
    if (!svg.hmZoom) {
      var box = svg.getAttribute("viewBox").split(/[\s,]+/).map(Number);
      svg.hmZoom = { base: box, x: box[0], y: box[1], k: 1 };
    }
    return svg.hmZoom;
  }
  function drawZoom(svg) {
    var zoom = zoomOf(svg), base = zoom.base;
    var width = base[2] / zoom.k, height = base[3] / zoom.k;
    zoom.x = Math.min(Math.max(zoom.x, base[0]), base[0] + base[2] - width);
    zoom.y = Math.min(Math.max(zoom.y, base[1]), base[1] + base[3] - height);
    svg.setAttribute("viewBox", [zoom.x, zoom.y, width, height].join(" "));
    svg.style.setProperty("--hm-zoom", String(zoom.k));
    svg.classList.toggle("is-zoomed", zoom.k > 1);
    svg.querySelectorAll("circle[data-r]").forEach(function (circle) {
      circle.setAttribute("r", String(Number(circle.getAttribute("data-r")) / zoom.k));
    });
    // A crown keeps its size, and its place just above its dot (31 October 2026).
    svg.querySelectorAll("[data-crown]").forEach(function (crown) {
      var x = Number(crown.getAttribute("data-cx")), y = Number(crown.getAttribute("data-cy"));
      var r = Number(crown.getAttribute("data-cr"));
      crown.setAttribute("transform", "translate(" + x + " " + (y - (r + 4) / zoom.k) +
        ") scale(" + (1 / zoom.k) + ")");
    });
    var graph = graphOf(svg), tip = graph.querySelector(".hm-graph-tip");
    if (tip) tip.hidden = true;
    graph.querySelectorAll("[data-zoom]").forEach(function (button) {
      var way = button.getAttribute("data-zoom");
      button.disabled = way === "in" ? zoom.k >= ZOOM_MOST : zoom.k <= 1;
    });
  }
  function zoomAt(svg, clientX, clientY, factor) {
    var zoom = zoomOf(svg), base = zoom.base;
    var k = Math.min(ZOOM_MOST, Math.max(1, zoom.k * factor));
    var matrix = svg.getScreenCTM();
    if (k === zoom.k || !matrix) return;
    // The point under the pointer stays under it.
    var point = new DOMPoint(clientX, clientY).matrixTransform(matrix.inverse());
    var fx = (point.x - zoom.x) / (base[2] / zoom.k), fy = (point.y - zoom.y) / (base[3] / zoom.k);
    zoom.k = k;
    zoom.x = point.x - fx * base[2] / k;
    zoom.y = point.y - fy * base[3] / k;
    drawZoom(svg);
  }
  document.addEventListener("wheel", function (event) {
    var svg = event.target.closest && event.target.closest(".hm-graph-svg");
    if (!svg) return;
    var unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 400 : 1;
    if (event.ctrlKey || event.metaKey) {
      event.preventDefault(); // the graph zooms, not the page
      zoomAt(svg, event.clientX, event.clientY, Math.exp(-event.deltaY * unit * 0.0025));
      return;
    }
    // Two fingers on a touchpad send the wheel: they move a zoomed graph (24 October 2026: they
    // scrolled the page). At the edge of the graph nothing moves, and the page scrolls again.
    var zoom = zoomOf(svg), matrix = svg.getScreenCTM();
    if (zoom.k <= 1 || !matrix) return;
    var before = [zoom.x, zoom.y];
    zoom.x += event.deltaX * unit / matrix.a;
    zoom.y += event.deltaY * unit / matrix.d;
    drawZoom(svg); // keeps the view inside the graph
    if (zoom.x !== before[0] || zoom.y !== before[1]) event.preventDefault();
  }, { passive: false });
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-zoom]");
    var graph = button && graphOf(button), svg = graph && graph.querySelector(".hm-graph-svg");
    if (!svg) return;
    var way = button.getAttribute("data-zoom");
    if (way === "reset") { zoomOf(svg).k = 1; drawZoom(svg); return; }
    var rect = svg.getBoundingClientRect();
    zoomAt(svg, rect.left + rect.width / 2, rect.top + rect.height / 2, way === "in" ? 1.6 : 1 / 1.6);
  });
  document.addEventListener("pointerdown", function (event) {
    var svg = event.target.closest && event.target.closest(".hm-graph-svg");
    if (!svg || event.button !== 0 || graphDot(event.target) || graphName(event.target)) return;
    var zoom = zoomOf(svg);
    dragging = { svg: svg, id: event.pointerId, x: event.clientX, y: event.clientY,
      from: [zoom.x, zoom.y], moved: false };
  });
  document.addEventListener("pointermove", function (event) {
    if (!dragging || event.pointerId !== dragging.id) return;
    var svg = dragging.svg, zoom = zoomOf(svg), matrix = svg.getScreenCTM();
    var dx = event.clientX - dragging.x, dy = event.clientY - dragging.y;
    if (zoom.k <= 1 || !matrix || (!dragging.moved && Math.abs(dx) + Math.abs(dy) < 4)) return;
    if (!dragging.moved) {
      dragging.moved = true;
      svg.setPointerCapture(event.pointerId);
      svg.classList.add("is-dragged");
      darkGraph(graphOf(svg));
    }
    zoom.x = dragging.from[0] - dx / matrix.a; // from the pixels of the screen to the graph's units
    zoom.y = dragging.from[1] - dy / matrix.d;
    drawZoom(svg);
  });
  function endDrag(event) {
    if (!dragging || event.pointerId !== dragging.id) return;
    var ended = dragging;
    dragging = null;
    ended.svg.classList.remove("is-dragged");
    if (ended.moved) ended.svg.hmDragged = true;
  }
  document.addEventListener("pointerup", endDrag);
  document.addEventListener("pointercancel", endDrag);
  function setUpGraphs(root) { // the buttons need this script, so they are hidden without it
    (root || document).querySelectorAll(".hm-graph-tools[hidden]").forEach(function (tools) {
      tools.hidden = false;
    });
  }

  // ---------------------------------------------------------------- long lists
  // A long list shows its first 10 lines, with "Show 10 more" and "Show all" under it, and "Show
  // fewer" once it is whole (design 12.1, S5 and S7). Without this file every line shows.
  var STEP = 10;
  function setUpMore(root) {
    (root || document).querySelectorAll("[data-more-for]").forEach(function (place) {
      var list = $(place.getAttribute("data-more-for"));
      if (place.dataset.ready || !list || list.children.length <= STEP) return;
      place.dataset.ready = "1";
      var lines = Array.prototype.slice.call(list.children);
      var said = document.createElement("span");
      said.className = "visually-hidden";
      said.setAttribute("aria-live", "polite");
      function button(then) {
        var one = document.createElement("button");
        one.type = "button";
        one.className = "btn btn-sm";
        one.addEventListener("click", then);
        place.appendChild(one);
        return one;
      }
      var shown = STEP;
      var more = button(function () { show(shown + STEP, true); });
      var all = button(function () { show(lines.length, true); });
      var fewer = button(function () {
        show(STEP, true);
        list.scrollIntoView({ block: "nearest" });
        more.focus({ preventScroll: true });
      });
      place.appendChild(said);
      function show(count, announce) {
        var first = shown;
        shown = Math.min(count, lines.length);
        lines.forEach(function (line, at) { line.hidden = at >= shown; });
        var left = lines.length - shown;
        more.hidden = left <= 0;
        all.hidden = left <= STEP;
        fewer.hidden = left > 0;
        more.textContent = left > STEP ? "Show " + STEP + " more" : "Show the last " + left;
        all.textContent = "Show all " + lines.length;
        fewer.textContent = "Show fewer";
        if (announce) said.textContent = shown + " of " + lines.length + " shown.";
        if (announce && left <= 0 && shown > first) fewer.focus({ preventScroll: true });
      }
      show(STEP, false);
      place.hidden = false;
    });
  }

  // ---------------------------------------------------------------- how a mark was judged
  // A mark of the proof or the activity leads to how it was judged (design 12.1, S1 to S3): inside
  // a card or a check it brings that part into view; on a card of the list it opens the project's
  // card first, and brings the part into view once the card is there. The window moves as little
  // as it can: a part that fits is shown whole, a taller one from its top (24 October 2026: it
  // went to the top every time, far down the check).
  var pointedAt = null; // the part to bring into view when the window of a project opens
  function bringIntoView(id) {
    var part = $(id);
    if (!part) return false;
    part.scrollIntoView({ block: "nearest", behavior: LESS_MOTION.matches ? "auto" : "smooth" });
    if (part.hasAttribute("tabindex")) part.focus({ preventScroll: true });
    part.classList.remove("is-pointed");
    void part.offsetWidth; // start the moment of light again
    part.classList.add("is-pointed");
    window.setTimeout(function () { part.classList.remove("is-pointed"); }, 2000); // style.css
    return true;
  }
  document.addEventListener("click", function (event) {
    var link = event.target.closest && event.target.closest("a[data-scroll-to]");
    if (!link || link.hasAttribute("hx-get")) return; // a card of the list opens first, below
    if (bringIntoView(link.getAttribute("data-scroll-to"))) event.preventDefault();
  });
  document.addEventListener("htmx:beforeRequest", function (event) {
    var target = event.detail.target;
    if (!target || target.id !== "viewer-body") return;
    var link = event.detail.elt && event.detail.elt.closest && event.detail.elt.closest("[data-scroll-to]");
    pointedAt = link ? link.getAttribute("data-scroll-to") : null;
  });
  document.addEventListener("htmx:afterSettle", function (event) {
    var target = event.detail.target;
    if (!target || target.id !== "viewer-body" || !pointedAt) return;
    var id = pointedAt;
    pointedAt = null;
    bringIntoView(id);
  });

  // ---------------------------------------------------------------- the window of a project
  var viewer = function () { return $("viewer"); };
  var pushed = false; // the window added an entry to the history, so "back" closes it
  // The result of a check, while one of its projects is open over it: its elements wait in a
  // hidden box beside the window's body, and not as text, so that a comparison asked there goes on
  // and shows when the visitor comes back (7 November 2026: as text, its places kept waiting).
  function dropCheck() {
    var kept = $("check-kept");
    if (kept) kept.remove();
  }
  function keepCheck(body) {
    dropCheck();
    var kept = document.createElement("div");
    kept.id = "check-kept";
    kept.hidden = true;
    while (body.firstChild) kept.appendChild(body.firstChild);
    body.parentNode.insertBefore(kept, body.nextSibling);
  }
  function openParam(id) {
    var url = new URL(window.location.href);
    if (id) url.searchParams.set("open", id); else url.searchParams.delete("open");
    return url.toString();
  }
  function skeleton() {
    return '<div class="project" aria-hidden="true"><span class="bone short"></span>' +
      '<span class="bone title"></span><span class="bone"></span><span class="bone"></span>' +
      '<span class="bone short"></span></div>';
  }
  // While a submission is checked: the moment before the server shows its steps (design 12.1,
  // S3, and the steps in _check_steps.html).
  function checking() {
    return '<div class="project check-progress" role="status"><h2 class="project-title">Checking the submission</h2>' +
      '<p class="hm-small">Starting the check.</p></div>';
  }
  function showViewer() {
    var dialog = viewer();
    if (!dialog) return;
    if (dialog.open && !dialog.matches(":modal")) dialog.close();
    if (!dialog.open) dialog.showModal();
  }
  function steps() {
    var article = document.querySelector("#viewer-body .project[data-project]");
    var id = article ? article.getAttribute("data-project") : null;
    var row = id ? $("result-" + id) : null;
    document.querySelectorAll(".result[aria-current]").forEach(function (one) { one.removeAttribute("aria-current"); });
    if (row) row.setAttribute("aria-current", "true");
    var before = row && row.previousElementSibling, after = row && row.nextElementSibling;
    document.querySelectorAll("[data-viewer-step]").forEach(function (button) {
      var forward = button.getAttribute("data-viewer-step") === "1";
      button.disabled = !(forward ? after : before);
      button.hidden = !article; // a check of a submission has no list to step through
    });
  }
  function closeViewer() {
    var dialog = viewer();
    if (!dialog || !dialog.open) return;
    if (pushed) { history.back(); return; } // the history's own "back" closes it, below
    dialog.close();
  }
  // "Back to the check": the result of the check comes back as it was, with no new request.
  document.addEventListener("click", function (event) {
    var kept = $("check-kept");
    if (!event.target.closest("[data-back-to-check]") || !kept) return;
    var body = $("viewer-body");
    body.textContent = "";
    while (kept.firstChild) body.appendChild(kept.firstChild);
    kept.remove();
    steps();
    var title = $("viewer-title");
    if (title) title.focus({ preventScroll: true });
  });
  function closed() {
    stopStream(); // a check that was sending its steps has nothing to show them in now
    dropCheck();
    var row = document.querySelector(".result[aria-current] .result-link");
    if (!pushed && new URL(window.location.href).searchParams.has("open")) {
      history.replaceState(history.state, "", openParam(null));
    }
    pushed = false;
    if (row) row.focus({ preventScroll: true });
  }
  document.addEventListener("htmx:beforeRequest", function (event) {
    var target = event.detail.target;
    if (target && target.id === "viewer-body") {
      var link = event.detail.elt.closest("[data-open-viewer]");
      var fromCheck = !!(link && link.hasAttribute("data-from-check"));
      if (fromCheck) keepCheck(target); else dropCheck(); // a project of a check keeps the check
      var asking = event.detail.elt;
      var aCheck = asking.id === "check" || asking.hasAttribute("data-check-again");
      target.innerHTML = aCheck ? checking() : skeleton();
      showViewer();
      if (link && !fromCheck) {
        var id = link.getAttribute("data-open-viewer");
        if (!pushed) { history.pushState({ hmViewer: id }, "", openParam(id)); pushed = true; }
        else history.replaceState({ hmViewer: id }, "", openParam(id));
      }
    }
    var elt = event.detail.elt;
    if (elt && (elt.id === "ai-button" || elt.hasAttribute("data-asks-gemini"))) {
      var space = $("workspace");
      if (space) space.classList.add("asking-ai");
    }
    if (elt && elt.hasAttribute("data-check-compare")) {
      var said = document.querySelector("#check-compare-ask .hm-compare-said");
      if (said) said.remove(); // what the last try said
      document.querySelectorAll("[id^='check-compare-'].compare").forEach(function (place) {
        place.classList.add("waiting");
        place.setAttribute("aria-busy", "true");
        place.innerHTML = '<span class="visually-hidden">' + waitingModel() + ' is comparing this ' +
          'project with the README.</span><span class="placeholder col-11"></span>' +
          '<span class="placeholder col-8"></span>';
      });
    }
    if (elt && elt.hasAttribute && elt.hasAttribute("data-gemini-wait")) startWait(elt);
  });
  // ------------------------------------------------------------------- a wait for Gemini
  // What asks Gemini carries data-gemini-wait: while it waits, a line says what it does and for how
  // long, and that the page stops waiting by itself ("timeout" in the htmx-config of the page's
  // head), so that a wait always has an end in sight (7 November 2026).
  var WAIT_WORDS = {
    sorting: " is sorting the closest projects",
    idea: " is comparing these projects with your idea",
    readme: " is comparing these projects with the README",
    one: " is comparing this project with your idea"
  };
  function waitingModel() { // Gemini, or its stand-in while that one answers (design 8.2)
    var asking = document.querySelector(".hm-asking[data-model]");
    return asking ? asking.getAttribute("data-model") : "Gemini";
  }
  function waitAnchor(elt, kind) {
    var near = kind === "readme" ? elt.closest(".hm-section-head") :
      kind === "one" ? elt.closest(".compare-ask") : null;
    if (near) return { parent: near.parentNode, before: near.nextSibling };
    // the cards, or outside them the hidden places of the comparisons, under the switches
    var list = kind === "idea" ? $("result-list") || $("compare-store") : null;
    if (list) return { parent: list.parentNode, before: list };
    var results = $("results");
    return results ? { parent: results, before: results.firstChild } : null;
  }
  function startWait(elt) {
    var kind = elt.getAttribute("data-gemini-wait");
    var anchor = waitAnchor(elt, kind);
    if (!anchor) return;
    var line = document.createElement("div");
    line.className = "hm-wait";
    line.setAttribute("role", "status");
    line.innerHTML = '<p class="hm-wait-what"><span class="hm-wait-words"></span>: ' +
      '<span class="hm-wait-time" aria-hidden="true">0 s</span></p><p class="hm-wait-note"></p>';
    line.querySelector(".hm-wait-words").textContent = waitingModel() + WAIT_WORDS[kind];
    line.querySelector(".hm-wait-note").textContent = "This usually takes a few seconds. If no " +
      "answer comes, the page stops waiting by itself after " +
      Math.round(window.htmx.config.timeout / 1000) + " seconds and tells you.";
    anchor.parent.insertBefore(line, anchor.before);
    var began = Date.now();
    var time = line.querySelector(".hm-wait-time");
    var timer = window.setInterval(function () {
      if (!document.body.contains(line)) { window.clearInterval(timer); return; }
      time.textContent = Math.round((Date.now() - began) / 1000) + " s";
    }, 1000);
    elt.hmWait = { line: line, timer: timer };
  }
  // The places of a request that no answer filled: an answer always should, so this is the last
  // word, for an answer that the host or the browser changed.
  function waitingPlaces(elt) {
    var kind = elt.getAttribute("data-gemini-wait");
    var prefix = kind === "readme" ? "check-compare-" : kind === "idea" ? "compare-" : null;
    return prefix ? document.querySelectorAll("[id^='" + prefix + "'].compare.waiting") : [];
  }
  function compareFailed(elt, words) {
    var inCheck = elt.getAttribute("data-gemini-wait") === "readme";
    waitingPlaces(elt).forEach(function (place) {
      place.classList.remove("waiting");
      place.removeAttribute("aria-busy");
      place.textContent = inCheck ? "" : words; // a check says it once, beside its button
    });
    var ask = inCheck ? $("check-compare-ask") : null;
    if (ask && !ask.querySelector(".hm-compare-said")) {
      var said = document.createElement("p");
      said.className = "hm-small hm-compare-said";
      said.setAttribute("role", "alert");
      said.textContent = words;
      ask.appendChild(said);
    }
    comparedInWindow(); // a window that waited for this answer offers its own button again
  }
  document.addEventListener("htmx:afterRequest", function (event) {
    // the element that asked is in the request's config: an answer may have replaced it, and then
    // this event comes from its parent (htmx 2.0.11)
    var config = event.detail.requestConfig;
    var elt = (config && config.elt) || event.detail.elt;
    if (!elt || !elt.hmWait) return;
    var wait = elt.hmWait;
    elt.hmWait = null;
    window.clearInterval(wait.timer);
    wait.line.remove();
    // Later than the handlers of a failure, which know its reason, and than htmx's settling: for
    // 20 ms a new part still wears the classes of the one it replaced (htmx 2.0.11, "settleDelay"),
    // so a filled place still looks as if it waits.
    window.setTimeout(function () {
      if (waitingPlaces(elt).length) compareFailed(elt, FAILED_NOTHING);
      comparedInWindow();
    }, 300);
  });
  // A comparison asked in a project's window shows on the project's card in the list too, at
  // once (30 October 2026: the card kept no trace of it until the list was asked again).
  function comparedOnCards() {
    document.querySelectorAll(".compare-place[id^='one-compare-']").forEach(function (place) {
      var text = place.querySelector(".hm-compare-text");
      var pid = place.id.slice("one-compare-".length);
      var card = document.querySelector("#result-" + pid + " .hm-card");
      if (!text || !card) return;
      var slot = $("compare-" + pid);
      if (!slot) {
        slot = document.createElement("div");
        slot.id = "compare-" + pid;
        slot.className = "hm-compare compare";
        card.appendChild(slot);
      }
      slot.classList.remove("waiting");
      slot.removeAttribute("aria-busy");
      slot.innerHTML = text.outerHTML;
    });
  }
  // The other way: the comparison of the first ten, asked with Gemini's order in any view, shows
  // in the window of its project, which the server made before it came. While it is asked, the
  // window says so instead of offering its own button, a second ask for the same project; when
  // it failed, the button comes back (9 November 2026: in the graph, the window offered to ask
  // Gemini though Gemini had just put the list in order).
  function comparedInWindow() {
    document.querySelectorAll(".compare-ask[id^='one-compare-']").forEach(function (box) {
      var place = $("compare-" + box.id.slice("one-compare-".length));
      if (!place) return;
      var note = box.querySelector(".hm-list-wait");
      var asks = box.querySelectorAll(":scope > :not(.hm-list-wait)");
      if (place.classList.contains("waiting")) {
        asks.forEach(function (one) { one.hidden = true; });
        if (!note) {
          note = document.createElement("p");
          note.className = "text-secondary hm-list-wait";
          note.setAttribute("role", "status");
          note.textContent = waitingModel() + " is comparing the first 10 projects of the list " +
            "with your idea, this one included. Its answer will show here.";
          box.appendChild(note);
        }
        return;
      }
      if (note) note.remove();
      asks.forEach(function (one) { one.hidden = false; });
      if (place.querySelector(".hm-compare-text")) {
        box.className = "compare-place";
        box.innerHTML = place.innerHTML;
      }
    });
  }
  // After the settle, not the swap: htmx keeps the old attributes of an element with the same id
  // until it settles, so at the swap the place still has the class of the button's box.
  document.addEventListener("htmx:afterSettle", comparedOnCards);
  document.addEventListener("htmx:afterSettle", comparedInWindow);
  document.addEventListener("htmx:afterSwap", function (event) {
    var target = event.detail.target;
    if (target && target.id === "viewer-body") {
      var title = $("viewer-title");
      if (title) title.focus({ preventScroll: true });
      target.scrollTop = 0;
      steps();
      if ($("check-kept") && target.querySelector(".project[data-project]")) {
        var back = document.createElement("p");
        back.className = "viewer-back";
        back.innerHTML = '<button type="button" class="btn btn-sm hm-back" data-back-to-check>&lsaquo; Back to the check</button>';
        target.insertBefore(back, target.firstChild);
        document.querySelectorAll("[data-viewer-step]").forEach(function (button) { button.hidden = true; });
      }
    }
    if (target && target.id === "register-box") {
      var heading = $("register-title");
      if (heading) heading.focus({ preventScroll: false });
    }
    if (target && target.id === "sheet-body") {
      var heading = $("sheet-title");
      if (heading) heading.focus({ preventScroll: true });
    }
  });
  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-close-viewer]")) { event.preventDefault(); closeViewer(); return; }
    var step = event.target.closest("[data-viewer-step]");
    if (!step) return;
    var article = document.querySelector("#viewer-body .project[data-project]");
    var row = article ? $("result-" + article.getAttribute("data-project")) : null;
    var next = row && (step.getAttribute("data-viewer-step") === "1" ? row.nextElementSibling : row.previousElementSibling);
    var link = next && next.querySelector("[data-open-viewer]");
    if (link && window.htmx) window.htmx.trigger(link, "click");
  });
  document.addEventListener("cancel", function (event) {
    if (event.target === viewer()) { event.preventDefault(); closeViewer(); }
  }, true);
  document.addEventListener("close", function (event) {
    if (event.target === viewer()) closed();
  }, true);
  document.addEventListener("click", function (event) {
    var dialog = event.target;
    if (dialog === viewer()) closeViewer(); // a click on the dim page behind the window
    else if (dialog === $("sheet")) dialog.close();
  });
  // "Back" while a project is open closes its window, and asks the server nothing: the list
  // under it is still the page. This runs before htmx's own handler, which it then stops.
  window.addEventListener("popstate", function (event) {
    var dialog = viewer();
    var state = event.state || {};
    if (dialog && dialog.open && !state.hmViewer) {
      pushed = false;
      dialog.close();
      event.stopImmediatePropagation();
    }
  }, true);

  // ---------------------------------------------------------------- the windows of the footer
  document.addEventListener("click", function (event) {
    var link = event.target.closest("[data-sheet]");
    if (!link || !window.htmx) return;
    event.preventDefault();
    var sheet = $("sheet");
    if (!sheet) return;
    $("sheet-body").innerHTML = skeleton();
    if (!sheet.open) sheet.showModal();
    // A name is a window of the bottom of the page; an address, a window of its own, such as the
    // path of a project on the main network, which opens over a card as well (design 7.6).
    var where = link.getAttribute("data-sheet");
    var address = where.charAt(0) === "/" ? where : "/about/" + where;
    window.htmx.ajax("GET", address, { target: "#sheet-body", swap: "innerHTML" });
  });
  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-close-sheet]")) { var sheet = $("sheet"); if (sheet) sheet.close(); }
  });

  // ---------------------------------------------------------------- the requests of the page
  // An empty filter means "all": it is left out of the address, which stays short to share.
  document.addEventListener("htmx:configRequest", function (event) {
    var values = event.detail.parameters;
    if (!values) return;
    var empty = [];
    if (typeof values.forEach === "function" && typeof values.delete === "function") {
      values.forEach(function (value, key) { if (value === "") empty.push(key); });
      empty.forEach(function (key) { values.delete(key); });
    } else {
      Object.keys(values).forEach(function (key) { if (values[key] === "") delete values[key]; });
    }
  });
  // An answer of 400, 404 or 503 says in plain words what happened, and so does an answer of 500
  // in the window of a project or a check: it takes the place of the waiting state. A 503 of the
  // comparison carries the words of the failure for each result. Answers of 429 and 403 come from
  // the public copy only, when a visitor's allowance is used, or before Cloudflare found them to
  // be a person, and say so wherever it was asked.
  // Vercel's firewall may answer a request of the page with its own check that the visitor uses a
  // browser: an answer of 429 with the header X-Vercel-Mitigated: challenge (seen on 30 October
  // 2026). That page cannot work inside a part of this one, so the whole page is asked again,
  // where the browser passes the check by itself; once a minute at most, so it never loops.
  function checkpoint() {
    var session = store("sessionStorage");
    try {
      var last = Number(session && session.getItem("hm-checkpoint")) || 0;
      if (Date.now() - last < 60000) return;
      if (session) session.setItem("hm-checkpoint", String(Date.now()));
    } catch (error) { /* nothing is kept: the page is asked again all the same */ }
    window.location.reload();
  }
  // On the public copy a visitor passes Cloudflare's check before the first page (web/entrance.py).
  // The pass holds for half an hour, so it may end while a page stays open: the server then answers
  // what the page asks with the header X-Jevadu-Entrance. The check runs again behind the page, and
  // what was asked is asked again by itself; when the check cannot say yes, the whole page is asked
  // again, where the entrance says what to do (23 December 2026).
  function entranceClosed(value) { return value === "closed"; }
  var afterEntrance = []; // what was asked while the check runs
  function enterAgain(again) {
    if (again) afterEntrance.push(again);
    checkPerson(true, {
      done: function () {
        var asked = afterEntrance;
        afterEntrance = [];
        if (!asked.length) personNote(PERSON_DONE);
        asked.forEach(function (one) { one(); });
      },
      failed: function () { window.location.reload(); }
    });
  }
  // The part that talks with wallets (sign.js) asks by itself: it says so when it is stopped.
  document.addEventListener("jevadu:entrance", function () { enterAgain(null); });
  document.addEventListener("htmx:beforeSwap", function (event) {
    if (event.detail.xhr.getResponseHeader("x-vercel-mitigated") === "challenge") {
      event.detail.shouldSwap = false;
      checkpoint();
      return;
    }
    if (entranceClosed(event.detail.xhr.getResponseHeader("x-jevadu-entrance"))) {
      event.detail.shouldSwap = false;
      event.detail.isError = false; // nothing went wrong: no line says so
      var asked = event.detail.requestConfig, where = event.detail.target;
      // a form that writes something is not sent twice by itself: the visitor presses again
      enterAgain(asked && asked.verb === "get" ? function () {
        window.htmx.ajax("GET", asked.path, { source: asked.elt, target: where });
      } : null);
      return;
    }
    // htmx 2 names the target of the swap as `elt` here; the element that asked is in the
    // request's config (htmx 2.0.11, seen in the browser on 18 October 2026).
    var config = event.detail.requestConfig;
    var elt = (config && config.elt) || event.detail.elt;
    var target = event.detail.target;
    var status = event.detail.xhr.status;
    var shown = elt && (elt.id === "compare-loader" || elt.id === "check" || elt.id === "register-form" ||
      elt.hasAttribute("data-check-compare") || elt.hasAttribute("data-check-again") ||
      elt.closest(".compare-ask"));
    var inWindow = target && target.id === "viewer-body";
    var inPlace = inWindow || (target && target.id === "workspace");
    if ((shown && (status === 503 || status === 400)) ||
        (inPlace && (status === 400 || status === 404 || status === 503)) ||
        (inWindow && status === 500) || status === 429 || status === 403) {
      event.detail.shouldSwap = true;
      event.detail.isError = false;
    }
    if (status === 403) checkPerson(true);
  });
  // A request with no answer, or with an answer that cannot be shown, leaves no waiting state on
  // the screen: the place says what happened and what to do (design 12.3). In htmx 2.0.11 these
  // events come from the element that asked, with the target of the swap in the detail.
  var NO_ANSWER = "The server did not answer. Check that it is running and that you are " +
    "connected, then try again.";
  var WENT_WRONG = "Something went wrong on the server, so this cannot be shown. Try again in a minute.";
  // The longest wait of a request is about a minute (a check that reads the code of a repository
  // for the first time, at most 30 seconds of it for the code), so the page stops waiting after 90
  // seconds: "timeout" in the htmx-config of the page's head.
  var TOO_SLOW = "The server did not answer within 90 seconds, so the page stopped waiting. " +
    "Try again in a minute.";
  var FAILED_NOTHING = "The comparison could not be generated just now. Everything else on this " +
    "page is complete.";
  var TOO_SLOW_GEMINI = "No answer came within 90 seconds, so the page stopped waiting. Everything " +
    "else on this page is complete. Try again in a minute.";
  // The window of a project or a check, or a window of the footer, says what happened in the place
  // of its waiting state.
  function failedInWindow(target, words) {
    var name = target.id === "viewer-body" ? "viewer-title" : "sheet-title";
    target.innerHTML = '<div class="project"><h2 id="' + name + '" class="project-title" ' +
      'tabindex="-1">This cannot be shown</h2><div class="alert alert-danger" role="alert"></div></div>';
    target.querySelector(".alert").textContent = words;
    if (target.id === "viewer-body") {
      steps();
      if ($("check-kept")) { // the check that was open stays one click away
        var back = document.createElement("p");
        back.className = "viewer-back";
        back.innerHTML = '<button type="button" class="btn btn-sm hm-back" data-back-to-check>&lsaquo; Back to the check</button>';
        target.insertBefore(back, target.firstChild);
      }
    }
    $(name).focus({ preventScroll: true });
  }
  function requestFailed(event) {
    var elt = event.detail.elt, target = event.detail.target;
    var words = event.type === "htmx:responseError" ? WENT_WRONG :
      event.type === "htmx:timeout" ? TOO_SLOW : NO_ANSWER;
    if (!elt) return;
    if (elt.id === "compare-loader" || elt.hasAttribute("data-check-compare")) {
      compareFailed(elt, event.type === "htmx:timeout" ? TOO_SLOW_GEMINI :
        elt.id === "compare-loader" ? FAILED : words + " Everything else on this page is complete.");
      return;
    }
    if (target && target.id === "check-steps") target = $("viewer-body"); // a check that runs
    if (!target || !document.body.contains(target)) return;
    if (target.id === "viewer-body" || target.id === "sheet-body") {
      failedInWindow(target, words);
      return;
    }
    var line = document.createElement("div"); // the list and the forms keep what they showed
    line.className = "alert alert-danger hm-failed";
    line.setAttribute("role", "alert");
    line.textContent = words + " What is shown below has not changed.";
    target.insertBefore(line, target.firstChild);
  }
  // An earlier page that the browser no longer keeps is asked by htmx itself, outside its swaps.
  document.addEventListener("htmx:historyCacheMissLoadError", function (event) {
    var xhr = event.detail.xhr;
    if (xhr && entranceClosed(xhr.getResponseHeader("x-jevadu-entrance"))) window.location.reload();
  });
  document.addEventListener("htmx:sendError", requestFailed);
  document.addEventListener("htmx:timeout", requestFailed);
  document.addEventListener("htmx:responseError", requestFailed);
  document.addEventListener("htmx:beforeRequest", function () {
    document.querySelectorAll(".hm-failed").forEach(function (line) { line.remove(); });
  });

  // ------------------------------------------------------ a check that sends its own steps
  // On the public copy, whose copies on Vercel share no memory, no other request can say how far a
  // check is, so the request that runs it sends its steps as they come, then its answer, as
  // server-sent events (design 12.1, S3, 8 November 2026). Each part is put in place by htmx's own
  // swap, so the window behaves as when htmx asked: the focus, the line that a screen reader
  // follows, and what runs after a swap.
  var STREAM_SILENCE = 30000; // a part comes about twice a second: this long without one, it broke
  var STREAM_STOPPED = "No news of the check came for 30 seconds, so the page stopped waiting. " +
    "Try again in a minute.";
  var streaming = null; // the check that sends its steps now
  function stopStream() {
    if (streaming) { streaming.abort(); streaming = null; }
  }
  function streamCheck(url, body) {
    var asking = new AbortController();
    var silence = 0;
    var answered = false;
    streaming = asking;
    function mine() { return streaming === asking; }
    function finish() { window.clearTimeout(silence); if (mine()) streaming = null; }
    function failed(words) {
      if (!mine()) return; // another request took the window, or the window was closed
      finish();
      asking.abort();
      failedInWindow(body, words);
    }
    function waitMore() {
      window.clearTimeout(silence);
      silence = window.setTimeout(function () { failed(STREAM_STOPPED); }, STREAM_SILENCE);
    }
    function swap(html, where, style) {
      window.htmx.swap(where, html, { swapStyle: style, settleDelay: 20 },
        { eventInfo: { target: where, elt: where } });
    }
    function part(text) {
      var kind = "", data = [];
      text.split("\n").forEach(function (line) {
        if (line.indexOf("event: ") === 0) kind = line.slice(7);
        else if (line.indexOf("data: ") === 0) data.push(line.slice(6));
      });
      if (!data.length || !mine()) return;
      var html = JSON.parse(data.join("\n"));
      if (kind === "frame") swap(html, body, "innerHTML");
      else if (kind === "steps") { var old = $("check-steps"); if (old) swap(html, old, "outerHTML"); }
      else if (kind === "answer") { answered = true; finish(); swap(html, body, "innerHTML"); }
    }
    waitMore();
    window.fetch(url, { headers: { "HX-Request": "true", "Accept": "text/event-stream" },
      credentials: "same-origin", signal: asking.signal })
      .then(function (response) {
        if (!mine()) return;
        if (response.headers.get("x-vercel-mitigated") === "challenge") {
          finish();
          asking.abort();
          checkpoint();
          return;
        }
        if (entranceClosed(response.headers.get("x-jevadu-entrance"))) {
          finish();
          asking.abort();
          enterAgain(function () { streamCheck(url, body); });
          return;
        }
        if ((response.headers.get("content-type") || "").indexOf("text/event-stream") !== 0) {
          // stopped before the check ran, such as a used allowance: a part of its own, as htmx shows it
          return response.text().then(function (html) {
            if (!mine()) return;
            finish();
            if (response.ok || [400, 403, 404, 429, 500, 503].indexOf(response.status) >= 0) {
              swap(html, body, "innerHTML");
              if (response.status === 403) checkPerson(true);
            } else {
              failedInWindow(body, WENT_WRONG);
            }
          });
        }
        var reader = response.body.getReader(), decoder = new TextDecoder(), buffer = "";
        function read() {
          return reader.read().then(function (next) {
            if (!mine()) { reader.cancel(); return; }
            if (next.done) { if (!answered) failed(NO_ANSWER); return; }
            waitMore();
            buffer += decoder.decode(next.value, { stream: true });
            var parts = buffer.split("\n\n");
            buffer = parts.pop();
            parts.forEach(part);
            if (!answered) return read();
          });
        }
        return read();
      })
      .catch(function () { failed(NO_ANSWER); });
  }
  document.addEventListener("htmx:beforeRequest", function (event) {
    var target = event.detail.target, elt = event.detail.elt;
    if (!target || target.id !== "viewer-body") return;
    stopStream(); // what comes into the window now takes the place of a check that streams
    if (!document.body.hasAttribute("data-check-stream") || !window.fetch || !elt) return;
    if (!(elt.id === "check" || elt.hasAttribute("data-check-again"))) return;
    var info = event.detail.pathInfo; // the address with its query (htmx 2.0.11)
    var path = info && info.finalRequestPath;
    if (!path) return;
    event.preventDefault(); // htmx asks nothing: the page reads the steps of its own request
    streamCheck(path, target);
  });
  // A clicked link or button keeps the focus, and the browser's scroll anchoring follows the
  // focused element: while htmx put the new part above the old one, the page went down with the
  // old link, to the bottom ("Clear" and the examples, 23 October 2026). So the focus leaves a
  // link or a button of the part that is replaced; a box that is being typed in keeps it.
  document.addEventListener("htmx:beforeSwap", function (event) {
    var active = document.activeElement, target = event.detail.target;
    if (active && target && target.contains(active) && active.matches("a, button")) active.blur();
  });
  // On a phone, after the button or Enter, the results come into view (not while typing).
  var NARROW = window.matchMedia("(max-width: 760px)");
  var bringResults = false;
  document.addEventListener("htmx:beforeRequest", function (event) {
    var elt = event.detail.elt;
    if (elt && (elt.id === "ai-button" || elt.id === "ask")) bringResults = true;
    else if (elt && elt.id === "idea") bringResults = false;
  });
  document.addEventListener("htmx:afterSettle", function (event) {
    var target = event.detail.target;
    if (!target) return;
    setUpTabs(document);
    setUpGraphs(document);
    setUpMore(document);
    drawCharts(document); // an outerHTML swap leaves the old element in the event
    if (target.id !== "workspace" && target.id !== "main") return;
    showCount();
    // The boxes of the search stand outside the part that comes back, so they follow what was
    // searched: Gemini's button orders the semantic results, and a used allowance falls back to
    // the keywords (7 November 2026).
    var workspace = $("workspace");
    var searched = workspace ? $("mode-" + workspace.getAttribute("data-mode")) : null;
    if (searched) searched.checked = true;
    if (workspace && workspace.querySelector("[data-needs-person]")) checkPerson(true);
    if (bringResults && NARROW.matches) {
      var results = $("results");
      if (results) { results.scrollIntoView({ block: "start" }); results.focus({ preventScroll: true }); }
    }
    bringResults = false;
  });
  document.addEventListener("htmx:historyRestore", function () {
    setUpTabs(document);
    setUpGraphs(document);
    setUpMore(document);
    drawCharts(document);
    showCount();
  });
  document.addEventListener("htmx:afterRequest", function (event) {
    var elt = event.detail.elt;
    if (elt && (elt.id === "ai-button" || elt.hasAttribute("data-asks-gemini")) && !event.detail.successful) {
      var space = $("workspace");
      if (space) space.classList.remove("asking-ai"); // nothing came back: the list stays
    }
  });

  // ------------------------------------------------- Cloudflare's Turnstile on the public copy
  // Before the public copy uses Gemini, GitHub or Hedera for a visitor, Cloudflare's Turnstile
  // says whether they are a person (web/turnstile.py). Its widget shows itself only when it needs
  // a click; its token goes to the server at once, which spends it and keeps the pass for a day.
  // A token is spent once: after a refusal the widget makes a new one, PERSON_TRIES in all.
  var PERSON_ASKS = "Before it uses Gemini, GitHub or Hedera for you, this public copy asks " +
    "Cloudflare whether you are a person. Tick the box below once.";
  var PERSON_FAILED = "Cloudflare could not confirm that you are a person, so this public copy " +
    "does not use Gemini, GitHub or Hedera for you. The search works without it. Reload the " +
    "page to try again.";
  var PERSON_BLOCKED = "Cloudflare's check could not load; an extension of the browser may " +
    "block it. Until it runs, this public copy does not use Gemini, GitHub or Hedera for you. " +
    "The search works without it.";
  var PERSON_UNSUPPORTED = "This browser cannot run Cloudflare's check, so this public copy " +
    "does not use Gemini, GitHub or Hedera for you. The search works without it.";
  var PERSON_TRIES = 3;
  var PERSON_SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js" +
    "?render=explicit&onload=jevaduPerson";

  var PERSON_DONE = "Cloudflare has confirmed that you are a person. You can try again now.";
  var PERSON_AGAIN = "Your pass for this site has ended, so Cloudflare asks again whether you are a " +
    "person. Tick the box below once.";
  var PERSON_WAITED = "Nobody ticked the box in time. Press Refresh in it, then tick it.";
  var personRunning = false;
  var personThen = null; // what follows a check that the entrance asked for (enterAgain)
  // A page holds the box only if the visitor had no pass when it was made. A pass ends after a day,
  // or when the address changes, while a page stays open (7 November 2026: the page said to try
  // again, and nothing could change until a reload): so a refusal makes the box and runs the check.
  function personBox() {
    var key = document.body.getAttribute("data-person-key");
    var box = $("person-check");
    if (box || !key) return box;
    box = document.createElement("aside");
    box.className = "hm-person";
    box.id = "person-check";
    box.setAttribute("data-sitekey", key);
    box.setAttribute("aria-live", "polite");
    box.innerHTML = '<p class="hm-person-words"></p><div class="hm-person-widget"></div>' +
      '<button type="button" class="btn btn-sm btn-icon hm-person-close" aria-label="Close this ' +
      'note" hidden>&times;</button>';
    document.body.appendChild(box);
    return box;
  }
  function personNote(words) { // over a window that is open, which a box of the page is not
    var note = document.createElement("div");
    note.className = "hm-person-note";
    note.setAttribute("role", "status");
    note.setAttribute("popover", "manual");
    note.textContent = words;
    (document.querySelector("dialog[open]") || document.body).appendChild(note);
    try { note.showPopover(); } catch (error) { note.remove(); return; }
    window.setTimeout(function () { note.remove(); }, 8000);
  }
  function checkPerson(refused, then) {
    var box = refused ? personBox() : $("person-check");
    if (then) personThen = then;
    if (!box || personRunning) return;
    personRunning = true;
    var widget = null;
    var tries = 0;
    box.querySelector(".hm-person-widget").textContent = "";
    function say(words, closable) {
      box.querySelector(".hm-person-words").textContent = words;
      box.querySelector(".hm-person-close").hidden = !closable;
      box.hidden = false;
      box.classList.add("shown");
    }
    function failed(words) {
      personRunning = false;
      if (personThen) { personThen.failed(); return; }
      say(words, true);
    }
    function sent(token) {
      tries += 1;
      fetch("/person-check", { method: "POST", body: new URLSearchParams({ token: token }) })
        .then(function (answer) {
          if (answer.status !== 204) throw new Error("refused: " + answer.status);
          window.turnstile.remove(widget);
          box.remove();
          personRunning = false;
          var next = personThen;
          personThen = null;
          if (next) next.done();
          else if (refused) personNote(PERSON_DONE);
        })
        .catch(function () {
          if (tries >= PERSON_TRIES) { failed(PERSON_FAILED); return; }
          window.turnstile.reset(widget); // a spent token is never sent again: a new one comes
        });
    }
    window.jevaduPerson = function () {
      try {
        widget = window.turnstile.render(box.querySelector(".hm-person-widget"), {
          sitekey: box.getAttribute("data-sitekey"),
          action: "visitor",
          appearance: "interaction-only",
          theme: document.documentElement.getAttribute("data-bs-theme") === "dark" ? "dark" : "light",
          callback: sent,
          // An unticked box waits for somebody, and does not start a new check by itself: a
          // browser that nobody was using was let in that way (23 December 2026).
          "refresh-timeout": "manual",
          "timeout-callback": function () { say(PERSON_WAITED, false); },
          "before-interactive-callback": function () {
            // The windows are modal: the box behind an open one could not be clicked.
            closeViewer();
            var sheet = $("sheet");
            if (sheet && sheet.open) sheet.close();
            say(personThen ? PERSON_AGAIN : PERSON_ASKS, false);
          },
          "error-callback": function () { failed(PERSON_FAILED); },
          "unsupported-callback": function () { failed(PERSON_UNSUPPORTED); }
        });
      } catch (error) {
        failed(PERSON_FAILED);
      }
    };
    box.querySelector(".hm-person-close").addEventListener("click", function () {
      box.hidden = true;
    });
    if (window.turnstile) { window.jevaduPerson(); return; } // loaded for an earlier check
    var script = document.createElement("script");
    script.src = PERSON_SCRIPT;
    script.async = true;
    script.onerror = function () { failed(PERSON_BLOCKED); };
    document.head.appendChild(script);
  }

  // ------------------------------------------------------------- the tour (design 12.1, S8)
  // Offered once on a first visit of the search page, when its first screen is gone, and never
  // started by itself; the choice is kept in this browser. Driver.js (vendor, 1.10.1) is loaded
  // only when the tour starts. A step whose part is not on the page is left out. "Take the tour"
  // at the bottom of a page starts it again: at once here, elsewhere through /?tour=1.
  var TOUR_KEPT = "hm-tour";
  function tourChoice(how) {
    var local = store("localStorage");
    try {
      if (how && local) local.setItem(TOUR_KEPT, how);
      return local ? local.getItem(TOUR_KEPT) : null;
    } catch (error) { return null; }
  }
  function withDriver(then) {
    if (window.driver && window.driver.js) { then(); return; }
    var style = document.createElement("link");
    style.rel = "stylesheet";
    style.href = "/static/vendor/driver.css";
    document.head.appendChild(style);
    var script = document.createElement("script");
    script.src = "/static/vendor/driver.js.iife.js";
    script.onload = then;
    document.head.appendChild(script);
  }
  // What the visitor does with the tour goes to the copy: the public copy notes it for its owner
  // (S9), the laptop's answers and notes nothing. The tour runs in the browser, so no request of
  // a page tells it (7 November 2026). A note that fails never stops the tour.
  function noteTour(what, details) {
    var address = "/tour/" + what + (details ? "?" + new URLSearchParams(details).toString() : "");
    try {
      window.fetch(address, { method: "POST", keepalive: true }).catch(function () {});
    } catch (error) { /* a browser with no fetch: nothing is noted */ }
  }
  function tourSteps() {
    var holder = $("tour-steps");
    if (!holder) return [];
    var steps = [];
    holder.content.querySelectorAll("[data-step]").forEach(function (part) {
      var where = part.getAttribute("data-element");
      var element = where ? document.querySelector(where) : null;
      if (where && !element) return;
      steps.push({ element: element || undefined, popover: {
        title: part.querySelector("h3").textContent, description: part.querySelector("p").textContent,
        side: part.getAttribute("data-side") || undefined, align: "start" } });
    });
    return steps;
  }
  function startTour(from) {
    var offer = $("tour-offer");
    if (offer) offer.hidden = true;
    var steps = tourSteps();
    if (!steps.length) return;
    // Taken is seen, however it ends: Driver.js calls onDestroyed only once a step is in place,
    // not when the tour is skipped while its first step still moves in (driver.js 1.10.1, y()).
    tourChoice("seen");
    // A dark page dims less under the same shade, so the shade is deeper there (30 October 2026:
    // in the dark theme the lit part hardly stood out); the ring of style.css marks it in both.
    var dark = document.documentElement.getAttribute("data-bs-theme") === "dark";
    withDriver(function () {
      var told = false; // each tour ends once
      function ended(how) {
        if (told) return;
        told = true;
        if (how === "done") { noteTour("done", { of: steps.length }); return; }
        var at = tour.getActiveIndex();
        var details = { step: typeof at === "number" ? at + 1 : 1, of: steps.length };
        if (how) details.how = how;
        noteTour("skip", details);
      }
      var tour = window.driver.js.driver({
        steps: steps, showProgress: true, progressText: "{{current}} of {{total}}",
        nextBtnText: "Next", prevBtnText: "Back", doneBtnText: "Done", popoverClass: "hm-tour",
        overlayOpacity: dark ? 0.72 : 0.45, stagePadding: 6, stageRadius: 6,
        disableActiveInteraction: true,
        animate: !LESS_MOTION.matches, smoothScroll: !LESS_MOTION.matches,
        // Driver.js asks this before it ends a tour by itself, with the reason (driver.js 1.10.1,
        // y()): "done" after the last step, "escape", "close" (its x) or "overlay"; then
        // tour.destroy() ends it. Our own ends ("Skip the tour", a click outside) skip this hook.
        onDestroyStarted: function (element, step, options) {
          var reason = options && options.reason;
          var ways = { escape: "escape", close: "close", overlay: "click" };
          try { ended(reason === "done" ? "done" : ways[reason] || ""); } finally { tour.destroy(); }
        },
        onPopoverRender: function (popover) {
          var skip = document.createElement("button");
          skip.type = "button";
          skip.className = "hm-tour-skip";
          skip.textContent = "Skip the tour";
          skip.addEventListener("click", function () { ended("button"); tour.destroy(); });
          popover.footer.insertBefore(skip, popover.footer.firstChild);
        }
      });
      // Any click but on the note ends the tour, on its lit part too: while the tour runs, the
      // page does not react, so no click starts a search, Gemini or a window by mistake (30
      // October 2026: a click on the lit part went through to the page, and the tour went on).
      function outside(event) {
        if (!tour.isActive()) { document.removeEventListener("click", outside, true); return; }
        if (event.target.closest && event.target.closest(".driver-popover")) return;
        document.removeEventListener("click", outside, true);
        ended("click");
        tour.destroy();
      }
      noteTour("start", { from: from || "link" });
      tour.drive();
      setTimeout(function () { document.addEventListener("click", outside, true); }, 0);
    });
  }
  function offerTour() {
    var offer = $("tour-offer");
    if (!offer) return;
    var address = new URL(window.location.href);
    if (address.searchParams.get("tour") === "1") {
      address.searchParams.delete("tour"); // a reload does not start it again
      history.replaceState(history.state, "", address.pathname + address.search + address.hash);
      startTour("link");
      return;
    }
    if (tourChoice() || address.searchParams.get("idea")) return;
    var root = document.documentElement;
    var wait = window.setInterval(function () { // after the name of the tool, not over it
      if (root.classList.contains("hm-splash")) return;
      window.clearInterval(wait);
      offer.hidden = false;
    }, 200);
  }
  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-tour-start]")) { startTour("offer"); return; }
    if (event.target.closest("[data-tour-decline]")) {
      tourChoice("declined");
      noteTour("decline");
      var offer = $("tour-offer");
      if (offer) offer.hidden = true;
      return;
    }
    if (event.target.closest("[data-tour-again]") && $("tour-steps")) {
      event.preventDefault();
      startTour("link");
    }
  });

  document.addEventListener("DOMContentLoaded", function () {
    checkPerson();
    offerTour();
    applyTheme(chosenTheme());
    var themes = document.querySelector("[data-theme-switch]");
    if (themes) themes.hidden = false; // it needs this script, so it is hidden without it
    showCount();
    setUpTabs(document);
    setUpGraphs(document);
    setUpMore(document);
    drawCharts(document);
    remember(window.location.href);
    var dialog = viewer();
    if (dialog && document.querySelector("#viewer-body .project")) {
      showViewer(); // the address names an open project
      steps();
    }
  });

  // The values of a filter (design 8.2): the list stays open while its boxes are ticked, though
  // each tick sends the search and the row of filters comes back new; Escape or a click outside
  // closes it (1 November 2026).
  var openFilter = null;
  var tickedValue = null;
  document.addEventListener("htmx:beforeSwap", function () {
    var menu = document.querySelector(".hm-filter-menu[open]");
    openFilter = menu ? menu.getAttribute("data-filter") : null;
    var active = document.activeElement;
    tickedValue = menu && active && menu.contains(active) ? active.value : null;
  });
  document.addEventListener("htmx:afterSettle", function () {
    if (!openFilter) return;
    var menu = document.querySelector('.hm-filter-menu[data-filter="' + openFilter + '"]');
    openFilter = null;
    if (!menu) return;
    menu.open = true;
    var boxes = menu.querySelectorAll("input");
    for (var i = 0; i < boxes.length; i += 1) {
      if (boxes[i].value === tickedValue) {
        boxes[i].focus();
        break;
      }
    }
  });
  document.addEventListener("click", function (event) {
    var menus = document.querySelectorAll(".hm-filter-menu[open]");
    for (var i = 0; i < menus.length; i += 1) {
      if (!menus[i].contains(event.target)) menus[i].open = false;
    }
  });
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    var menu = document.querySelector(".hm-filter-menu[open]");
    if (!menu) return;
    menu.open = false;
    menu.querySelector("summary").focus();
  });
})();
