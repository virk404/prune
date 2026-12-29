#!/usr/bin/env node
/* Record the README demo (scan -> score 85 -> quarantine safe wins -> undo) as frames.
 *
 *   node tools/capture_demo_gif.js <baseUrl> <framesDir>
 *
 * Drives a real headless Microsoft Edge / Google Chrome over the DevTools protocol,
 * with a throwaway profile. No npm packages. Writes JPEG frames + frames.json into
 * <framesDir>; tools/assemble_gif.py turns them into docs/screenshots/demo.gif.
 *
 * Only ever point this at a demo server (PRUNE_DEMO_HOME=%PUBLIC%\PruneDemo with its
 * own PRUNE_STATE_DIR). Every file it scans is synthetic.
 *
 * Needs Node.js 22+ (built-in WebSocket / fetch).
 */
"use strict";

const { spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const BASE = (process.argv[2] || "http://127.0.0.1:8798").replace(/\/+$/, "");
const OUT_DIR = process.argv[3] || path.join(__dirname, "..", "demo", "gif-frames");
const VIEW_W = 1280;
const VIEW_H = 840;

const CANDIDATES = [
  process.env.BROWSER,
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
  "msedge",
  "google-chrome",
  "chromium",
].filter(Boolean);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function findBrowser() {
  for (const candidate of CANDIDATES) {
    if (path.isAbsolute(candidate)) {
      if (fs.existsSync(candidate)) return candidate;
    } else {
      for (const dir of (process.env.PATH || "").split(path.delimiter)) {
        const full = path.join(dir, candidate + (process.platform === "win32" ? ".exe" : ""));
        if (fs.existsSync(full)) return full;
      }
    }
  }
  return null;
}

async function getJson(url) {
  for (let i = 0; i < 80; i++) {
    try {
      const res = await fetch(url);
      return await res.json();
    } catch (err) {
      await sleep(250);
    }
  }
  throw new Error("Could not reach " + url);
}

// Small visible pointer + click ripple so viewers can follow what is being clicked.
// Lives only in the captured browser tab; it is not part of the app.
const CURSOR_JS = `(() => {
  if (document.getElementById("__demo-cursor")) return true;
  const style = document.createElement("style");
  style.textContent =
    "#__demo-cursor{position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;width:26px;height:26px;" +
    "transform:translate(-60px,-60px);transition:transform .42s cubic-bezier(.22,.8,.25,1);" +
    "filter:drop-shadow(0 3px 4px rgba(0,0,0,.55));will-change:transform}" +
    "#__demo-cursor svg{display:block}";
  document.head.appendChild(style);
  const el = document.createElement("div");
  el.id = "__demo-cursor";
  el.innerHTML = '<svg width="26" height="26" viewBox="0 0 26 26"><path d="M5 3l15.5 8.2-7.2 1.7-3.6 6.6z" fill="#ffffff" stroke="#0b0f13" stroke-width="1.7" stroke-linejoin="round"/></svg>';
  document.documentElement.appendChild(el);
  window.__demoRipple = (x, y) => {
    const r = document.createElement("div");
    r.style.cssText = "position:fixed;left:" + (x - 17) + "px;top:" + (y - 17) + "px;width:34px;height:34px;border-radius:50%;" +
      "border:2.5px solid #7be08f;z-index:2147483646;pointer-events:none;box-sizing:border-box;";
    document.documentElement.appendChild(r);
    const anim = r.animate(
      [{ transform: "scale(.25)", opacity: 0.95 }, { transform: "scale(1.25)", opacity: 0 }],
      { duration: 420, easing: "cubic-bezier(.2,.7,.3,1)" }
    );
    anim.onfinish = () => r.remove();
  };
  return true;
})()`;

async function main() {
  const browser = findBrowser();
  if (!browser) {
    console.error("No Chromium-based browser found. Set BROWSER=<path to msedge.exe or chrome.exe>.");
    process.exit(2);
  }
  fs.rmSync(OUT_DIR, { recursive: true, force: true });
  fs.mkdirSync(OUT_DIR, { recursive: true });

  const port = 9300 + Math.floor(Math.random() * 400);
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "prune-gif-"));
  const child = spawn(browser, [
    "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
    "--remote-debugging-port=" + port, "--user-data-dir=" + profile,
    "--window-size=" + VIEW_W + "," + VIEW_H, "about:blank",
  ], { stdio: "ignore" });

  try {
    const targets = await getJson("http://127.0.0.1:" + port + "/json/list");
    const page = targets.find((t) => t.type === "page");
    if (!page) throw new Error("No page target in headless browser");
    const ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.addEventListener("open", resolve); ws.addEventListener("error", reject); });

    let seq = 0;
    const pending = new Map();
    const frames = [];
    let wallStart = 0;
    let lastTs = 0;
    ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.method === "Page.screencastFrame") {
        // The browser pushes a JPEG whenever the page changes. We stamp frames on
        // arrival so the GIF keeps the real pacing of pauses and cursor moves.
        const { data, sessionId } = msg.params;
        const t = Math.max(lastTs, Math.max(0, Date.now() - wallStart));
        lastTs = t;
        const file = "frame-" + String(frames.length).padStart(4, "0") + ".jpg";
        fs.writeFileSync(path.join(OUT_DIR, file), Buffer.from(data, "base64"));
        frames.push({ file, t });
        ws.send(JSON.stringify({ id: ++seq, method: "Page.screencastFrameAck", params: { sessionId } }));
        return;
      }
      if (msg.id && pending.has(msg.id)) {
        const { resolve, reject } = pending.get(msg.id);
        pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message)); else resolve(msg.result);
      }
    });
    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++seq;
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
    const evaluate = async (expression) => {
      const res = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
      if (res.exceptionDetails) {
        throw new Error((res.exceptionDetails.exception && res.exceptionDetails.exception.description) || res.exceptionDetails.text);
      }
      return res.result.value;
    };
    const waitFor = async (expression, timeoutMs, label) => {
      const deadline = Date.now() + timeoutMs;
      while (Date.now() < deadline) {
        try {
          if (await evaluate(expression)) return;
        } catch (err) { /* page may be mid-navigation */ }
        await sleep(90);
      }
      throw new Error("Timed out waiting for " + (label || expression));
    };
    const centerOf = async (selector) => {
      const box = await evaluate(`(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        if (!el) return null;
        const r = el.getBoundingClientRect();
        return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height };
      })()`);
      if (!box) throw new Error("Element not found: " + selector);
      return box;
    };
    const moveCursor = async (x, y) => {
      await evaluate(`(() => { const c = document.getElementById("__demo-cursor"); if (c) c.style.transform = "translate(${x - 5}px, ${y - 3}px)"; return true; })()`);
      await sleep(470);
    };
    const clickAt = async (x, y) => {
      await send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
      await sleep(90);
      await evaluate(`window.__demoRipple && window.__demoRipple(${x}, ${y})`);
      await send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", buttons: 1, clickCount: 1 });
      await sleep(70);
      await send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", buttons: 0, clickCount: 1 });
    };

    await send("Page.enable");
    await send("Runtime.enable");
    await send("Emulation.setDeviceMetricsOverride", { width: VIEW_W, height: VIEW_H, deviceScaleFactor: 1, mobile: false });
    await send("Page.navigate", { url: BASE + "/#/" });
    await waitFor("!!(window.P && P.state && P.state.booted && document.getElementById('start-scan'))", 25000, "home screen");
    await evaluate("document.fonts && document.fonts.ready ? document.fonts.ready.then(() => true) : true");
    await evaluate(CURSOR_JS);
    await sleep(350);

    wallStart = Date.now();
    await send("Page.startScreencast", { format: "jpeg", quality: 90, maxWidth: VIEW_W, maxHeight: VIEW_H, everyNthFrame: 1 });
    await sleep(120);

    // 1. Home: move to the scan button, let the viewer read the page, click.
    let btn = await centerOf("#start-scan");
    await moveCursor(btn.x, btn.y);
    await sleep(750);
    await clickAt(btn.x, btn.y);

    // 2. Scanning overlay (real scan of the synthetic demo folders), then the overview.
    await waitFor("location.hash.indexOf('#/scan/') === 0 && !!document.getElementById('safe-wins') && !!(window.P && P.state.scan)", 90000, "scan overview");
    await sleep(450);
    const scoreAfterScan = await evaluate("document.querySelector('.ring-num') ? document.querySelector('.ring-num').textContent.trim() : ''");

    // 3. Click "Quarantine safe wins", show the confirmation, confirm.
    btn = await centerOf("#safe-wins");
    await moveCursor(btn.x, btn.y);
    await sleep(600);
    await clickAt(btn.x, btn.y);
    await waitFor("!!document.getElementById('confirm-quarantine')", 8000, "quarantine dialog");
    await sleep(950);
    btn = await centerOf("#confirm-quarantine");
    await moveCursor(btn.x, btn.y);
    await sleep(550);
    await clickAt(btn.x, btn.y);

    // 4. Quarantine finishes: overview re-renders with the lower score and an Undo toast.
    await waitFor("!!document.querySelector('.toast-action') && !!document.getElementById('safe-wins') && !document.querySelector('.modal-backdrop')", 20000, "quarantine result");
    await sleep(250);
    const scoreAfterQuarantine = await evaluate("document.querySelector('.ring-num') ? document.querySelector('.ring-num').textContent.trim() : ''");
    btn = await centerOf(".toast-action");
    await sleep(1300);
    await moveCursor(btn.x, btn.y);
    await sleep(550);
    await clickAt(btn.x, btn.y);

    // 5. Undo restores everything; the score climbs back to where it started.
    await waitFor("(() => { const t = document.querySelector('.toast-text'); return !!t && /^Restored/.test(t.textContent || ''); })()", 20000, "undo result");
    await sleep(200);
    const scoreAfterUndo = await evaluate("document.querySelector('.ring-num') ? document.querySelector('.ring-num').textContent.trim() : ''");
    await sleep(1700);

    await send("Page.stopScreencast");
    await sleep(300);
    if (!frames.length) throw new Error("No frames were captured");
    fs.writeFileSync(path.join(OUT_DIR, "frames.json"), JSON.stringify({
      width: VIEW_W, height: VIEW_H, duration_ms: frames.length ? frames[frames.length - 1].t : 0,
      scores: { scan: scoreAfterScan, quarantined: scoreAfterQuarantine, restored: scoreAfterUndo },
      frames,
    }, null, 1));
    console.log("  captured " + frames.length + " frames in " + ((frames[frames.length - 1].t || 0) / 1000).toFixed(1) + "s -> " + OUT_DIR);
    console.log("  score: " + scoreAfterScan + " -> " + scoreAfterQuarantine + " -> " + scoreAfterUndo);
    if (scoreAfterScan === scoreAfterQuarantine) throw new Error("Score did not change after quarantine");
    if (scoreAfterUndo !== scoreAfterScan) throw new Error("Score did not return to " + scoreAfterScan + " after undo");
    ws.close();
  } finally {
    child.kill();
    await sleep(250);
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch (err) { /* profile can stay in temp */ }
  }
}

main().catch((err) => { console.error("demo GIF capture failed:", err.message || err); process.exit(1); });
