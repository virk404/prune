/* Prune — Leaky files and Inbox views. */
(function () {
  "use strict";

  var P = window.P;
  var esc = P.esc;
  var icon = window.icon;

  // ================================================================== LEAKS

  function findingRow(f) {
    return (
      '<div class="finding"><div class="finding-label"><span class="sev-dot ' + esc(f.severity || "low") + '"></span>' + esc(f.label) + "</div>" +
      '<div class="finding-value">' + esc(f.value) + "</div></div>"
    );
  }

  function leakCard(scan, item) {
    var d = item.details || {};
    var findings = d.findings || [];
    var hidden = d.hidden || [];
    var cleaned = d.cleaned;
    var sev = d.severity || "medium";
    var sevChip = sev === "high"
      ? '<span class="chip red">' + icon("alert", 12) + "High risk</span>"
      : '<span class="chip amber">' + icon("alert", 12) + "Medium risk</span>";

    var body = "";
    if (findings.length) {
      body += '<div class="finding-list">' + findings.map(findingRow).join("") + "</div>";
    }
    if (hidden.length) {
      body +=
        '<div class="hidden-box"><div class="hidden-title">' + icon("eyeOff", 14) + "Hidden inside</div>" +
        hidden.map(function (h) {
          var state = h.auto_removed ? "Removed in cleaned copy" : "Stays in cleaned copy";
          return '<div class="hidden-item"><b>' + esc(h.label) + "</b> — " + esc(h.detail) + '<span class="hidden-state">' + esc(state) + "</span></div>";
        }).join("") + "</div>";
    }
    if (cleaned) {
      body +=
        '<div class="cleaned-result">' + icon("checkCircle", 15) + "<span>Cleaned copy saved:</span>" +
        '<span class="path" title="' + esc(cleaned.path) + '">' + esc(cleaned.path) + "</span></div>";
    }

    var action = "";
    if (cleaned) {
      action = '<span class="chip green">' + icon("shield", 12) + "Original untouched</span>";
    } else if (d.cleanable) {
      action = '<button class="btn primary sm clean-btn" type="button" data-clean="' + esc(item.id) + '">' + icon("wand", 15) + "Save cleaned copy</button>";
    } else {
      action = '<span class="chip amber">' + icon("alert", 12) + "Needs manual cleanup</span>";
    }

    var foot =
      '<div class="leak-foot"><div class="clean-note">' + esc(d.clean_note || "") + "</div>" + action + "</div>";

    return (
      '<article class="card leak-card" data-leak="' + esc(item.id) + '">' +
      '<div class="leak-head">' + P.itemGlyph(item) +
      '<div class="leak-head-main"><div class="leak-title-row"><span class="leak-title">' + esc(item.title) + "</span>" + sevChip +
      '<span class="chip mono">' + esc(d.format || "file") + "</span>" +
      (hidden.length ? '<span class="chip amber">' + icon("eyeOff", 12) + esc(P.plural(hidden.length, "hidden item")) + "</span>" : "") +
      P.statusFlag(item) + "</div>" +
      '<div class="leak-path" title="' + esc(item.path) + '">' + esc(item.path) + " · " + esc(P.bytes(item.size)) + "</div></div>" +
      '<div class="leak-tags">' + (cleaned ? '<span class="chip green">' + icon("check", 12) + "Cleaned copy ready</span>" : d.cleanable ? '<span class="chip">' + icon("wand", 12) + "Cleanable</span>" : "") + "</div></div>" +
      '<div class="leak-body">' + body + foot + "</div></article>"
    );
  }

  function leaksHtml(scan) {
    var info = (scan.category_summary || {}).leaks || {};
    var items = (scan.items || []).filter(function (i) { return i.category === "leaks"; });
    var head =
      '<div class="view-intro"><div><h2 class="section-title">' + icon("leaks", 18) + "Leaky files</h2>" +
      '<p class="section-sub">Authors, company paths, GPS coordinates, comments and tracked changes hide inside files you share every day. Prune shows what is there and saves a cleaned copy — your original is never overwritten.</p></div></div>';

    if (!info.assessed) {
      return head + P.emptyState({ icon: "leaks", title: "Leaky-file check did not run", text: "Start a new scan to inspect PDFs, Office files and images.", actionHtml: '<a class="btn primary" href="#/">Back to scan builder</a>' });
    }

    var strip =
      P.statPill("files", P.count(info.checked_files || 0), "files checked", "blue") +
      P.statPill("alert", P.count(info.files_flagged || 0), "flagged", "red") +
      P.statPill("shield", P.count(info.risky_files || 0), "risky", "red") +
      P.statPill("eyeOff", P.count(info.hidden_files || 0), "with hidden content", "amber") +
      P.statPill("wand", P.count(info.cleanable_files || 0), "cleanable copies", "green");

    var note =
      '<div class="card-note" style="margin-bottom:18px">' + icon("shield", 17) +
      "<div><strong>Cleaning never touches the original.</strong> A cleaned copy is written to <code>state/cleaned/</code> and both files stay on your PC. Cleaned copies strip document properties and embedded metadata. PDF comment annotations and attachments are removed; Word comments and tracked changes stay in the cleaned copy, so Prune flags them for you to remove in Office.</div></div>";

    if (!items.length) {
      return head + '<div class="stat-strip">' + strip + "</div>" +
        P.emptyState({ icon: "checkCircle", good: true, title: "No leaky files found", text: P.count(info.checked_files || 0) + " documents, photos and scans checked — nothing revealing turned up." });
    }

    return (
      head + '<div class="stat-strip">' + strip + "</div>" + note +
      '<div class="leak-list">' + items.map(function (i) { return leakCard(scan, i); }).join("") + "</div>"
    );
  }

  function leaksBind() {
    var scan = P.state.scan;
    if (!scan) return;
    document.querySelectorAll("[data-clean]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var itemId = btn.dataset.clean;
        var original = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = icon("refresh", 15) + "Cleaning…";
        try {
          var res = await P.api("POST", "/api/clean", { scan_id: scan.id, item_id: itemId });
          var idx = (scan.items || []).findIndex(function (i) { return i.id === itemId; });
          if (idx !== -1) scan.items[idx] = res.item;
          P.refreshView();
          P.toast("Cleaned copy saved · original untouched", { type: "success" });
        } catch (err) {
          btn.disabled = false;
          btn.innerHTML = original;
          P.toast(err.message || String(err), { type: "error", duration: 8000 });
        }
      });
    });
  }

  P.leaksView = { html: leaksHtml, bind: leaksBind };

  // ================================================================== INBOX

  function initialOf(name, email) {
    var source = String(name || email || "?").trim();
    return (source[0] || "?").toUpperCase();
  }

  function prettyLink(url) {
    return String(url || "").replace(/^mailto:/i, "").replace(/^https?:\/\//i, "");
  }

  function newsCard(item) {
    var d = item.details || {};
    var urls = d.unsubscribe_urls || [];
    var mailtos = d.unsubscribe_mailtos || [];
    var links = "";
    urls.slice(0, 2).forEach(function (u) {
      links += '<a class="chip blue path" href="' + esc(u) + '" target="_blank" rel="noopener noreferrer nofollow" title="' + esc(u) + '">' + icon("link", 12) + esc(prettyLink(u)) + "</a>";
    });
    mailtos.slice(0, 1).forEach(function (m) {
      var href = /^mailto:/i.test(m) ? m : "mailto:" + m;
      links += '<a class="chip amber path" href="' + esc(href) + '" title="' + esc(prettyLink(m)) + '">' + icon("mailOpen", 12) + esc(prettyLink(m)) + "</a>";
    });
    if (!links) links = '<span class="small faint">No unsubscribe link found in the headers.</span>';
    return (
      '<div class="news-card"><div class="news-top">' +
      '<div class="avatar">' + esc(initialOf(d.name, d.email)) + "</div>" +
      '<div class="news-main"><div class="news-name">' + esc(item.title) +
      (d.one_click ? '<span class="chip green" title="List-Unsubscribe-Post: List-Unsubscribe=One-Click">' + icon("check", 11) + "One-click ready</span>" : "") +
      (d.newsletter_count < d.count ? '<span class="chip">' + esc(d.newsletter_count) + " of " + esc(d.count) + " bulk</span>" : "") +
      '</div><div class="news-email">' + esc(d.email) + "</div></div>" +
      '<div class="sender-count">' + esc(P.count(d.count)) + "<small>" + (d.count === 1 ? "email" : "emails") + "</small></div></div>" +
      '<div class="news-reason">' + esc(item.reason) + "</div>" +
      '<div class="news-links">' + links + "</div></div>"
    );
  }

  function inboxHtml(scan) {
    var info = (scan.category_summary || {}).inbox || {};
    var items = (scan.items || []).filter(function (i) { return i.category === "inbox"; });
    var head = '<div class="view-intro"><div><h2 class="section-title">' + icon("inbox", 18) + "Inbox</h2>";

    if (!info.assessed) {
      return (
        head + '<p class="section-sub">See who fills your inbox, and which senders you can leave.</p></div></div>' +
        P.emptyState({
          icon: "inbox",
          title: "No mailbox export in this scan",
          text: "Start a new scan and point Prune at a Gmail Takeout .mbox, an .eml file, or a folder of .eml files. Prune reads headers only — it never connects to your mail.",
          actionHtml: '<a class="btn primary" href="#/">' + icon("plus", 16) + "New scan with a mailbox</a>"
        })
      );
    }

    var strip =
      P.statPill("inbox", P.count(info.messages || 0), "emails read", "violet") +
      P.statPill("files", P.count(info.senders || 0), "senders", "blue") +
      P.statPill("mailOpen", P.count(info.newsletter_senders || 0), "newsletter senders", "amber") +
      P.statPill("eyeOff", P.count(info.newsletter_messages || 0), "bulk emails · " + Math.round((info.newsletter_share || 0) * 100) + "% of inbox", "amber") +
      P.statPill("clock", P.count(info.old_senders || 0), "quiet for a year+");

    var note =
      '<div class="card-note" style="margin-bottom:18px">' + icon("shield", 17) +
      "<div><strong>Read-only by design.</strong> Prune reads <code>From</code>, <code>Date</code> and <code>List-Unsubscribe</code> headers from your local export. It never signs in to your mailbox, sends, deletes or unsubscribes for you.</div></div>";

    var newsletters = items.filter(function (i) { return i.kind === "newsletter"; });
    var oldSenders = items.filter(function (i) { return i.kind === "old_sender"; });
    var top = info.top_senders || [];
    var maxCount = top.reduce(function (m, s) { return Math.max(m, s.count || 0); }, 1);

    var left =
      '<section class="card pad"><div class="card-head"><div><h2 class="section-title">' + icon("mailOpen", 17) + "Newsletters &amp; bulk senders</h2>" +
      '<p class="section-sub">' + (newsletters.length
        ? "Senders that include a List-Unsubscribe header. Open the link to leave their list — Prune will not do it for you."
        : "No newsletter or bulk senders were found in this export.") + "</p></div></div>" +
      (newsletters.length ? newsletters.map(newsCard).join("") : '<div class="small muted">Nothing to show here. Personal conversations are not listed as bulk mail.</div>') +
      "</section>";

    var topHtml = top.length
      ? top.map(function (s) {
          var pct = Math.max(4, Math.round(((s.count || 0) / maxCount) * 100));
          var bulk = (s.newsletter_count || 0) > 0;
          return (
            '<div class="sender-row"><div class="avatar">' + esc(initialOf(s.name, s.email)) + "</div>" +
            '<div class="sender-main"><div class="sender-name-line"><span class="sender-name">' + esc(s.name || s.email) + "</span>" +
            (bulk ? '<span class="chip amber" style="padding:1px 6px;font-size:10px">bulk</span>' : "") + "</div>" +
            '<div class="sender-email">' + esc(s.email) + "</div>" +
            '<div class="sender-bar-track"><div class="sender-bar-fill' + (bulk ? " bulk" : "") + '" style="width:' + pct + '%"></div></div></div>' +
            '<div class="sender-count">' + esc(P.count(s.count)) + "<small>" + (s.last_date ? "last " + esc(s.last_date) : "emails") + "</small></div></div>"
          );
        }).join("")
      : '<div class="small muted">No senders to rank yet.</div>';

    var oldHtml = oldSenders.length
      ? oldSenders.map(function (i) {
          var d = i.details || {};
          return (
            '<div class="sender-mini"><div class="avatar">' + esc(initialOf(d.name, d.email)) + "</div>" +
            '<div class="sender-main"><div class="sender-name-line"><span class="sender-name">' + esc(i.title) + '</span><span class="chip" style="padding:1px 6px;font-size:10px">quiet</span></div>' +
            '<div class="sender-email">' + esc(d.email) + " · " + esc(i.reason) + "</div></div>" +
            '<div class="sender-count">' + esc(P.count(d.count)) + "<small>emails</small></div></div>"
          );
        }).join("")
      : '<div class="small muted">No quiet senders yet. Prune flags senders with 3+ emails and nothing new for over a year.</div>';

    var right =
      '<div style="display:flex;flex-direction:column;gap:18px">' +
      '<section class="card pad"><div class="card-head"><div><h2 class="section-title">' + icon("star", 17) + "Top senders</h2>" +
      '<p class="section-sub">Who takes up the most room in your inbox.</p></div></div>' +
      '<div class="sender-mini-list">' + topHtml + "</div></section>" +
      '<section class="card pad"><div class="card-head"><div><h2 class="section-title">' + icon("clock", 17) + "Old senders</h2>" +
      '<p class="section-sub">You have not heard from them in over a year — probably safe to clear out.</p></div></div>' +
      '<div class="sender-mini-list">' + oldHtml + "</div></section></div>";

    return (
      head + '<p class="section-sub">A read-only look at who fills your inbox. Point Prune at a Gmail Takeout <code>.mbox</code> or a folder of <code>.eml</code> files — nothing is sent, deleted or unsubscribed.</p></div>' +
      '<div class="view-actions"><span class="chip mono">' + icon("hardDrive", 13) + esc(P.bytes(info.bytes || 0)) + "</span></div></div>" +
      '<div class="stat-strip">' + strip + "</div>" + note +
      '<div class="two-col">' + left + right + "</div>"
    );
  }

  function inboxBind() {}

  P.inboxView = { html: inboxHtml, bind: inboxBind };
})();
