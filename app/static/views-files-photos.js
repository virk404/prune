/* Prune — Files and Photos views. */
(function () {
  "use strict";

  var P = window.P;
  var esc = P.esc;
  var icon = window.icon;

  function statPill(ic, value, label, cls) {
    return '<span class="stat-pill ' + (cls || "") + '">' + icon(ic, 15) + "<b>" + esc(value) + "</b><span>" + esc(label) + "</span></span>";
  }

  function selectButton(ids, label) {
    if (!ids.length) return "";
    return '<button class="btn ghost sm select-group" type="button" data-ids="' + esc(ids.join(",")) + '">' + icon("check", 14) + esc(label) + "</button>";
  }

  function toggleOne(id, on, checkbox) {
    if (on) P.state.selection.add(id);
    else P.state.selection.delete(id);
    var row = checkbox.closest("[data-row]");
    if (row) row.classList.toggle("selected", !!on);
    P.renderSelectionBar();
  }

  function bindChecks(root) {
    (root || document).querySelectorAll(".item-check").forEach(function (cb) {
      cb.addEventListener("change", function () {
        toggleOne(cb.dataset.id, cb.checked, cb);
      });
    });
    (root || document).querySelectorAll(".select-group").forEach(function (btn) {
      btn.addEventListener("click", function () {
        (btn.dataset.ids || "").split(",").filter(Boolean).forEach(function (id) {
          if (P.itemById(id) && P.isSelectable(P.itemById(id))) P.state.selection.add(id);
        });
        P.refreshView();
      });
    });
  }
  P.bindChecks = bindChecks;
  P.statPill = statPill;
  P.selectButton = selectButton;

  // ================================================================== FILES

  function fileRow(item) {
    var selectable = P.isSelectable(item);
    var checked = selectable && P.state.selection.has(item.id);
    var inactive = item.status !== "active" && !item.keep;
    var note = "";
    if (item.keep) note = "not selected";
    else if (item.action === "quarantine" && item.status === "active") note = item.safe ? "safe win" : "review";
    var slot = "";
    if (item.keep) slot = '<span style="color:var(--accent);display:inline-flex" title="Suggested keep">' + icon("lock", 15) + "</span>";
    else if (selectable) slot = '<input class="check item-check" type="checkbox" data-id="' + esc(item.id) + '"' + (checked ? " checked" : "") + ' aria-label="Select ' + esc(item.title) + '">';
    return (
      '<div class="item-row' + (item.keep ? " keep-row" : "") + (inactive ? " inactive" : "") + (checked ? " selected" : "") + '" data-row="' + esc(item.id) + '">' +
      '<div class="check-slot">' + slot + "</div>" +
      P.itemGlyph(item) +
      '<div class="item-main"><div class="item-title"><span class="t">' + esc(item.title) + "</span>" +
      (item.keep ? '<span class="badge-keep">' + icon("lock", 11) + "Suggested keep</span>" : "") +
      P.statusFlag(item) + "</div>" +
      '<div class="item-path" title="' + esc(item.path) + '">' + esc(item.path) + "</div>" +
      '<div class="item-reason">' + esc(item.reason) + "</div></div>" +
      '<div class="item-side"><span class="item-size">' + esc(item.is_dir ? "folder" : P.bytes(item.size)) + "</span>" +
      (note ? '<span class="item-note">' + esc(note) + "</span>" : "") + "</div></div>"
    );
  }

  function filesHtml(scan) {
    var info = (scan.category_summary || {}).files || {};
    var items = scan.items || [];
    var fileItems = items.filter(function (i) { return i.category === "files"; });

    if (!info.assessed) {
      return (
        '<div class="view-intro"><div><h2 class="section-title">Files</h2><p class="section-sub">Duplicate files, large files, old installers and empty folders.</p></div></div>' +
        P.emptyState({ icon: "files", title: "File check did not run", text: (info.error || "Start a new scan to look for duplicate and large files."), actionHtml: '<a class="btn primary" href="#/">Back to scan builder</a>' })
      );
    }

    var strip =
      statPill("copy", P.count(info.duplicate_groups || 0), "duplicate groups", "green") +
      statPill("hardDrive", P.bytes(info.duplicate_bytes || 0), "in extra copies", "green") +
      statPill("box", P.count(info.large_count || 0), "large files ≥ 100 MB", "violet") +
      statPill("clock", P.count(info.installer_count || 0), "old installers", "amber") +
      statPill("folder", P.count(info.empty_folder_count || 0), "empty folders");

    var safeIds = fileItems.filter(function (i) { return P.isSelectable(i) && i.safe; }).map(function (i) { return i.id; });
    var intro =
      '<div class="view-intro"><div><h2 class="section-title">' + icon("files", 18) + "Files</h2>" +
      '<p class="section-sub">Exact duplicates are proven with SHA-256. Prune suggests the oldest copy to keep and never selects it for you.</p></div>' +
      '<div class="view-actions">' + selectButton(safeIds, "Select all safe files") + "</div></div>" +
      '<div class="stat-strip">' + strip + "</div>";

    if (!fileItems.length) {
      return intro + P.emptyState({ icon: "checkCircle", good: true, title: "No file clutter found", text: "Nothing duplicated, oversized, outdated or empty turned up in these folders. That is a tidy drive." });
    }

    var html = intro;
    var dupes = fileItems.filter(function (i) { return i.kind === "duplicate_file"; });
    var groups = {};
    dupes.forEach(function (i) {
      var key = i.group || i.id;
      (groups[key] = groups[key] || []).push(i);
    });
    var groupList = Object.keys(groups).map(function (k) { return groups[k]; });
    groupList.sort(function (a, b) {
      var ba = (a[0].details && a[0].details.group_reclaimable) || 0;
      var bb = (b[0].details && b[0].details.group_reclaimable) || 0;
      return bb - ba;
    });

    if (groupList.length) {
      var totalBytes = groupList.reduce(function (s, g) { return s + ((g[0].details && g[0].details.group_reclaimable) || 0); }, 0);
      html +=
        '<section class="group-section"><div class="group-section-head"><div class="group-section-title">' + icon("copy", 17) + "Duplicate groups" +
        '<span class="n">' + groupList.length + '</span></div><div class="group-section-meta">' + esc(P.bytes(totalBytes)) + " reclaimable</div></div>";
      groupList.forEach(function (group) {
        var keep = group.find(function (i) { return i.keep; }) || group[0];
        var removable = group.filter(function (i) { return !i.keep; });
        var extraBytes = removable.reduce(function (s, i) { return s + (i.reclaimable || 0); }, 0);
        var activeIds = removable.filter(function (i) { return P.isSelectable(i); }).map(function (i) { return i.id; });
        var ordered = [keep].concat(removable);
        html +=
          '<div class="group-card"><div class="group-head">' +
          '<div class="group-head-title">' + icon("files", 16) + '<span class="name" title="' + esc(keep.path) + '">' + esc(keep.title) + "</span></div>" +
          '<div class="group-head-meta" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><span>' + group.length + " copies · <b>" + esc(P.bytes(extraBytes)) + "</b> reclaimable</span>" +
          selectButton(activeIds, "Select extras") + "</div></div>" +
          '<div class="item-list">' + ordered.map(fileRow).join("") + "</div></div>";
      });
      html += "</section>";
    }

    var others = [
      { kind: "large_file", title: "Large files", icon: "box", desc: "Over 100 MB — worth a look, but you decide. Nothing is selected for you." },
      { kind: "old_installer", title: "Old installers", icon: "clock", desc: "Setup files older than 180 days. You probably do not need them again." },
      { kind: "empty_folder", title: "Empty folders", icon: "folder", desc: "Folders with no files anywhere inside them. Safe to tidy up." }
    ];
    others.forEach(function (def) {
      var list = fileItems.filter(function (i) { return i.kind === def.kind; });
      if (!list.length) return;
      var bytes = list.reduce(function (s, i) { return s + (i.reclaimable || 0); }, 0);
      var ids = list.filter(function (i) { return P.isSelectable(i); }).map(function (i) { return i.id; });
      html +=
        '<section class="group-section"><div class="group-section-head"><div class="group-section-title">' + icon(def.icon, 17) + esc(def.title) +
        '<span class="n">' + list.length + '</span></div><div class="group-section-meta">' + esc(def.desc) + "</div></div>" +
        '<div class="group-card"><div class="group-head"><div class="group-head-title">' + icon(def.icon, 16) + '<span class="name">' + esc(def.title) + " in this scan</span></div>" +
        '<div class="group-head-meta" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><span>' + (bytes > 0 ? "<b>" + esc(P.bytes(bytes)) + "</b> if removed" : list.length + " folder(s)") + "</span>" + selectButton(ids, "Select all") + "</div></div>" +
        '<div class="item-list">' + list.map(fileRow).join("") + "</div></div></section>";
    });

    return html;
  }

  function filesBind() {
    bindChecks();
  }

  P.filesView = { html: filesHtml, bind: filesBind };

  // ================================================================== PHOTOS

  function photoTile(scan, item, flagHtml) {
    var selectable = P.isSelectable(item);
    var checked = selectable && P.state.selection.has(item.id);
    var inactive = item.status !== "active" && !item.keep;
    var d = item.details || {};
    var dims = d.width && d.height ? d.width + "×" + d.height : "";
    var slot = "";
    if (selectable) slot = '<input class="check item-check" type="checkbox" data-id="' + esc(item.id) + '"' + (checked ? " checked" : "") + ' aria-label="Select ' + esc(item.title) + '">';
    else if (item.keep) slot = '<span style="color:var(--accent);background:rgba(8,20,11,.8);border-radius:7px;padding:4px;display:inline-flex">' + icon("lock", 13) + "</span>";
    var src = "/api/scan/" + encodeURIComponent(scan.id) + "/thumb/" + encodeURIComponent(item.id);
    return (
      '<div class="photo-tile' + (item.keep ? " keep-tile" : "") + (inactive ? " inactive" : "") + (checked ? " selected" : "") + '" data-row="' + esc(item.id) + '">' +
      '<div class="photo-frame">' +
      '<img loading="lazy" src="' + src + '" alt="Preview of ' + esc(item.title) + '">' +
      '<div class="tile-check">' + slot + "</div>" +
      '<div class="tile-flag">' + (flagHtml || "") + "</div></div>" +
      '<div class="photo-info"><div class="photo-name" title="' + esc(item.path) + '">' + esc(item.title) + "</div>" +
      '<div class="photo-meta">' + esc([dims, P.bytes(item.size)].filter(Boolean).join(" · ")) + "</div>" +
      '<div class="photo-reason' + (item.kind === "blurry_photo" ? " warn" : "") + '">' + esc(item.reason) + "</div>" +
      (item.status !== "active" ? '<div style="margin-top:4px">' + P.statusFlag(item) + "</div>" : "") +
      "</div></div>"
    );
  }

  function photosHtml(scan) {
    var info = (scan.category_summary || {}).photos || {};
    var items = (scan.items || []).filter(function (i) { return i.category === "photos"; });
    var introHead = '<div class="view-intro"><div><h2 class="section-title">' + icon("photos", 18) + "Photos</h2>";

    if (!info.assessed) {
      var note = (scan.notes || []).find(function (n) { return /Pillow/i.test(n); }) || "The photo scan was skipped.";
      return (
        introHead + '<p class="section-sub">Exact and near-duplicate shots, plus blurry photos.</p></div></div>' +
        P.emptyState({ icon: "photos", title: "Photo scan skipped", text: esc(note) + " Everything else in Prune works without it.", actionHtml: '<a class="btn primary" href="#/">Back to scan builder</a>' })
      );
    }

    var strip =
      statPill("camera", P.count(info.photos_scanned || 0), "photos checked", "blue") +
      statPill("copy", P.count(info.duplicate_groups || 0), "duplicate groups", "green") +
      statPill("hardDrive", P.bytes(info.duplicate_bytes || 0), "in extra copies", "green") +
      statPill("eyeOff", P.count(info.blurry_count || 0), "blurry shots", "amber");

    var safeIds = items.filter(function (i) { return P.isSelectable(i) && i.safe; }).map(function (i) { return i.id; });
    var html =
      introHead + '<p class="section-sub">Perceptual hashing groups shots that look alike. Prune suggests keeping the sharpest, highest-resolution copy; near-duplicates are only auto-safe when they are nearly identical.</p></div>' +
      '<div class="view-actions">' + selectButton(safeIds, "Select safe photo extras") + "</div></div>" +
      '<div class="stat-strip">' + strip + "</div>";

    if (!items.length) {
      return html + P.emptyState({ icon: "checkCircle", good: true, title: "No photo clutter found", text: P.count(info.photos_scanned || 0) + " photos checked — no duplicate groups and no blurry shots stood out." });
    }

    var groups = {};
    items.filter(function (i) { return i.kind === "photo_duplicate" || i.kind === "photo_similar"; }).forEach(function (i) {
      var key = i.group || i.id;
      (groups[key] = groups[key] || []).push(i);
    });
    var groupList = Object.keys(groups).map(function (k) { return groups[k]; });
    groupList.sort(function (a, b) {
      var sa = a.reduce(function (s, i) { return s + (i.reclaimable || 0); }, 0);
      var sb = b.reduce(function (s, i) { return s + (i.reclaimable || 0); }, 0);
      return sb - sa;
    });

    groupList.forEach(function (group, idx) {
      var keep = group.find(function (i) { return i.keep; }) || group[0];
      var removable = group.filter(function (i) { return !i.keep; });
      var extraBytes = removable.reduce(function (s, i) { return s + (i.reclaimable || 0); }, 0);
      var activeIds = removable.filter(function (i) { return P.isSelectable(i) && i.safe; }).map(function (i) { return i.id; });
      var ordered = [keep].concat(removable);
      html +=
        '<section class="group-section"><div class="group-card"><div class="group-head">' +
        '<div class="group-head-title">' + icon("photos", 16) + '<span class="name" title="' + esc(keep.path) + '">Group ' + (idx + 1) + " · keep " + esc(keep.title) + "</span></div>" +
        '<div class="group-head-meta" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><span>' + group.length + " copies · <b>" + esc(P.bytes(extraBytes)) + "</b> reclaimable</span>" + selectButton(activeIds, "Select safe extras") + "</div></div>" +
        '<div style="padding:12px"><div class="photo-grid">' +
        ordered.map(function (i) {
          var flag = i.keep ? '<span class="badge-keep">' + icon("lock", 11) + " Keep</span>" : "";
          return photoTile(scan, i, flag);
        }).join("") +
        "</div></div></div></section>";
    });

    var blurry = items.filter(function (i) { return i.kind === "blurry_photo"; });
    if (blurry.length) {
      var blurIds = blurry.filter(function (i) { return P.isSelectable(i); }).map(function (i) { return i.id; });
      html +=
        '<section class="group-section"><div class="group-section-head"><div class="group-section-title">' + icon("eyeOff", 17) + "Blurry shots — review before removing" +
        '<span class="n">' + blurry.length + '</span></div><div class="group-section-meta">' + selectButton(blurIds, "Select all blurry") + "</div></div>" +
        '<div class="card-note amber" style="margin-bottom:12px">' + icon("alert", 16) + "<div><strong>Soft does not always mean bad.</strong> Prune flags photos with low edge detail; artistic or night shots can land here. Look at each one before choosing.</div></div>" +
        '<div class="photo-grid">' +
        blurry.map(function (i) {
          return photoTile(scan, i, '<span class="badge-keep" style="color:#f5cf75;border-color:var(--amber-line);background:rgba(22,15,3,.86)">Blurry</span>');
        }).join("") +
        "</div></section>";
    }

    return html;
  }

  function photosBind() {
    bindChecks();
    document.querySelectorAll(".photo-frame img").forEach(function (img) {
      img.addEventListener("error", function () {
        var frame = img.closest(".photo-frame");
        if (frame) frame.classList.add("no-thumb");
        img.style.display = "none";
      });
    });
  }

  P.photosView = { html: photosHtml, bind: photosBind };
})();
