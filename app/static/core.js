/* Prune — shared client core: state, API, shell, toast, modal, selection bar. */
(function () {
  "use strict";

  var P = (window.P = window.P || {});
  var icon = window.icon;
  var esc = (P.esc = function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  });

  P.state = {
    health: null,
    fs: null,
    scans: [],
    scan: null,
    selection: new Set(),
    busy: null,
    route: { name: "home", parts: [] },
    home: { folders: [], cats: { files: true, photos: true, leaks: true, inbox: true }, inbox: "", error: "", custom: [] },
    booted: false
  };

  // ------------------------------------------------------------------ format

  P.bytes = function bytes(n) {
    n = Number(n || 0);
    if (n < 1024) return Math.round(n) + " B";
    var units = ["KB", "MB", "GB", "TB"];
    var value = n;
    for (var i = 0; i < units.length; i++) {
      value /= 1024;
      if (value < 1024 || i === units.length - 1) {
        if (value >= 100) return value.toFixed(0) + " " + units[i];
        if (value >= 10) return value.toFixed(1) + " " + units[i];
        return value.toFixed(2) + " " + units[i];
      }
    }
    return Math.round(n) + " B";
  };

  P.count = function count(n) {
    return Number(n || 0).toLocaleString("en-US");
  };

  P.dateLabel = function dateLabel(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var hh = String(d.getHours()).padStart(2, "0");
    var mm = String(d.getMinutes()).padStart(2, "0");
    return d.getDate() + " " + months[d.getMonth()] + " " + d.getFullYear() + ", " + hh + ":" + mm;
  };

  P.plural = function plural(n, one, many) {
    return P.count(n) + " " + (Number(n) === 1 ? one : many || one + "s");
  };

  P.baseName = function baseName(path) {
    if (!path) return "";
    var clean = String(path).replace(/[\\/]+$/, "");
    var parts = clean.split(/[\\/]/);
    return parts[parts.length - 1] || clean;
  };

  P.scanLabel = function scanLabel(scan) {
    var roots = (scan && scan.roots) || [];
    if (!roots.length) return "Inbox scan";
    var names = roots.map(P.baseName).filter(Boolean);
    if (names.length > 1) names = names.slice().sort(function (a, b) { return a.localeCompare(b); });
    return names.join(" + ");
  };

  P.kindLabel = function kindLabel(kind) {
    return {
      duplicate_file: "duplicate file",
      large_file: "large file",
      old_installer: "old installer",
      empty_folder: "empty folder",
      photo_duplicate: "exact photo copy",
      photo_similar: "near-duplicate photo",
      blurry_photo: "blurry photo",
      leaky_file: "leaky file",
      newsletter: "newsletter sender",
      old_sender: "old sender"
    }[kind] || String(kind || "").replace(/_/g, " ");
  };

  // ------------------------------------------------------------------ api

  P.api = async function api(method, url, body) {
    var opts = { method: method, headers: {} };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    var res;
    try {
      res = await fetch(url, opts);
    } catch (err) {
      throw new Error("Prune's local server is not responding. Is Prune.cmd still running?");
    }
    var data = null;
    try {
      data = await res.json();
    } catch (err) {
      data = null;
    }
    if (!res.ok) {
      throw new Error((data && data.error) || "Request failed (" + res.status + ")");
    }
    return data;
  };

  P.refreshScans = async function refreshScans() {
    try {
      var data = await P.api("GET", "/api/scans");
      P.state.scans = data.scans || [];
    } catch (err) {
      /* keep previous list */
    }
  };

  P.refreshScan = async function refreshScan(id) {
    var scan = await P.api("GET", "/api/scan/" + encodeURIComponent(id));
    if (P.state.scan && P.state.scan.id === scan.id) P.state.scan = scan;
    return scan;
  };

  P.navigate = function navigate(hash) {
    if (location.hash === "#" + hash) {
      if (P.renderRoute) P.renderRoute();
    } else {
      location.hash = hash;
    }
  };

  // ------------------------------------------------------------------ item helpers

  P.itemById = function itemById(id) {
    var scan = P.state.scan;
    if (!scan) return null;
    return (scan.items || []).find(function (i) { return i.id === id; }) || null;
  };

  P.isSelectable = function isSelectable(item) {
    return !!item && item.status === "active" && item.action === "quarantine" && !item.keep;
  };

  P.activeItems = function activeItems(category) {
    var scan = P.state.scan;
    if (!scan) return [];
    return (scan.items || []).filter(function (i) {
      return (!category || i.category === category) && i.status === "active";
    });
  };

  P.catCount = function catCount(scan, cat) {
    var items = (scan && scan.items) || [];
    if (cat === "inbox") {
      return items.filter(function (i) { return i.category === "inbox" && i.kind === "newsletter"; }).length;
    }
    if (cat === "leaks") {
      return items.filter(function (i) { return i.category === "leaks" && i.status === "active"; }).length;
    }
    return items.filter(function (i) {
      return i.category === cat && i.status === "active" && i.action === "quarantine" && !i.keep;
    }).length;
  };

  P.selectedItems = function selectedItems() {
    var scan = P.state.scan;
    if (!scan) return [];
    return (scan.items || []).filter(function (i) {
      return P.state.selection.has(i.id) && P.isSelectable(i);
    });
  };

  P.pruneSelection = function pruneSelection() {
    var valid = new Set(P.selectedItems().map(function (i) { return i.id; }));
    P.state.selection = valid;
  };

  // ------------------------------------------------------------------ selection bar

  P.renderSelectionBar = function renderSelectionBar() {
    var root = document.getElementById("selection-root");
    if (!root) return;
    P.pruneSelection();
    var items = P.selectedItems();
    if (!items.length) {
      root.innerHTML = "";
      return;
    }
    var total = items.reduce(function (sum, i) { return sum + (i.reclaimable || 0); }, 0);
    var folders = items.filter(function (i) { return i.is_dir; }).length;
    var bytesPart = total > 0 ? '<span class="mono">' + esc(P.bytes(total)) + "</span> reclaimable" : "";
    var folderPart = folders > 0 ? esc(P.plural(folders, "empty folder")) : "";
    var sep = bytesPart && folderPart ? '<span class="dot-sep">·</span>' : "";
    root.innerHTML =
      '<div class="selection-bar"><div class="selection-inner">' +
      '<div class="selection-info"><strong>' + esc(P.plural(items.length, "item")) + " selected</strong>" + (bytesPart || folderPart ? " " + bytesPart + sep + folderPart : "") + "</div>" +
      '<div class="selection-actions">' +
      '<button class="btn ghost sm" id="sel-clear" type="button">Clear</button>' +
      '<button class="btn primary sm" id="sel-go" type="button">' + icon("quarantine", 15) + "Quarantine selected</button>" +
      "</div></div></div>";
    root.querySelector("#sel-clear").addEventListener("click", function () {
      P.state.selection.clear();
      if (P.refreshView) P.refreshView();
    });
    root.querySelector("#sel-go").addEventListener("click", function () {
      P.openQuarantineConfirm(items.map(function (i) { return i.id; }));
    });
  };

  // ------------------------------------------------------------------ toast

  P.toast = function toast(message, opts) {
    opts = opts || {};
    var root = document.getElementById("toast-root");
    if (!root) return;
    while (root.children.length >= 3) root.removeChild(root.firstChild);
    var el = document.createElement("div");
    el.className = "toast " + (opts.type || "");
    el.setAttribute("role", "status");
    var ic = opts.type === "error" ? "alert" : "checkCircle";
    el.innerHTML =
      '<span class="toast-icon">' + icon(ic, 18) + "</span>" +
      '<span class="toast-text">' + esc(message) + "</span>" +
      (opts.actionLabel ? '<button class="toast-action" type="button">' + esc(opts.actionLabel) + "</button>" : "") +
      '<button class="toast-close" type="button" aria-label="Dismiss">' + icon("x", 15) + "</button>";
    var timer = null;
    function dismiss() {
      if (timer) clearTimeout(timer);
      if (el.parentNode) el.parentNode.removeChild(el);
    }
    el.querySelector(".toast-close").addEventListener("click", dismiss);
    var actionBtn = el.querySelector(".toast-action");
    if (actionBtn) {
      actionBtn.addEventListener("click", function () {
        dismiss();
        try { opts.onAction && opts.onAction(); } catch (err) { P.toast(err.message || String(err), { type: "error" }); }
      });
    }
    root.appendChild(el);
    timer = setTimeout(dismiss, opts.duration || (opts.actionLabel ? 10000 : 5200));
  };

  // ------------------------------------------------------------------ modal

  P.closeModal = function closeModal() {
    var root = document.getElementById("modal-root");
    if (root) root.innerHTML = "";
  };

  P.openModal = function openModal(opts) {
    var root = document.getElementById("modal-root");
    if (!root) return null;
    var wide = opts.wide ? " wide" : "";
    root.innerHTML =
      '<div class="modal-backdrop" data-backdrop="1"><div class="modal' + wide + '" role="dialog" aria-modal="true">' +
      '<div class="modal-head"><div><h2 class="modal-title">' + esc(opts.title || "") + "</h2>" +
      (opts.sub ? '<p class="modal-sub">' + opts.sub + "</p>" : "") + "</div>" +
      '<button class="icon-btn" type="button" data-close="1" aria-label="Close">' + icon("x", 18) + "</button></div>" +
      '<div class="modal-body">' + (opts.bodyHtml || "") + "</div>" +
      (opts.footHtml ? '<div class="modal-foot">' + opts.footHtml + "</div>" : "") +
      "</div></div>";
    var backdrop = root.querySelector(".modal-backdrop");
    backdrop.addEventListener("mousedown", function (ev) {
      if (ev.target === backdrop) P.closeModal();
    });
    root.querySelectorAll("[data-close]").forEach(function (btn) {
      btn.addEventListener("click", P.closeModal);
    });
    if (opts.onMount) opts.onMount(root);
    return root;
  };

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      var root = document.getElementById("modal-root");
      if (root && root.innerHTML.trim()) P.closeModal();
    }
  });

  // ------------------------------------------------------------------ busy overlay

  P.showBusy = function showBusy(title, sub, steps) {
    var root = document.getElementById("modal-root");
    if (!root) return;
    var started = Date.now();
    var stepIndex = 0;
    root.innerHTML =
      '<div class="busy-overlay"><div class="busy-card">' +
      '<div class="spinner"></div>' +
      '<div class="busy-title">' + esc(title || "Working…") + "</div>" +
      '<div class="busy-sub">' + esc(sub || "Everything stays on this PC.") + "</div>" +
      (steps && steps.length
        ? '<div class="busy-steps">' + steps.map(function (s, i) {
            return '<div class="busy-step" data-step="' + i + '">' + icon("clock", 14) + "<span>" + esc(s) + "</span></div>";
          }).join("") + "</div>"
        : "") +
      '<div class="busy-elapsed" id="busy-elapsed">0.0s</div>' +
      "</div></div>";
    var elapsedEl = document.getElementById("busy-elapsed");
    var timer = setInterval(function () {
      if (elapsedEl) elapsedEl.textContent = ((Date.now() - started) / 1000).toFixed(1) + "s";
      var stepEls = root.querySelectorAll(".busy-step");
      if (stepEls.length && stepIndex < stepEls.length - 1) {
        var target = Math.min(stepEls.length - 1, Math.floor((Date.now() - started) / 700));
        while (stepIndex < target) {
          stepEls[stepIndex].classList.add("done");
          stepEls[stepIndex].innerHTML = icon("check", 14) + "<span>" + esc(steps[stepIndex]) + "</span>";
          stepIndex++;
        }
      }
    }, 120);
    P.state.busy = { timer: timer };
  };

  P.hideBusy = function hideBusy() {
    if (P.state.busy && P.state.busy.timer) clearInterval(P.state.busy.timer);
    P.state.busy = null;
    var root = document.getElementById("modal-root");
    if (root && root.querySelector(".busy-overlay")) root.innerHTML = "";
  };

  // ------------------------------------------------------------------ shell

  P.renderShell = function renderShell(mode, mainHtml) {
    var app = document.getElementById("app");
    if (!app) return;
    var scan = P.state.scan;
    var route = P.state.route || {};
    var health = P.state.health || {};
    var version = health.version || "0.1.0";

    var nav = '<a class="nav-item' + (mode === "home" ? " active" : "") + '" href="#/">' + icon("home", 17) + "<span>Home</span></a>";
    nav += '<a class="nav-item' + (mode === "quarantine" ? " active" : "") + '" href="#/quarantine">' + icon("quarantine", 17) + "<span>Quarantine</span></a>";

    var scanNav = "";
    if (mode === "scan" && scan) {
      var tabs = [
        { key: "overview", label: "Overview", icon: "gauge", href: "#/scan/" + scan.id, count: null },
        { key: "files", label: "Files", icon: "files", cat: "files" },
        { key: "photos", label: "Photos", icon: "photos", cat: "photos" },
        { key: "leaks", label: "Leaky files", icon: "leaks", cat: "leaks" },
        { key: "inbox", label: "Inbox", icon: "inbox", cat: "inbox" }
      ];
      var activeTab = route.tab || "overview";
      var items = "";
      tabs.forEach(function (t) {
        if (t.cat && (scan.categories || []).indexOf(t.cat) === -1) return;
        var n = t.cat ? P.catCount(scan, t.cat) : null;
        items +=
          '<a class="nav-item' + (activeTab === t.key ? " active" : "") + '" href="' + (t.cat ? "#/scan/" + scan.id + "/" + t.key : t.href) + '">' +
          icon(t.icon, 17) + "<span>" + t.label + "</span>" +
          (n !== null ? '<span class="count">' + n + "</span>" : "") + "</a>";
      });
      scanNav =
        '<div class="nav"><div class="nav-label">This scan</div>' + items + "</div>";
    }

    var optional = health.optional || {};
    var optLine =
      optional.pillow === false || optional.pypdf === false
        ? '<div class="version-line"><span class="dot">●</span><span>Optional extras missing</span></div>'
        : "";

    app.innerHTML =
      '<div class="shell">' +
      '<aside class="sidebar">' +
      '<button class="brand" type="button" id="brand-home" aria-label="Prune home">' +
      '<span class="brand-mark">' + icon("leaf", 22) + "</span>" +
      '<span><span class="brand-name">Prune</span><span class="brand-sub" style="display:block">Declutter · privately</span></span>' +
      "</button>" +
      '<nav class="nav" aria-label="Main"><div class="nav-label">Workspace</div>' + nav + "</nav>" +
      scanNav +
      '<div class="sidebar-foot">' +
      '<div class="privacy-pill">' + icon("shield", 17) + "<div><strong>100% on your PC</strong>No uploads, no account, no telemetry.</div></div>" +
      '<div class="version-line"><span>Prune v' + esc(version) + "</span><span>local only</span></div>" +
      optLine +
      "</div></aside>" +
      '<main class="main" id="main">' + mainHtml + "</main>" +
      "</div>" +
      '<div id="selection-root"></div>';

    var brand = document.getElementById("brand-home");
    if (brand) brand.addEventListener("click", function () { P.navigate("/"); });
    P.renderSelectionBar();
  };

  P.pageHeader = function pageHeader(opts) {
    return (
      '<div class="hero">' +
      '<span class="eyebrow' + (opts.plain ? " plain" : "") + '">' + esc(opts.eyebrow || "") + "</span>" +
      '<h1 class="hero-title">' + opts.title + "</h1>" +
      (opts.lead ? '<p class="lead">' + opts.lead + "</p>" : "") +
      "</div>"
    );
  };

  P.emptyState = function emptyState(opts) {
    return (
      '<div class="empty">' +
      '<div class="empty-icon' + (opts.good ? " good" : "") + '">' + icon(opts.icon || "check", 24) + "</div>" +
      "<h3>" + esc(opts.title) + "</h3>" +
      "<p>" + (opts.text || "") + "</p>" +
      (opts.actionHtml || "") +
      "</div>"
    );
  };
})();
