import {spawn} from "node:child_process";
import {mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {pathToFileURL} from "node:url";

const [browser, source, variant, screenshot, runId] = process.argv.slice(2);
const profile = await mkdtemp(path.join(tmpdir(), "reading-room-chrome-"));
const child = spawn(browser, ["--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"], {stdio: "ignore"});
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

let socket;
try {
  let port;
  for (let attempt = 0; attempt < 160 && !port; attempt++) {
    const data = await readFile(path.join(profile, "DevToolsActivePort"), "utf8").catch(() => "");
    port = Number(data.split("\n")[0]);
    if (!port) await sleep(30);
  }
  if (!port) throw new Error("Chrome DevTools endpoint did not start");
  const base = `http://127.0.0.1:${port}`;
  const version = await (await fetch(base + "/json/version")).json();
  const page = (await (await fetch(base + "/json/list")).json()).find((item) => item.type === "page");
  socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once: true});
    socket.addEventListener("error", reject, {once: true});
  });
  let id = 0;
  const pending = new Map();
  socket.addEventListener("message", ({data}) => {
    const response = JSON.parse(data);
    const handler = pending.get(response.id);
    if (!handler) return;
    pending.delete(response.id);
    if (response.error) handler.reject(new Error(response.error.message));
    else handler.resolve(response.result);
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    pending.set(++id, {resolve, reject});
    socket.send(JSON.stringify({id, method, params}));
  });
  const evaluate = async (expression) => {
    const response = await send("Runtime.evaluate", {expression, returnByValue: true});
    if (response.exceptionDetails) throw new Error(response.exceptionDetails.text);
    return response.result.value;
  };

  await send("Emulation.setDeviceMetricsOverride", {width: 660, height: 525, deviceScaleFactor: 1, mobile: false});
  const url = pathToFileURL(source);
  url.searchParams.set("variant", variant);
  await send("Page.navigate", {url: url.href});
  let ready = false;
  for (let attempt = 0; attempt < 120 && !ready; attempt++) {
    ready = await evaluate("Boolean(document.querySelector('#code') && document.readyState === 'complete')").catch(() => false);
    if (!ready) await sleep(25);
  }
  if (!ready) throw new Error("Reading-room page did not load");
  const state = () => evaluate(`({
    rejected: !document.querySelector("#error").hidden,
    entered: !document.querySelector("#success").hidden,
    session: document.querySelector("#session").textContent,
    code: document.querySelector("#code").value
  })`);
  const initial = await state();
  await evaluate('document.querySelector("#code").value = "OLD-17"; document.querySelector("#submit").click()');
  const rejected = await state();
  const image = await send("Page.captureScreenshot", {format: "png"});
  await writeFile(screenshot, Buffer.from(image.data, "base64"));
  const recoveryLabel = runId ? await evaluate('document.querySelector("#recover").textContent') : undefined;
  await evaluate('document.querySelector("#recover").click()');
  const recovered = await state();
  const submitLabel = runId ? await evaluate('document.querySelector("#submit").textContent') : undefined;
  await evaluate('document.querySelector("#submit").click()');
  const entered = await state();
  const receipt = {browser: version.Browser, initial, rejected, recovered, entered};
  if (runId) {
    receipt.run_id = runId;
    receipt.variant = variant;
    receipt.actions = [
      {action: "click", control: "#recover", label: recoveryLabel, before: "rejected", after: "recovered"},
      {action: "click", control: "#submit", label: submitLabel, before: "recovered", after: "entered"},
    ];
  }
  console.log(JSON.stringify(receipt));
} finally {
  socket?.close();
  const stopped = new Promise((resolve) => {
    if (child.exitCode !== null) resolve();
    else child.once("exit", resolve);
  });
  child.kill();
  await Promise.race([stopped, sleep(1000)]);
  await rm(profile, {force: true, recursive: true, maxRetries: 10, retryDelay: 75});
}
