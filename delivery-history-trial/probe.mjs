import {spawn} from "node:child_process";
import {copyFile, mkdir, mkdtemp, readFile, readdir, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {pathToFileURL} from "node:url";
import path from "node:path";

const [browser, file, mode, limit, downloadMode, archiveDir, bookingId] = process.argv.slice(2);
const runDir = await mkdtemp(path.join(tmpdir(), "release-browser-"));
const browserProc = spawn(browser, ["--headless", "--disable-gpu", "--no-first-run",
  "--remote-debugging-port=0", `--user-data-dir=${runDir}`, "about:blank"], {stdio: "ignore"});
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

let socket;
try {
  let port;
  for (let i = 0; i < 150; i++) {
    const value = await readFile(path.join(runDir, "DevToolsActivePort"), "utf8").catch(() => "");
    if (value) {
      port = Number(value.split("\n")[0]);
      break;
    }
    await sleep(30);
  }
  if (!port) throw Error("Chrome did not expose a local DevTools port");
  const host = `http://127.0.0.1:${port}`;
  const version = await (await fetch(host + "/json/version")).json();
  const page = (await (await fetch(host + "/json/list")).json()).find((item) => item.type === "page");
  socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once: true});
    socket.addEventListener("error", reject, {once: true});
  });
  let commandId = 0;
  const waiters = new Map();
  socket.addEventListener("message", ({data}) => {
    const message = JSON.parse(data);
    const pending = waiters.get(message.id);
    if (pending) {
      waiters.delete(message.id);
      if (message.error) pending.reject(new Error(JSON.stringify(message.error)));
      else pending.resolve(message.result);
    }
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++commandId;
    waiters.set(id, {resolve, reject});
    socket.send(JSON.stringify({id, method, params}));
  });
  const inspect = async () => {
    const reply = await send("Runtime.evaluate", {expression:
      "typeof checkpoint === 'function' ? checkpoint() : null", returnByValue: true});
    return reply.result.value;
  };
  const downloads = path.join(runDir, "downloads");
  if (downloadMode === "observe-download" || downloadMode === "isolate-download") {
    await mkdir(downloads);
    await send("Browser.setDownloadBehavior", {behavior: "allow", downloadPath: downloads, eventsEnabled: true});
  }
  const url = pathToFileURL(file);
  url.searchParams.set("profile", mode);
  if (bookingId) url.searchParams.set("booking", bookingId);
  await send("Page.navigate", {url: url.href});
  let current;
  for (let i = 0; i < 80 && !current; i++) {
    current = await inspect();
    if (!current) await sleep(25);
  }
  if (!current) throw Error("Page did not load");
  const trace = [current];
  for (let i = 0; i < Number(limit); i++) {
    const tab = {key: "Tab", code: "Tab", windowsVirtualKeyCode: 9};
    const space = {key: " ", code: "Space", windowsVirtualKeyCode: 32};
    await send("Input.dispatchKeyEvent", {type: "keyDown", ...tab});
    await send("Input.dispatchKeyEvent", {type: "keyUp", ...tab});
    const before = await inspect();
    await send("Input.dispatchKeyEvent", {type: "keyDown", text: " ", ...space});
    await send("Input.dispatchKeyEvent", {type: "keyUp", ...space});
    trace.push({keys: ["Tab", "Space"], before, after: await inspect()});
  }
  const outcome = {browser: version.Browser, profile: mode, trace};
  if (downloadMode === "observe-download" || downloadMode === "isolate-download") {
    await sleep(350);
  }
  if (downloadMode === "observe-download") {
    outcome.downloaded = [];
    const entries = await readdir(downloads);
    if (archiveDir) {
      await mkdir(archiveDir, {recursive: false});
    }
    for (const name of entries) {
      const source = path.join(downloads, name);
      if (archiveDir) {
        if (name.endsWith(".crdownload")) throw Error("download is incomplete");
        await copyFile(source, path.join(archiveDir, name));
      }
      outcome.downloaded.push({name, contents: await readFile(source, "utf8")});
    }
  }
  console.log(JSON.stringify(outcome));
} finally {
  socket?.close();
  const stopped = new Promise((resolve) => {
    if (browserProc.exitCode !== null) resolve();
    else browserProc.once("exit", resolve);
  });
  browserProc.kill();
  await Promise.race([stopped, sleep(1000)]);
  await rm(runDir, {force: true, recursive: true, maxRetries: 10, retryDelay: 75});
}
