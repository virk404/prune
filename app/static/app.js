/* Prune — hash router + boot. */
(function () {
  "use strict";

  var P = window.P;
  var routeSeq = 0;

  function parseHash() {
    var raw = String(location.hash || "").replace(/^#\/?/, "");
    var parts;
    try {
      parts = raw.split("/").filter(Boolean).map(decodeURIComponent);
    } catch (err) {
      parts = raw.split("/").filter(Boolean);
    }
    if (!parts.length) return { name: "home", parts: [] };
    if (parts[0] === "quarantine") return { name: "quarantine", parts: parts };
    if (parts[0] === "scan" && parts[1]) {
      var tab = parts[2] || "overview";
      if (["overview", "files", "photos", "leaks", "inbox"].indexOf(tab) === -1) tab = "overview";
      return { name: "scan", id: parts[1], tab: tab, parts: parts };
    }
    return { name: "home", parts: [] };
  }

  P.refreshView = function refreshView() {
    var r = P.state.route || {};
    if (r.name === "scan" && P.state.scan) {
      P.renderScanView(r.tab || "overview");
    } else {
      P.renderRoute();
    }
  };

  P.renderRoute = async function renderRoute() {
    if (!P.state.booted) return;
    var token = ++routeSeq;
    var route = parseHash();
    P.state.route = route;
    P.state.selection.clear();

    if (route.name === "home") {
      document.title = "Prune — clean up your digital life, privately";
      P.renderHome();
      return;
    }

    if (route.name === "quarantine") {
      document.title = "Quarantine · Prune";
      P.renderShell("quarantine", '<div class="empty" style="margin-top:40px"><div class="empty-icon">' + icon("quarantine", 24) + "</div><h3>Loading quarantine…</h3></div>");
      await P.renderQuarantine();
      return;
    }

    if (route.name === "scan") {
      var scan = P.state.scan;
      if (!scan || scan.id !== route.id) {
        try {
          scan = await P.api("GET", "/api/scan/" + encodeURIComponent(route.id));
        } catch (err) {
          if (token !== routeSeq) return;
          P.toast(err.message || "Scan not found", { type: "error" });
          P.navigate("/");
          return;
        }
        if (token !== routeSeq) return;
        P.state.scan = scan;
      }
      P.state.route = route;
      document.title = P.scanLabel(scan) + " · Prune";
      P.renderScanView(route.tab || "overview");
    }
  };

  async function boot() {
    var app = document.getElementById("app");
    try {
      var results = await Promise.all([
        P.api("GET", "/api/health"),
        P.api("GET", "/api/fs"),
        P.api("GET", "/api/scans").catch(function () { return { scans: [] }; })
      ]);
      P.state.health = results[0];
      P.state.fs = results[1];
      P.state.scans = results[2].scans || [];
      P.initHome();
      P.state.booted = true;
    } catch (err) {
      if (app) {
        app.innerHTML =
          '<div style="min-height:100vh;display:grid;place-items:center;padding:24px">' +
          '<div class="card pad-lg" style="max-width:520px;text-align:center">' +
          '<div class="empty-icon" style="margin:0 auto 14px;color:var(--coral)">' + icon("alert", 24) + "</div>" +
          '<h1 class="page-title" style="font-size:24px">Prune could not reach its local server</h1>' +
          '<p class="page-sub" style="margin:8px auto 18px">' + P.esc(err.message || String(err)) + " Make sure <code>Prune.cmd</code> is still running, then reload this page.</p>" +
          '<button class="btn primary" type="button" onclick="location.reload()">' + icon("refresh", 16) + "Reload</button>" +
          "</div></div>";
      }
      return;
    }

    window.addEventListener("hashchange", function () {
      window.scrollTo(0, 0);
      P.renderRoute();
    });
    P.renderRoute();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
