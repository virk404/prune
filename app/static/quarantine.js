/* Prune — Quarantine view: batches with one-click and per-item restore. */
(function () {
  "use strict";

  var P = window.P;
  var esc = P.esc;
  var icon = window.icon;

  function batchCard(m) {
    var items = m.items || [];
    var remaining = m.remaining || 0;
    var restoredCount = items.length - remaining;
    var allDone = remaining === 0;
    var bytes = items.reduce(function (s, i) { return s + (i.restored_at ? 0 : (i.reclaimable || i.size || 0)); }, 0);

    var rows = items.map(function (it) {
      var done = !!it.restored_at;
      return (
        '<div class="q-item' + (done ? " done" : "") + '">' +
        '<span style="color:' + (done ? "var(--blue)" : "var(--amber)") + ';display:inline-flex">' + icon(done ? "restore" : "box", 14) + "</span>" +
        '<span class="p" title="' + esc(it.original_path) + '">' + esc(it.original_path) + "</span>" +
        '<span class="size">' + esc(it.is_dir ? "folder" : P.bytes(it.reclaimable || it.size || 0)) + "</span>" +
        (done
          ? '<span class="chip blue" style="padding:1px 7px;font-size:10.5px">restored</span>'
          : '<button class="btn ghost sm" type="button" data-restore-item="' + esc(it.item_id) + '" data-qid="' + esc(m.id) + '" style="padding:4px 9px;font-size:11.5px">' + icon("restore", 12) + "Restore</button>") +
        "</div>"
      );
    }).join("");

    return (
      '<article class="card q-card" data-qid="' + esc(m.id) + '">' +
      '<div class="q-head">' +
      '<span class="cat-icon ' + (allDone ? "blue" : "amber") + '" style="width:36px;height:36px;border-radius:10px">' + icon(allDone ? "checkCircle" : "quarantine", 18) + "</span>" +
      '<div class="q-main"><div class="q-title"><span class="q-id">' + esc(m.id) + "</span>" +
      (allDone ? '<span class="chip green">' + icon("check", 12) + "Fully restored</span>" : '<span class="chip amber">' + icon("box", 12) + esc(P.plural(remaining, "item")) + " inside</span>") +
      (restoredCount > 0 && !allDone ? '<span class="chip blue">' + esc(restoredCount) + " restored</span>" : "") +
      "</div>" +
      '<div class="q-sub">Moved ' + esc(P.dateLabel(m.created_at)) + " · " + esc(P.plural(items.length, "item")) +
      (bytes > 0 ? " · " + esc(P.bytes(bytes)) + " reclaimable" : "") +
      (m.scan_id ? " · scan " + esc(m.scan_id) : "") + "</div></div>" +
      '<div class="q-actions">' +
      (allDone
        ? '<a class="btn ghost sm" href="' + (m.scan_id ? "#/scan/" + encodeURIComponent(m.scan_id) : "#/") + '">' + icon("arrowRight", 14) + "Open scan</a>"
        : '<button class="btn primary sm" type="button" data-restore-all="' + esc(m.id) + '">' + icon("restore", 15) + "Restore " + (remaining === items.length ? "all" : "remaining " + remaining) + "</button>") +
      "</div></div>" +
      '<div class="q-items">' + rows + "</div></article>"
    );
  }

  P.renderQuarantine = async function renderQuarantine() {
    var manifests = [];
    var failed = "";
    try {
      var data = await P.api("GET", "/api/quarantine");
      manifests = data.manifests || [];
    } catch (err) {
      failed = err.message || String(err);
    }

    var remainingItems = manifests.reduce(function (s, m) { return s + (m.remaining || 0); }, 0);
    var remainingBytes = manifests.reduce(function (s, m) { return s + (m.bytes || 0); }, 0);

    var head =
      '<div class="hero" style="padding-bottom:22px"><span class="eyebrow">Safety net</span>' +
      '<h1 class="page-title" style="font-size:clamp(32px,4vw,44px);margin-top:12px">Quarantine</h1>' +
      '<p class="lead">Every batch you moved is kept here with a manifest. Put anything back where it came from with one click — nothing is ever deleted for you.</p></div>';

    var note =
      '<div class="card-note" style="margin-bottom:18px">' + icon("lock", 17) +
      "<div><strong>Where is it?</strong> Quarantined items live inside Prune's local state folder under <code>quarantine/</code>, each in its own batch folder with a <code>manifest.json</code>. Restoring puts each item back at its exact original path.</div></div>";

    var body;
    if (failed) {
      body = P.emptyState({ icon: "alert", title: "Could not load quarantine", text: esc(failed), actionHtml: '<button class="btn primary" type="button" id="q-retry">' + icon("refresh", 16) + "Try again</button>" });
    } else if (!manifests.length) {
      body = P.emptyState({
        icon: "quarantine",
        title: "Quarantine is empty",
        text: "Nothing has been moved. When you quarantine duplicate files or other clutter from a scan, the batch lands here with a one-click restore.",
        actionHtml: '<a class="btn primary" href="#/">' + icon("scan", 16) + "Start a scan</a>"
      });
    } else {
      var strip =
        '<div class="stat-strip">' +
        P.statPill("quarantine", P.count(manifests.length), "batches", "green") +
        P.statPill("box", P.count(remainingItems), "items still inside", "amber") +
        P.statPill("hardDrive", P.bytes(remainingBytes), "reclaimable", "green") +
        "</div>";
      body = strip + manifests.map(batchCard).join("");
    }

    P.renderShell("quarantine", head + note + body);

    var retry = document.getElementById("q-retry");
    if (retry) retry.addEventListener("click", function () { P.renderRoute(); });
    document.querySelectorAll("[data-restore-all]").forEach(function (btn) {
      btn.addEventListener("click", function () { P.undoQuarantine(btn.dataset.restoreAll); });
    });
    document.querySelectorAll("[data-restore-item]").forEach(function (btn) {
      btn.addEventListener("click", function () { P.undoQuarantine(btn.dataset.qid, [btn.dataset.restoreItem]); });
    });
  };
})();
