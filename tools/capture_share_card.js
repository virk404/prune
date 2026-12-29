#!/usr/bin/env node
/* Render Prune's share card (1280x640 PNG) from a running demo server.
 *
 *   node tools/capture_share_card.js <baseUrl> <outPng> [scanId]
 *
 * Used by tools/make_screenshots.py, which saves it as docs/screenshots/share-card.png
 * and copies the same 1280x640 image to docs/screenshots/social-preview.png for GitHub's
 * social preview setting. Needs Node.js 22+ (built-in WebSocket/fetch) and Microsoft
 * Edge or Google Chrome. No npm packages.
 */
"use strict";

const { spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const BASE = (process.argv[2] || "http://127.0.0.1:8799").replace(/\/+$/, "");
const OUT = process.argv[3] || path.join(__dirname, "..", "docs", "screenshots", "share-card.png");
let SCAN_ID = process.argv[4] || "";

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
const PORT = 9300 + Math.floor(Math.random() * 400);
const PROFILE = fs.mkdtempSync(path.join(os.tmpdir(), "prune-share-card-"));

function findBrowser() {
  for (const candidate of CANDIDATES) {
    if (path.isAbsolute(candidate)) {
      if (fs.existsSync(candidate)) return candidate;
    } else {
      const dirs = (process.env.PATH || "").split(path.delimiter);
      for (const dir of dirs) {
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

async function main() {
  const browser = findBrowser();
  if (!browser) {
    console.error("No Chromium-based browser found. Set BROWSER=<path to msedge.exe or chrome.exe>.");
    process.exit(2);
  }
  if (!SCAN_ID) {
    const scans = await (await fetch(BASE + "/api/scans")).json();
    SCAN_ID = scans.scans && scans.scans[0] && scans.scans[0].id;
    if (!SCAN_ID) throw new Error("No saved scans on " + BASE);
  }

  const child = spawn(browser, [
    "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
    "--remote-debugging-port=" + PORT, "--user-data-dir=" + PROFILE, "--window-size=1440,1100", "about:blank",
  ], { stdio: "ignore" });

  try {
    const targets = await getJson("http://127.0.0.1:" + PORT + "/json/list");
    const page = targets.find((t) => t.type === "page");
    if (!page) throw new Error("No page target in headless browser");
    const ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.addEventListener("open", resolve); ws.addEventListener("error", reject); });

    let seq = 0;
    const pending = new Map();
    ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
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
      if (res.exceptionDetails) throw new Error((res.exceptionDetails.exception && res.exceptionDetails.exception.description) || res.exceptionDetails.text);
      return res.result.value;
    };

    await send("Page.enable");
    await send("Runtime.enable");
    await send("Page.navigate", { url: BASE + "/#/scan/" + encodeURIComponent(SCAN_ID) });
    for (let i = 0; i < 60; i++) {
      if (await evaluate("!!document.getElementById('share-result')")) break;
      await sleep(250);
    }
    if (!(await evaluate("!!document.getElementById('share-result')"))) throw new Error("Scan view did not load");
    await evaluate("document.getElementById('share-result').click()");
    let dataUrl = null;
    for (let i = 0; i < 40; i++) {
      dataUrl = await evaluate("(() => { const c = document.querySelector('#share-preview canvas'); return c ? c.toDataURL('image/png') : null; })()");
      if (dataUrl) break;
      await sleep(150);
    }
    if (!dataUrl) throw new Error("Share card canvas did not render");
    fs.mkdirSync(path.dirname(OUT), { recursive: true });
    fs.writeFileSync(OUT, Buffer.from(dataUrl.split(",")[1], "base64"));
    console.log("  shot share-card.png  (1280x640 canvas)");
    ws.close();
  } finally {
    child.kill();
    await sleep(200);
    try { fs.rmSync(PROFILE, { recursive: true, force: true }); } catch (err) { /* profile can stay in temp */ }
  }
}

main().catch((err) => { console.error("share-card capture failed:", err.message || err); process.exit(1); });
