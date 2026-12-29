/* Prune — home view: scan builder, folder browser, recent scans. */
(function () {
  "use strict";

  var P = window.P;
  var esc = P.esc;
  var icon = window.icon;

  var CATS = [
    { key: "files", name: "Files", icon: "files", color: "green", desc: "Duplicate files, large files, old installers, empty folders" },
    { key: "photos", name: "Photos", icon: "photos", color: "blue", desc: "Exact and near-duplicate shots, blurry photos" },
    { key: "leaks", name: "Leaky files", icon: "leaks", color: "red", desc: "Hidden metadata in PDFs, Office files and images" },
    { key: "inbox", name: "Inbox", icon: "inbox", color: "violet", desc: "Top senders and newsletters from an .mbox or .eml export" }
  ];

  function normPath(p) {
    return String(p || "").trim().replace(/^"|"$/g, "").replace(/\//g, "\\").replace(/\\+$/, "").toLowerCase();
  }

  P.initHome = function initHome() {
    var fs = P.state.fs;
    if (!fs || P.state.home._inited) return;
    P.state.home.folders = (fs.defaults || []).map(function (d) {
      return { label: d.label, path: d.path, exists: !!d.exists, checked: !!d.exists };
    });
    if (fs.demo_inbox) P.state.home.inbox = fs.demo_inbox;
    P.state.home._inited = true;
  };

  function selectedRoots() {
    var h = P.state.home;
    var roots = h.folders.filter(function (f) { return f.checked && f.exists; }).map(function (f) { return f.path; });
    h.custom.forEach(function (p) {
      if (!roots.some(function (r) { return normPath(r) === normPath(p); })) roots.push(p);
    });
    return roots;
  }

  function addFolder(raw) {
    var h = P.state.home;
    var path = String(raw || "").trim().replace(/^"|"$/g, "");
    if (!path) return false;
    h.error = "";
    var match = h.folders.find(function (f) { return normPath(f.path) === normPath(path); });
    if (match) {
      if (!match.exists) {
        h.error = "That folder does not exist on this PC.";
        return false;
      }
      match.checked = true;
      return true;
    }
    if (!h.custom.some(function (p) { return normPath(p) === normPath(path); })) h.custom.push(path);
    return true;
  }

  function renderFolderList() {
    var h = P.state.home;
    var html = h.folders.map(function (f, i) {
      return (
        '<button class="folder-option' + (f.checked && f.exists ? " selected" : "") + (f.exists ? "" : " missing") + '" type="button" data-folder="' + i + '"' + (f.exists ? "" : " disabled") + ">" +
        '<span class="folder-icon">' + icon("folder", 19) + "</span>" +
        '<span class="folder-text"><span class="folder-name">' + esc(f.label) + "</span>" +
        '<span class="folder-path" style="display:block">' + esc(f.path) + (f.exists ? "" : " — not found") + "</span></span>" +
        '<span class="folder-check">' + icon("check", 12) + "</span></button>"
      );
    }).join("");
    if (h.custom.length) {
      html +=
        '<div class="folder-custom">' +
        h.custom.map(function (p, i) {
          return '<span class="chip chip-mono" title="' + esc(p) + '">' + icon("folder", 13) + '<span class="path-text">' + esc(p) + '</span><button class="chip-remove" type="button" data-remove-custom="' + i + '" aria-label="Remove folder">' + icon("x", 12) + "</button></span>";
        }).join("") +
        "</div>";
    }
    return html;
  }

  function renderHome() {
    var h = P.state.home;
    P.initHome();
    var health = P.state.health || {};
    var optional = health.optional || {};
    var roots = selectedRoots();
    var catKeys = CATS.filter(function (c) { return h.cats[c.key]; }).map(function (c) { return c.key; });
    var inboxPath = h.inbox.trim();

    var folderHtml =
      '<div class="builder-col">' +
      '<div class="builder-col-title"><span class="step-num">1</span>Where should Prune look?</div>' +
      '<div class="folder-list" id="folder-list">' + renderFolderList() + "</div>" +
      '<div class="custom-folder-row">' +
      '<input class="input mono" id="custom-path" type="text" placeholder="Or paste a folder path…" autocomplete="off" spellcheck="false" aria-label="Folder path">' +
      '<button class="btn ghost" id="add-path" type="button">Add</button>' +
      '<button class="btn ghost" id="browse-folder" type="button" title="Browse folders">' + icon("folderOpen", 16) + "<span>Browse</span></button>" +
      "</div></div>";

    var catsHtml =
      '<div class="builder-col">' +
      '<div class="builder-col-title"><span class="step-num">2</span>What should Prune check?</div>' +
      '<div class="cat-list">' +
      CATS.map(function (c) {
        var on = !!h.cats[c.key];
        var desc = c.desc;
        if (c.key === "photos" && optional.pillow === false) desc = "Needs Pillow (optional) — skipped for now";
        if (c.key === "leaks" && optional.pypdf === false) desc = "Hidden metadata in Office & images; PDF clean needs pypdf";
        return (
          '<button class="cat-option' + (on ? " selected" : "") + '" type="button" data-cat="' + c.key + '" aria-pressed="' + on + '">' +
          '<span class="cat-icon ' + c.color + '">' + icon(c.icon, 18) + "</span>" +
          '<span style="min-width:0;flex:1"><span class="cat-title-row"><span class="cat-name">' + esc(c.name) + '</span><span class="folder-check">' + icon("check", 11) + "</span></span>" +
          '<span class="cat-desc" style="display:block">' + esc(desc) + "</span></span></button>"
        );
      }).join("") +
      "</div>" +
      (h.cats.inbox
        ? '<div class="inbox-field"><div class="label">Mailbox export (optional for other checks)</div>' +
          '<div class="inbox-row"><input class="input mono" id="inbox-path" type="text" value="' + esc(h.inbox) + '" placeholder="C:\\Users\\you\\Downloads\\Gmail-Takeout.mbox" autocomplete="off" spellcheck="false" aria-label="Mailbox path">' +
          '<button class="btn ghost" id="browse-inbox" type="button">' + icon("mailOpen", 16) + "<span>Pick</span></button></div>" +
          '<div class="inbox-hint">' + (inboxPath
            ? "Read-only. Prune reads sender and header lines only — nothing is sent, deleted or unsubscribed."
            : "No mailbox picked yet — the Inbox check will be skipped unless you choose an .mbox, .eml or folder of them.") + "</div></div>"
        : "") +
      "</div>";

    var builderSummary =
      "<strong>" + esc(P.plural(roots.length, "folder")) + "</strong> · " + esc(P.plural(catKeys.length, "check")) +
      (h.cats.inbox && inboxPath ? ' · <span class="mono" style="font-size:11.5px">' + esc(P.baseName(inboxPath)) + "</span>" : "");

    var builder =
      '<section class="card scan-builder" aria-label="New scan">' +
      '<div class="builder-grid">' + folderHtml + catsHtml + "</div>" +
      '<div class="builder-foot">' +
      '<div class="builder-summary">' + icon("sparkles", 16) + "<span>" + builderSummary + "</span></div>" +
      '<button class="btn primary lg" id="start-scan" type="button">' + icon("scan", 18) + "<span>Scan for clutter</span></button>" +
      "</div>" +
      (h.error ? '<div class="form-error" role="alert">' + esc(h.error) + "</div>" : "") +
      "</section>";

    var values =
      '<div class="value-grid">' +
      '<div class="value-card"><span class="cat-icon green v-icon">' + icon("quarantine", 18) + "</span><div><div class=\"value-title\">Never deletes anything</div><div class=\"value-text\">Selected clutter moves to a quarantine folder with one-click undo. Your originals stay intact.</div></div></div>" +
      '<div class="value-card"><span class="cat-icon blue v-icon">' + icon("lock", 18) + "</span><div><div class=\"value-title\">Nothing leaves your PC</div><div class=\"value-text\">No account, no cloud, no uploads, no telemetry. The app only listens on 127.0.0.1.</div></div></div>" +
      '<div class="value-card"><span class="cat-icon violet v-icon">' + icon("cpu", 18) + "</span><div><div class=\"value-title\">No AI, no guessing</div><div class=\"value-text\">Every finding shows its reason — SHA-256 hashes, perceptual distance, metadata fields. You decide.</div></div></div>" +
      "</div>";

    var recent = "";
    var scans = P.state.scans || [];
    if (scans.length) {
      recent =
        '<section class="recent"><div class="card-head" style="margin-bottom:0"><div><h2 class="section-title">' + icon("clock", 17) + "Recent scans</h2>" +
        '<p class="section-sub">Pick up where you left off. Scans and quarantine live only in Prune\'s local state folder.</p></div></div>' +
        '<div class="recent-list">' +
        scans.slice(0, 6).map(function (s) {
          var cls = s.score <= 34 ? "cool" : s.score <= 64 ? "warm" : "hot";
          var cats = (s.categories || []).map(function (c) { return (CATS.find(function (x) { return x.key === c; }) || {}).name || c; }).join(" · ");
          return (
            '<a class="scan-row" href="#/scan/' + encodeURIComponent(s.id) + '">' +
            '<span class="scan-row-score ' + cls + '">' + esc(s.score) + "<small>/100</small></span>" +
            '<span class="scan-row-main"><span class="scan-row-title" style="display:block">' + esc(P.scanLabel(s)) + "</span>" +
            '<span class="scan-row-sub" style="display:block">' + esc(P.dateLabel(s.created_at)) + " · " + esc(cats) + " · " + esc(P.count(s.total_files)) + " files</span></span>" +
            '<span class="scan-row-side"><span class="scan-row-bytes">' + esc(P.bytes(s.reclaimable_bytes)) + "</span><small>" + esc(P.plural(s.reclaimable_count, "item")) + " to review</small></span>" +
            "</a>"
          );
        }).join("") +
        "</div></section>";
    }

    var main =
      '<div class="hero">' +
      '<span class="eyebrow">Local-first digital decluttering</span>' +
      '<h1 class="hero-title">Clean up your digital life. <span class="grad">Privately.</span></h1>' +
      '<p class="lead">Prune finds duplicate files, photo clutter, leaky documents and inbox noise — then helps you tidy up with a quarantine you can undo. No uploads, no AI, no account.</p>' +
      "</div>" +
      builder + values + recent;

    P.renderShell("home", main);
    bindHome();
  }

  function bindHome() {
    var h = P.state.home;
    document.querySelectorAll("[data-folder]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var f = h.folders[Number(btn.dataset.folder)];
        if (!f || !f.exists) return;
        f.checked = !f.checked;
        h.error = "";
        renderHome();
      });
    });
    document.querySelectorAll("[data-cat]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.dataset.cat;
        h.cats[key] = !h.cats[key];
        h.error = "";
        renderHome();
      });
    });
    document.querySelectorAll("[data-remove-custom]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        h.custom.splice(Number(btn.dataset.removeCustom), 1);
        h.error = "";
        renderHome();
      });
    });
    var customInput = document.getElementById("custom-path");
    var addBtn = document.getElementById("add-path");
    function submitCustom() {
      if (addFolder(customInput.value)) renderHome();
      else renderHome();
    }
    if (addBtn) addBtn.addEventListener("click", submitCustom);
    if (customInput) {
      customInput.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter") { ev.preventDefault(); submitCustom(); }
      });
    }
    var browseBtn = document.getElementById("browse-folder");
    if (browseBtn) {
      browseBtn.addEventListener("click", function () {
        openBrowser({
          mode: "folder",
          onPick: function (path) {
            if (addFolder(path)) renderHome();
          }
        });
      });
    }
    var inboxInput = document.getElementById("inbox-path");
    if (inboxInput) {
      inboxInput.addEventListener("input", function () {
        h.inbox = inboxInput.value;
        h.error = "";
      });
      inboxInput.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter") { ev.preventDefault(); renderHome(); }
      });
    }
    var browseInbox = document.getElementById("browse-inbox");
    if (browseInbox) {
      browseInbox.addEventListener("click", function () {
        openBrowser({
          mode: "mail",
          onPick: function (path) {
            h.inbox = path;
            h.error = "";
            renderHome();
          }
        });
      });
    }
    var startBtn = document.getElementById("start-scan");
    if (startBtn) startBtn.addEventListener("click", startScan);
  }

  async function startScan() {
    var h = P.state.home;
    h.inbox = (document.getElementById("inbox-path") || {}).value !== undefined ? document.getElementById("inbox-path").value : h.inbox;
    var roots = selectedRoots();
    var cats = CATS.filter(function (c) { return h.cats[c.key]; }).map(function (c) { return c.key; });
    var inboxPath = h.inbox.trim();
    if (!cats.length) {
      h.error = "Pick at least one thing to check.";
      renderHome();
      return;
    }
    if (!roots.length && !(h.cats.inbox && inboxPath)) {
      h.error = "Choose at least one folder to scan — or pick a mailbox export for an inbox-only scan.";
      renderHome();
      return;
    }
    h.error = "";
    var steps = ["Reading folders", "Hashing duplicates", "Looking at photos", "Checking hidden metadata", "Reading inbox headers", "Scoring clutter"];
    P.showBusy("Scanning your folders…", "Read-only until you choose to act. Nothing leaves this PC.", steps);
    try {
      var scan = await P.api("POST", "/api/scan", {
        roots: roots,
        categories: cats,
        inbox_path: h.cats.inbox && inboxPath ? inboxPath : null
      });
      await P.refreshScans();
      P.hideBusy();
      P.state.scan = scan;
      P.state.selection.clear();
      P.toast("Scan complete — " + scan.score.value + "/100 · " + scan.score.verdict, { type: "success" });
      P.navigate("/scan/" + scan.id);
    } catch (err) {
      P.hideBusy();
      h.error = err.message || String(err);
      renderHome();
      P.toast(h.error, { type: "error" });
    }
  }

  // ------------------------------------------------------------------ folder / mail browser

  function openBrowser(opts) {
    var mode = opts.mode || "folder";
    var current = null;
    var loading = false;

    P.openModal({
      title: mode === "mail" ? "Choose a mailbox export" : "Choose a folder",
      sub: mode === "mail"
        ? "Pick a Gmail Takeout <code>.mbox</code>, an <code>.eml</code> file, or a folder containing them. Prune only reads headers."
        : "Browse this PC. Prune scans the folder you choose and never uploads anything.",
      bodyHtml: '<div id="browse-body"><div class="browse-empty">Loading…</div></div>',
      footHtml:
        '<button class="btn ghost" type="button" data-close="1">Cancel</button>' +
        '<button class="btn primary" id="browse-pick" type="button" disabled>' + icon("check", 16) + (mode === "mail" ? "Use this folder" : "Select this folder") + "</button>",
      onMount: function (root) {
        var pick = root.querySelector("#browse-pick");
        pick.addEventListener("click", function () {
          if (!current) return;
          var picked = current.path;
          P.closeModal();
          opts.onPick(picked);
        });
      }
    });

    function draw() {
      var body = document.getElementById("browse-body");
      var pick = document.getElementById("browse-pick");
      if (!body || !current) return;
      if (pick) pick.disabled = false;
      var rows = "";
      if (current.parent) {
        rows += '<button class="browse-item" type="button" data-up="1">' + icon("arrowLeft", 16) + '<span class="b-name">.. up one level</span></button>';
      }
      current.dirs.forEach(function (d) {
        rows += '<button class="browse-item" type="button" data-dir="' + esc(d.path) + '">' + icon("folder", 17) + '<span class="b-name">' + esc(d.name) + "</span></button>";
      });
      if (mode === "mail") {
        current.mail_files.forEach(function (f) {
          rows += '<button class="browse-item mail" type="button" data-mail="' + esc(f.path) + '">' + icon("inbox", 17) + '<span class="b-name">' + esc(f.name) + '</span><span class="b-size">' + esc(P.bytes(f.size)) + "</span></button>";
        });
      }
      if (!current.dirs.length && !(mode === "mail" && current.mail_files.length) && !current.parent) {
        rows += '<div class="browse-empty">This folder has no subfolders' + (mode === "mail" ? " and no .mbox/.eml files" : "") + ".</div>";
      }
      body.innerHTML =
        '<div class="browse-path">' + icon("folderOpen", 15) + "<span>" + esc(current.path) + "</span></div>" +
        '<div class="browse-list">' + rows + "</div>" +
        '<div class="browse-hint">' + (mode === "mail"
          ? "Click a .mbox or .eml file to use it. Or open the folder that holds your .eml files and select the folder."
          : "Open a folder to look inside, or select the folder shown above.") + "</div>";

      body.querySelectorAll("[data-dir]").forEach(function (btn) {
        btn.addEventListener("click", function () { load(btn.dataset.dir); });
      });
      body.querySelectorAll("[data-mail]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var picked = btn.dataset.mail;
          P.closeModal();
          opts.onPick(picked);
        });
      });
      var up = body.querySelector("[data-up]");
      if (up) up.addEventListener("click", function () { load(current.parent); });
    }

    async function load(path) {
      if (loading) return;
      loading = true;
      var body = document.getElementById("browse-body");
      if (body && !current) body.innerHTML = '<div class="browse-empty">Loading…</div>';
      try {
        var data = await P.api("GET", "/api/browse" + (path ? "?path=" + encodeURIComponent(path) : ""));
        current = data;
        loading = false;
        draw();
      } catch (err) {
        loading = false;
        if (body) {
          body.innerHTML =
            '<div class="browse-path">' + icon("folderOpen", 15) + "<span>" + esc(path || "") + "</span></div>" +
            '<div class="browse-empty" style="color:#ffb3ab">' + esc(err.message || String(err)) + "</div>";
        }
      }
    }

    load(opts.start || "");
  }

  P.openBrowser = openBrowser;
  P.renderHome = renderHome;
  P.CATS = CATS;
})();
