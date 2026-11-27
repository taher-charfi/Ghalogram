// Drives a running headless Chrome (started with --remote-debugging-port=9333) to take report screenshots.
// Usage: node cdp.mjs steps.json      (steps run in order on the first open page)
// Steps: ["viewport", w, h, mobile, "light"|"dark"] · ["goto", url, waitMs] · ["eval", js] · ["click", x, y]
//        ["wait", ms] · ["scrollTo", cssSelector, offsetPx] · ["shot", file] · ["pdf", file]
import { readFileSync, writeFileSync } from "node:fs";

const PORT = 9333;
const steps = JSON.parse(readFileSync(process.argv[2], "utf8"));
const targets = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
const page = targets.find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));

let next = 0;
const pending = new Map(), waiters = [];
ws.addEventListener("message", (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) {
    const { resolve, reject } = pending.get(m.id); pending.delete(m.id);
    m.error ? reject(new Error(JSON.stringify(m.error))) : resolve(m.result);
  } else if (m.method) {
    for (const w of [...waiters]) if (w.method === m.method) { waiters.splice(waiters.indexOf(w), 1); w.resolve(m.params); }
  }
});
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++next; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params }));
});
const once = (method, timeout = 15000) => new Promise((resolve) => {
  const w = { method, resolve }; waiters.push(w);
  setTimeout(() => { const i = waiters.indexOf(w); if (i >= 0) { waiters.splice(i, 1); resolve(null); } }, timeout);
});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

await send("Page.enable");
await send("Runtime.enable");
for (const [cmd, ...a] of steps) {
  if (cmd === "viewport") {
    const [w, h, mobile, scheme] = a;
    await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 2, mobile: !!mobile });
    await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: scheme || "light" }] });
  } else if (cmd === "goto") {
    const loaded = once("Page.loadEventFired");
    await send("Page.navigate", { url: a[0] });
    await loaded;
    await sleep(a[1] ?? 1500);
  } else if (cmd === "eval") {
    const r = await send("Runtime.evaluate", { expression: a[0], awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) console.error("eval error:", r.exceptionDetails.text, r.exceptionDetails.exception?.description);
    else if (r.result?.value !== undefined) console.log("eval:", JSON.stringify(r.result.value));
  } else if (cmd === "click") {
    const [x, y] = a;
    for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) {
      await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1, pointerType: "mouse" });
      await sleep(40);
    }
  } else if (cmd === "drag") {
    // ["drag", x1, y1, x2, y2]: press, move in small steps, release (slide-to-confirm controls)
    const [x1, y1, x2, y2] = a;
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: x1, y: y1, pointerType: "mouse" });
    await send("Input.dispatchMouseEvent", { type: "mousePressed", x: x1, y: y1, button: "left", clickCount: 1, pointerType: "mouse" });
    for (let i = 1; i <= 24; i++) {
      await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: x1 + ((x2 - x1) * i) / 24, y: y1 + ((y2 - y1) * i) / 24, button: "left", buttons: 1, pointerType: "mouse" });
      await sleep(25);
    }
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: x2, y: y2, button: "left", clickCount: 1, pointerType: "mouse" });
  } else if (cmd === "upload") {
    // ["upload", x, y, absoluteFilePath]: click a control that opens a file picker and answer it with the file
    const [x, y, file] = a;
    await send("DOM.enable");
    await send("Page.setInterceptFileChooserDialog", { enabled: true });
    const opened = once("Page.fileChooserOpened", 8000);
    for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) {
      await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1, pointerType: "mouse" });
      await sleep(40);
    }
    const ev = await opened;
    if (ev) await send("DOM.setFileInputFiles", { files: [file], backendNodeId: ev.backendNodeId });
    else console.error("upload: no file chooser opened at", x, y);
    await send("Page.setInterceptFileChooserDialog", { enabled: false });
  } else if (cmd === "wheel") {
    // ["wheel", x, y, deltaY]: scroll whatever is under (x, y), e.g. a Flutter list
    const [x, y, dy] = a;
    await send("Input.dispatchMouseEvent", { type: "mouseWheel", x, y, deltaX: 0, deltaY: dy, pointerType: "mouse" });
    await sleep(600);
  } else if (cmd === "wait") {
    await sleep(a[0]);
  } else if (cmd === "scrollTo") {
    await send("Runtime.evaluate", { expression: `(() => { const el = document.querySelector(${JSON.stringify(a[0])}); if (el) { el.scrollIntoView({block: "start"}); window.scrollBy(0, ${a[1] ?? 0}); } })()` });
    await sleep(500);
  } else if (cmd === "shot") {
    const r = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(a[0], Buffer.from(r.data, "base64"));
    console.log("shot:", a[0]);
  } else if (cmd === "pdf") {
    const r = await send("Page.printToPDF", { printBackground: true, preferCSSPageSize: true, displayHeaderFooter: false });
    writeFileSync(a[0], Buffer.from(r.data, "base64"));
    console.log("pdf:", a[0]);
  }
}
ws.close();
