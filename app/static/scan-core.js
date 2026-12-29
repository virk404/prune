/* Prune — scan shell: header, tabs, dashboard, quarantine confirm, share card. */
(function () {
  "use strict";

  var P = window.P;
  var esc = P.esc;
  var icon = window.icon;

  var TAB_LABELS = { overview: "Overview", files: "Files", photos: "Photos", leaks: "Leaky files", inbox: "Inbox" };

  P.itemGlyph = function itemGlyph(item) {
    var cls = "";
    var label = "";
    if (item.is_dir) {
      cls = "dir";
      label = "DIR";
    } else {
      var ext = (String(item.title || "").split(".").pop() || "").toUpperCase();
      if (ext.length > 4 || ext === String(item.title || "").toUpperCase()) ext = "FILE";
      label = ext;
      if (item.category === "photos" || ["JPG", "JPEG", "PNG", "WEBP", "BMP", "TIF", "TIFF"].indexOf(ext) !== -1) cls = "img";
      else if (["ZIP", "RAR", "7Z", "ISO", "GZ", "TAR"].indexOf(ext) !== -1) cls = "arc";
      else if (["EXE", "MSI", "MSIX", "MSP"].indexOf(ext) !== -1) cls = "ins";
      if (item.category === "leaks" && item.details) {
        label = ({ PDF: "PDF", Office: "DOC", JPEG: "JPG", PNG: "PNG" })[item.details.format] || label;
      }
    }
    return '<span class="file-glyph ' + cls + '">' + esc(label) + "</span>";
  };

  function statusFlag(item) {
    if (item.status === "quarantined") return '<span class="status-flag quarantined">' + icon("quarantine", 11) + "Quarantined</span>";
    if (item.status === "restored") return '<span class="status-flag restored">' + icon("restore", 11) + "Restored</span>";
    if (item.status === "cleaned") return '<span class="status-flag cleaned">' + icon("check", 11) + "Cleaned copy saved</span>";
    return "";
  }
  P.statusFlag = statusFlag;

  function scoreColor(value) {
    if (value <= 34) return "#7be08f";
    if (value <= 64) return "#f2c14e";
    return "#ff7a6b";
  }
  P.scoreColor = scoreColor;

  // ------------------------------------------------------------------ header + tabs

  function headerHtml(scan) {
    var summary = scan.summary || {};
    var cats = (scan.categories || []).map(function (c) { return TAB_LABELS[c] || c; }).join(" · ");
    var meta =
      '<span class="chip">' + icon("clock", 13) + esc(P.dateLabel(scan.created_at)) + "</span>" +
      '<span class="chip">' + icon("hardDrive", 13) + esc(P.count(summary.total_files)) + " files · " + esc(P.bytes(summary.total_bytes)) + "</span>" +
      '<span class="chip">' + icon("filter", 13) + esc(cats) + "</span>";
    if (scan.inbox_path) meta += '<span class="chip">' + icon("inbox", 13) + esc(P.baseName(scan.inbox_path)) + "</span>";
    return (
      '<div class="scan-top"><div>' +
      '<span class="eyebrow">Scan result</span>' +
      '<h1 class="page-title">' + esc(P.scanLabel(scan)) + "</h1>" +
      '<div class="scan-meta-line">' + meta + "</div></div>" +
      '<div class="scan-actions">' +
      '<a class="btn ghost sm" href="#/">' + icon("plus", 15) + "New scan</a>" +
      '<button class="btn ghost sm" id="share-result" type="button">' + icon("share", 15) + "Share result</button>" +
      '<a class="btn ghost sm" href="/api/scan/' + encodeURIComponent(scan.id) + '/report?format=md" download="prune-report-' + esc(scan.id) + '.md">' + icon("download", 15) + "Report</a>" +
      "</div></div>"
    );
  }

  function tabsHtml(scan, activeTab) {
    var html = '<a class="tab' + (activeTab === "overview" ? " active" : "") + '" href="#/scan/' + scan.id + '">' + icon("gauge", 15) + "Overview</a>";
    ["files", "photos", "leaks", "inbox"].forEach(function (cat) {
      if ((scan.categories || []).indexOf(cat) === -1) return;
      var n = P.catCount(scan, cat);
      html +=
        '<a class="tab' + (activeTab === cat ? " active" : "") + '" href="#/scan/' + scan.id + "/" + cat + '">' +
        TAB_LABELS[cat] + '<span class="tab-count">' + n + "</span></a>";
    });
    return '<nav class="tabs" aria-label="Scan views">' + html + "</nav>";
  }

  // ------------------------------------------------------------------ overview

  function categoryCards(scan) {
    var cats = scan.category_summary || {};
    var selected = scan.categories || [];
    var defs = P.CATS;
    return defs.map(function (c) {
      var info = cats[c.key];
      var chosen = selected.indexOf(c.key) !== -1;
      var assessed = !!(chosen && info && info.assessed);
      var href = chosen ? "#/scan/" + scan.id + "/" + c.key : "#/";
      var statMain = "";
      var statSmall = "";
      var sub = "";
      if (!chosen) {
        statMain = "Not scanned";
        sub = "Run a new scan with this option turned on.";
      } else if (!assessed) {
        statMain = "Not scanned";
        if (c.key === "inbox") sub = "No mailbox export was chosen. Pick an .mbox or .eml file to see sender noise.";
        else if (c.key === "photos") sub = "Pillow is not installed, so photo checks were skipped. Run Setup.cmd to add it.";
        else sub = (info && info.error) || "This check could not run on the selected folders.";
      } else if (c.key === "files") {
        if (info.items === 0) {
          statMain = "All clear";
          sub = "No duplicates, large files, old installers or empty folders.";
        } else if (info.remaining === 0) {
          statMain = "All clear";
          sub = "All " + info.items + " file findings are handled — nothing left to review here.";
        } else {
          statMain = P.bytes(info.reclaimable_bytes);
          statSmall = "reclaimable";
          sub = P.plural(info.duplicate_groups, "duplicate group") + " · " + info.large_count + " large · " + info.installer_count + " old installers · " + info.empty_folder_count + " empty folders";
        }
      } else if (c.key === "photos") {
        if (info.items === 0) {
          statMain = "All clear";
          sub = P.count(info.photos_scanned) + " photos checked — no duplicate groups or blurry shots.";
        } else if (info.remaining === 0) {
          statMain = "All clear";
          sub = "All " + info.items + " photo findings are handled — nothing left to review here.";
        } else {
          statMain = P.bytes(info.reclaimable_bytes);
          statSmall = "reclaimable";
          sub = P.count(info.photos_scanned) + " photos checked · " + P.plural(info.duplicate_groups, "duplicate group") + " · " + info.blurry_count + " blurry";
        }
      } else if (c.key === "leaks") {
        if (info.files_flagged === 0) {
          statMain = "All clear";
          sub = P.count(info.checked_files) + " files checked — no revealing metadata found.";
        } else {
          statMain = P.count(info.files_flagged);
          statSmall = info.files_flagged === 1 ? "file flagged" : "files flagged";
          sub = info.risky_files + " risky · " + info.hidden_files + " with hidden content · " + info.cleanable_files + " cleanable";
        }
      } else if (c.key === "inbox") {
        if (!info.messages) {
          statMain = "No mail";
          sub = "No messages were found in the chosen export.";
        } else {
          statMain = P.count(info.newsletter_senders);
          statSmall = info.newsletter_senders === 1 ? "newsletter sender" : "newsletter senders";
          sub = P.count(info.messages) + " emails · " + P.count(info.newsletter_messages) + " bulk · read-only";
        }
      }
      return (
        '<a class="cat-card' + (assessed ? "" : " not-assessed") + '" href="' + href + '">' +
        '<div class="cat-card-top"><span class="cat-icon ' + c.color + '">' + icon(c.icon, 19) + '</span><span class="cat-card-arrow">' + icon("arrowRight", 17) + "</span></div>" +
        '<div><div class="cat-card-name">' + esc(c.name) + "</div>" +
        '<div class="cat-card-stat">' + esc(statMain) + (statSmall ? " <small>" + esc(statSmall) + "</small>" : "") + "</div></div>" +
        '<div class="cat-card-sub">' + esc(sub) + "</div></a>"
      );
    }).join("");
  }

  function overviewHtml(scan) {
    var score = scan.score || { value: 0, verdict: "", parts: [] };
    var value = score.value || 0;
    var color = scoreColor(value);
    var r = 74;
    var circ = 2 * Math.PI * r;
    var offset = circ * (1 - value / 100);
    var parts = score.parts || [];
    var activeSafe = (scan.items || []).filter(function (i) { return i.status === "active" && i.safe && i.action === "quarantine"; });
    var safeBytes = activeSafe.reduce(function (s, i) { return s + (i.reclaimable || 0); }, 0);
    var activeQuarantined = (scan.items || []).filter(function (i) { return i.status === "quarantined"; }).length;
    var cleaned = (scan.items || []).filter(function (i) { return i.status === "cleaned"; }).length;

    var ring =
      '<div class="ring-wrap"><svg class="ring" viewBox="0 0 184 184" role="img" aria-label="Digital Clutter Score ' + value + ' out of 100, ' + esc(score.verdict) + '">' +
      '<circle class="ring-track" cx="92" cy="92" r="' + r + '"/>' +
      '<circle class="ring-value" cx="92" cy="92" r="' + r + '" transform="rotate(-90 92 92)" stroke="' + color + '" stroke-dasharray="' + circ.toFixed(2) + '" stroke-dashoffset="' + offset.toFixed(2) + '" style="' + (value === 0 ? "opacity:0;" : "") + 'filter:drop-shadow(0 0 10px ' + color + '44)"/>' +
      "</svg>" +
      '<div class="ring-center"><div class="ring-num" style="color:' + color + '">' + value + '</div><div class="ring-den">OUT OF 100</div></div></div>';

    var scoreCard =
      '<section class="card score-card" aria-label="Digital Clutter Score">' + ring +
      '<div class="score-verdict">' + esc(score.verdict) + "</div>" +
      '<div class="score-caption">' + (parts.length ? "Higher means more clutter — " + parts.length + " of 4 areas checked" : "Nothing was assessed in this scan") + "</div>" +
      '<div class="score-scale"><span><b>Spotless</b> 0</span><span>Tidy 35</span><span>Cluttered 55</span><span><b>Hoarder</b> 100</span></div>' +
      "</section>";

    var breakdown = parts.length
      ? parts.map(function (p) {
          var pct = p.max ? Math.min(100, (p.points / p.max) * 100) : 0;
          var cls = pct >= 75 ? " hot" : pct >= 50 ? " warm" : "";
          return (
            '<div class="bar-row"><div class="bar-label">' + esc(p.label) + "</div>" +
            '<div class="bar-track"><div class="bar-fill' + cls + '" style="width:' + pct.toFixed(1) + '%"></div></div>' +
            '<div class="bar-points"><b>' + esc(p.points) + "</b> / " + esc(p.max) + "</div>" +
            '<div class="bar-detail">' + esc(p.detail) + "</div></div>"
          );
        }).join("")
      : '<div class="small muted">No areas were assessed. Pick at least one check when starting a scan.</div>';

    var reclaim =
      '<section class="card reclaim-card">' +
      '<div class="reclaim-top"><div>' +
      '<div class="label">Reclaimable space</div>' +
      '<div class="reclaim-big accent">' + esc(P.bytes(scan.summary.reclaimable_bytes)) + "</div>" +
      '<div class="reclaim-sub">' +
      (scan.summary.reclaimable_count
        ? "still to review, across " + esc(P.plural(scan.summary.reclaimable_count, "item")) + ". Nothing is touched until you say so."
        : "nothing left to quarantine. Rescan any time to see what is still clutter.") +
      (activeQuarantined ? " · " + esc(P.plural(activeQuarantined, "item")) + " in quarantine" : "") +
      (cleaned ? " · " + cleaned + (cleaned === 1 ? " cleaned copy" : " cleaned copies") + " saved" : "") +
      "</div></div>" +
      '<div class="reclaim-actions">' +
      '<button class="btn primary" id="safe-wins" type="button"' + (activeSafe.length ? "" : " disabled") + ">" + icon("quarantine", 17) +
      (activeSafe.length ? "Quarantine " + esc(P.plural(activeSafe.length, "safe win")) + " · " + esc(P.bytes(safeBytes)) : "No safe wins left") + "</button>" +
      '<button class="btn ghost" id="rescan-btn" type="button">' + icon("refresh", 15) + "Rescan these folders</button>" +
      "</div></div>" +
      '<div class="breakdown"><div class="breakdown-head"><h2 class="section-title">Score breakdown</h2><span class="small faint">points earned / available</span></div>' +
      breakdown + "</div></section>";

    var dash = '<div class="dash-grid">' + scoreCard + reclaim + "</div>";
    var cards = '<div class="cat-grid" aria-label="Findings by category">' + categoryCards(scan) + "</div>";

    var wins = (scan.items || [])
      .filter(function (i) { return i.status === "active" && i.action === "quarantine" && (i.reclaimable || 0) > 0 && !i.keep; })
      .sort(function (a, b) { return (b.reclaimable || 0) - (a.reclaimable || 0); })
      .slice(0, 5);
    var winsHtml = wins.length
      ? wins.map(function (i) {
          return (
            '<a class="biggest-row" href="#/scan/' + scan.id + "/" + i.category + '">' + P.itemGlyph(i) +
            '<div class="biggest-main"><div class="biggest-title">' + esc(i.title) + '</div><div class="biggest-sub">' + esc(P.kindLabel(i.kind)) + " · " + esc(P.baseName(i.path ? i.path.split(/[\\/]/).slice(-2, -1)[0] || "" : "")) + (i.safe ? " · safe win" : " · review") + "</div></div>" +
            '<div class="biggest-size">' + esc(P.bytes(i.reclaimable)) + "</div></a>"
          );
        }).join("")
      : '<div class="small muted" style="padding:8px 0">No more space to reclaim from the suggested items. ' + (cleaned ? "Leaky files can still be cleaned from their tab." : "") + "</div>";

    var notes = [];
    notes.push("The score is a transparent 0–100 sum of the areas checked. It is a nudge, not a judgement.");
    notes.push("Reclaimable counts exact copies, large files, old installers and safe photo extras. Review-only items are never counted.");
    notes.push("The score and totals update as you act: quarantine something and they drop; undo it and they return.");
    (scan.notes || []).forEach(function (n) { notes.push(n); });

    var lower =
      '<div class="dash-lower">' +
      '<section class="card pad"><div class="card-head"><div><h2 class="section-title">' + icon("sparkles", 17) + "Biggest wins</h2>" +
      '<p class="section-sub">The largest reclaimable items in this scan. Click one to review it.</p></div></div>' +
      '<div class="biggest-list">' + winsHtml + "</div></section>" +
      '<section class="card pad"><div class="card-head"><div><h2 class="section-title">' + icon("info", 17) + "How Prune reads this</h2>" +
      '<p class="section-sub">Every point on the score has a reason you can check.</p></div></div>' +
      '<ul class="notes-list">' + notes.map(function (n) { return "<li>" + icon("check", 13) + "<span>" + esc(n) + "</span></li>"; }).join("") + "</ul>" +
      ((scan.errors || []).length
        ? '<div class="card-note red" style="margin-top:12px">' + icon("alert", 16) + "<div><strong>Some items could not be read.</strong> " + esc(scan.errors.slice(0, 3).join(" · ")) + (scan.errors.length > 3 ? " (+" + (scan.errors.length - 3) + " more)" : "") + "</div></div>"
        : "") +
      '<div class="scan-id-line" style="margin-top:14px"><span>Scan ID</span><code>' + esc(scan.id) + "</code><span>· saved locally in state/scans</span></div>" +
      "</section></div>";

    return dash + cards + lower;
  }

  function bindOverview() {
    var scan = P.state.scan;
    if (!scan) return;
    var safeBtn = document.getElementById("safe-wins");
    if (safeBtn) {
      safeBtn.addEventListener("click", function () {
        var ids = (scan.items || [])
          .filter(function (i) { return i.status === "active" && i.safe && i.action === "quarantine"; })
          .map(function (i) { return i.id; });
        P.openQuarantineConfirm(ids);
      });
    }
    var rescan = document.getElementById("rescan-btn");
    if (rescan) rescan.addEventListener("click", P.rescanCurrent);
  }

  // ------------------------------------------------------------------ render entry

  P.renderScanView = function renderScanView(tab) {
    var scan = P.state.scan;
    if (!scan) return;
    if (!tab || !TAB_LABELS[tab]) tab = "overview";
    if (tab !== "overview" && (scan.categories || []).indexOf(tab) === -1) {
      P.navigate("/scan/" + scan.id);
      return;
    }
    var content = "";
    var bind = null;
    if (tab === "overview") {
      content = overviewHtml(scan);
      bind = bindOverview;
    } else if (tab === "files" && P.filesView) {
      content = P.filesView.html(scan);
      bind = P.filesView.bind;
    } else if (tab === "photos" && P.photosView) {
      content = P.photosView.html(scan);
      bind = P.photosView.bind;
    } else if (tab === "leaks" && P.leaksView) {
      content = P.leaksView.html(scan);
      bind = P.leaksView.bind;
    } else if (tab === "inbox" && P.inboxView) {
      content = P.inboxView.html(scan);
      bind = P.inboxView.bind;
    }
    P.renderShell("scan", headerHtml(scan) + tabsHtml(scan, tab) + content);
    var shareBtn = document.getElementById("share-result");
    if (shareBtn) shareBtn.addEventListener("click", openShareModal);
    if (bind) bind();
    P.pruneSelection();
    P.renderSelectionBar();
  };

  // ------------------------------------------------------------------ quarantine + restore + rescan

  P.openQuarantineConfirm = function openQuarantineConfirm(ids) {
    var scan = P.state.scan;
    if (!scan) return;
    var items = (scan.items || []).filter(function (i) { return ids.indexOf(i.id) !== -1 && P.isSelectable(i); });
    if (!items.length) {
      P.toast("Those items have already been handled.", { type: "error" });
      return;
    }
    var total = items.reduce(function (s, i) { return s + (i.reclaimable || 0); }, 0);
    var folders = items.filter(function (i) { return i.is_dir; }).length;
    var shown = items.slice(0, 12);
    var body =
      '<div class="confirm-summary">' +
      '<span class="chip green">' + icon("quarantine", 13) + esc(P.plural(items.length, "item")) + "</span>" +
      (total > 0 ? '<span class="chip">' + icon("hardDrive", 13) + esc(P.bytes(total)) + " reclaimable</span>" : "") +
      (folders > 0 ? '<span class="chip">' + icon("folder", 13) + esc(P.plural(folders, "empty folder")) + "</span>" : "") +
      "</div>" +
      '<div class="confirm-list">' +
      shown.map(function (i) {
        return '<div class="confirm-item">' + P.itemGlyph(i) + '<span class="name">' + esc(i.title) + '</span><span class="kind">' + esc(P.kindLabel(i.kind)) + '</span><span class="size">' + esc(i.is_dir ? "folder" : P.bytes(i.size)) + "</span></div>";
      }).join("") +
      (items.length > shown.length ? '<div class="confirm-item"><span class="name faint">…and ' + (items.length - shown.length) + " more</span></div>" : "") +
      "</div>" +
      '<div class="card-note">' + icon("lock", 17) + "<div><strong>Nothing is deleted.</strong> Items move into Prune's quarantine folder with a manifest. You can undo this whole batch from the Quarantine tab — or from the toast that appears right after.</div></div>";
    P.openModal({
      title: "Quarantine " + P.plural(items.length, "item") + "?",
      sub: "They will be moved out of your folders. You can put everything back with one click.",
      bodyHtml: body,
      footHtml:
        '<button class="btn ghost" type="button" data-close="1">Cancel</button>' +
        '<button class="btn primary" id="confirm-quarantine" type="button">' + icon("quarantine", 16) + "Move to quarantine</button>",
      onMount: function (root) {
        root.querySelector("#confirm-quarantine").addEventListener("click", function () {
          P.quarantineItems(items.map(function (i) { return i.id; }));
        });
      }
    });
  };

  P.quarantineItems = async function quarantineItems(ids) {
    var scan = P.state.scan;
    if (!scan) return;
    P.closeModal();
    try {
      var res = await P.api("POST", "/api/quarantine", { scan_id: scan.id, item_ids: ids });
      await P.refreshScan(scan.id);
      await P.refreshScans();
      P.state.selection.clear();
      if (P.renderRoute) P.renderRoute();
      var msg = "Moved " + P.plural(res.count, "item") + " to quarantine" + (res.bytes ? " · " + P.bytes(res.bytes) + " reclaimable" : "");
      P.toast(msg, {
        type: "success",
        actionLabel: "Undo",
        onAction: function () { P.undoQuarantine(res.id); }
      });
      if (res.errors && res.errors.length) {
        P.toast(res.errors[0] + (res.errors.length > 1 ? " (+" + (res.errors.length - 1) + " more)" : ""), { type: "error", duration: 8000 });
      }
    } catch (err) {
      P.toast(err.message || String(err), { type: "error" });
    }
  };

  P.undoQuarantine = async function undoQuarantine(qid, itemIds) {
    try {
      var body = { quarantine_id: qid };
      if (itemIds && itemIds.length) body.item_ids = itemIds;
      var res = await P.api("POST", "/api/restore", body);
      await P.refreshScans();
      if (P.state.scan) {
        try { await P.refreshScan(P.state.scan.id); } catch (err) { /* scan may have been removed */ }
      }
      if (P.renderRoute) P.renderRoute();
      P.toast("Restored " + P.plural(res.restored_count, "item") + " to the original location" + (res.remaining ? " · " + res.remaining + " still in quarantine" : ""), { type: "success" });
      if (res.errors && res.errors.length) {
        P.toast(res.errors[0] + (res.errors.length > 1 ? " (+" + (res.errors.length - 1) + " more)" : ""), { type: "error", duration: 8000 });
      }
    } catch (err) {
      P.toast(err.message || String(err), { type: "error" });
    }
  };

  P.rescanCurrent = async function rescanCurrent() {
    var scan = P.state.scan;
    if (!scan) return;
    P.showBusy("Rescanning…", "Same folders, fresh look. Nothing is uploaded.", ["Reading folders", "Hashing duplicates", "Looking at photos", "Checking hidden metadata", "Reading inbox headers", "Scoring clutter"]);
    try {
      var fresh = await P.api("POST", "/api/scan", {
        roots: scan.roots || [],
        categories: scan.categories || null,
        inbox_path: scan.inbox_path || null
      });
      await P.refreshScans();
      P.hideBusy();
      P.state.scan = fresh;
      P.state.selection.clear();
      P.toast("Fresh scan ready — " + fresh.score.value + "/100 · " + fresh.score.verdict, { type: "success" });
      if (location.hash === "#/scan/" + fresh.id) { if (P.renderRoute) P.renderRoute(); }
      else location.hash = "/scan/" + fresh.id;
    } catch (err) {
      P.hideBusy();
      P.toast(err.message || String(err), { type: "error", duration: 8000 });
    }
  };

  // ------------------------------------------------------------------ share card

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawShareCard(scan) {
    // 1280x640: works as an in-app share image and as GitHub's 1280x640 social preview.
    var W = 1280, H = 640, M = 64;
    var canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    var ctx = canvas.getContext("2d");
    var score = scan.score || { value: 0, verdict: "", parts: [] };
    var value = score.value || 0;
    var color = scoreColor(value);
    var summary = scan.summary || {};
    var cats = scan.category_summary || {};
    var sans = '"Segoe UI Variable Display", "Segoe UI", system-ui, sans-serif';
    var mono = '"Cascadia Code", Consolas, "SFMono-Regular", monospace';

    // background
    ctx.fillStyle = "#0b0f13";
    ctx.fillRect(0, 0, W, H);
    var g1 = ctx.createRadialGradient(130, 0, 10, 130, 0, 660);
    g1.addColorStop(0, "rgba(123,224,143,0.18)");
    g1.addColorStop(1, "rgba(123,224,143,0)");
    ctx.fillStyle = g1;
    ctx.fillRect(0, 0, W, H);
    var g2 = ctx.createRadialGradient(1230, 640, 10, 1230, 640, 600);
    g2.addColorStop(0, "rgba(107,184,255,0.11)");
    g2.addColorStop(1, "rgba(107,184,255,0)");
    ctx.fillStyle = g2;
    ctx.fillRect(0, 0, W, H);

    // brand
    roundRect(ctx, M, 42, 46, 46, 13);
    ctx.fillStyle = "rgba(123,224,143,0.14)";
    ctx.fill();
    ctx.strokeStyle = "rgba(123,224,143,0.32)";
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = "#7be08f";
    ctx.beginPath();
    ctx.moveTo(M + 11, 76);
    ctx.quadraticCurveTo(M + 12, 55, M + 35, 52);
    ctx.quadraticCurveTo(M + 35, 75, M + 14, 77);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "#0b0f13";
    ctx.lineWidth = 2.4;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(M + 8, 80);
    ctx.quadraticCurveTo(M + 16, 68, M + 28, 60);
    ctx.stroke();
    ctx.fillStyle = "#eef1f3";
    ctx.font = "700 31px " + sans;
    ctx.textBaseline = "middle";
    ctx.fillText("Prune", M + 60, 64);
    ctx.fillStyle = "#8f9aa5";
    ctx.font = "600 16px " + sans;
    ctx.textAlign = "right";
    ctx.fillText("Clean up your digital life. Privately.", W - M, 64);
    ctx.textAlign = "left";

    // divider
    ctx.strokeStyle = "rgba(255,255,255,0.08)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(M, 112);
    ctx.lineTo(W - M, 112);
    ctx.stroke();

    // ring
    var cx = 262, cy = 344, rad = 136;
    ctx.lineWidth = 23;
    ctx.strokeStyle = "rgba(255,255,255,0.075)";
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, Math.PI * 2);
    ctx.stroke();
    if (value > 0) {
      ctx.strokeStyle = color;
      ctx.lineCap = "round";
      ctx.shadowColor = color + "55";
      ctx.shadowBlur = 24;
      ctx.beginPath();
      ctx.arc(cx, cy, rad, -Math.PI / 2, -Math.PI / 2 + (Math.PI * 2 * value) / 100);
      ctx.stroke();
      ctx.shadowBlur = 0;
    }
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = color;
    ctx.font = "700 114px " + mono;
    ctx.fillText(String(value), cx, cy - 8);
    ctx.fillStyle = "#7b8792";
    ctx.font = "600 17px " + mono;
    ctx.fillText("OUT OF 100", cx, cy + 66);
    ctx.fillStyle = "#a6b1bb";
    ctx.font = "600 21px " + sans;
    ctx.fillText("Digital Clutter Score", cx, 526);
    ctx.fillStyle = "#6f7a85";
    ctx.font = "500 15px " + sans;
    ctx.fillText("Higher means more clutter", cx, 554);
    ctx.textAlign = "left";

    // right column
    var x = 486;
    ctx.fillStyle = "#7be08f";
    ctx.font = "700 16px " + sans;
    if ("letterSpacing" in ctx) ctx.letterSpacing = "3px";
    ctx.fillText("MY DIGITAL CLUTTER SCORE", x, 156);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
    ctx.fillStyle = "#eef1f3";
    ctx.font = "700 56px " + sans;
    ctx.fillText(score.verdict || "", x, 214);
    ctx.fillStyle = "#8f9aa5";
    ctx.font = "500 19px " + sans;
    ctx.fillText("I scanned my folders locally — nothing was uploaded.", x, 260);

    ctx.strokeStyle = "rgba(255,255,255,0.07)";
    ctx.beginPath();
    ctx.moveTo(x, 290);
    ctx.lineTo(W - M, 290);
    ctx.stroke();

    ctx.fillStyle = "#8f9aa5";
    ctx.font = "700 14px " + sans;
    if ("letterSpacing" in ctx) ctx.letterSpacing = "2.5px";
    ctx.fillText("RECLAIMABLE SPACE", x, 326);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
    ctx.fillStyle = "#7be08f";
    ctx.font = "700 74px " + mono;
    ctx.fillText(P.bytes(summary.reclaimable_bytes || 0), x - 3, 388);

    ctx.fillStyle = "#8f9aa5";
    ctx.font = "700 13px " + sans;
    if ("letterSpacing" in ctx) ctx.letterSpacing = "2px";
    ctx.fillText("ITEMS TO REVIEW", x, 448);
    ctx.fillText("FILES SCANNED", x + 260, 448);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
    ctx.fillStyle = "#eef1f3";
    ctx.font = "700 36px " + mono;
    ctx.fillText(P.count(summary.reclaimable_count || 0), x, 490);
    ctx.fillText(P.count(summary.total_files || 0), x + 260, 490);

    // mini stats line
    var bits = [];
    if (cats.files && cats.files.assessed) bits.push(P.plural(cats.files.duplicate_groups || 0, "duplicate group"));
    if (cats.photos && cats.photos.assessed) bits.push(P.plural(cats.photos.duplicate_removable || 0, "extra photo"));
    if (cats.leaks && cats.leaks.assessed) bits.push(P.plural(cats.leaks.files_flagged || 0, "leaky file"));
    if (cats.inbox && cats.inbox.assessed) bits.push(P.plural(cats.inbox.newsletter_messages || 0, "bulk email"));
    ctx.fillStyle = "#a6b1bb";
    ctx.font = "500 19px " + sans;
    var line = bits.join("  ·  ");
    var maxW = W - M - x;
    while (ctx.measureText(line).width > maxW && line.length > 10) line = line.slice(0, -2);
    if (line !== bits.join("  ·  ")) line = line.replace(/[\s·]+$/, "") + "…";
    ctx.fillText(line, x, 546);

    // footer
    ctx.strokeStyle = "rgba(255,255,255,0.08)";
    ctx.beginPath();
    ctx.moveTo(M, 586);
    ctx.lineTo(W - M, 586);
    ctx.stroke();
    ctx.fillStyle = "#7be08f";
    ctx.font = "600 16px " + mono;
    ctx.fillText("github.com/virk404/prune", M, 612);
    ctx.fillStyle = "#7b8792";
    ctx.font = "500 16px " + sans;
    ctx.textAlign = "right";
    ctx.fillText("No uploads  ·  No AI  ·  No account", W - M, 612);
    ctx.textAlign = "left";
    return canvas;
  }

  function openShareModal() {
    var scan = P.state.scan;
    if (!scan) return;
    var canvas = drawShareCard(scan);
    P.openModal({
      title: "Share your result",
      sub: "Rendered right here in your browser. The card shows only totals — never file names or paths.",
      wide: false,
      bodyHtml: '<div class="share-preview" id="share-preview"></div><div class="share-tip">Save the PNG and post it wherever you like. That is the only place it goes.</div>',
      footHtml:
        '<button class="btn ghost" type="button" data-close="1">Close</button>' +
        '<button class="btn primary" id="download-share" type="button">' + icon("download", 16) + "Download PNG</button>",
      onMount: function (root) {
        var host = root.querySelector("#share-preview");
        host.appendChild(canvas);
        root.querySelector("#download-share").addEventListener("click", function () {
          canvas.toBlob(function (blob) {
            if (!blob) return;
            var url = URL.createObjectURL(blob);
            var a = document.createElement("a");
            a.href = url;
            a.download = "prune-score-" + scan.score.value + ".png";
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
            P.toast("Share card saved as " + a.download, { type: "success" });
          }, "image/png");
        });
      }
    });
  }

  P.openShareModal = openShareModal;
})();
