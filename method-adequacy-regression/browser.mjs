import {spawn} from "node:child_process";
import {mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {pathToFileURL} from "node:url";

const [browser, source, variant, screenshot, runId, recoveryMode, captureFocus] = process.argv.slice(2);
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
  async function waitFor(selector) {
    const ready = `Boolean(document.querySelector(${JSON.stringify(selector)}) && document.readyState === "complete")`;
    for (let attempt = 0; attempt < 120; attempt++) {
      if (await evaluate(ready).catch(() => false)) return;
      await sleep(25);
    }
    throw new Error(`Reading-room page did not show ${selector}`);
  }
  await waitFor("#code");
  const state = () => evaluate(`({
    rejected: !document.querySelector("#error").hidden,
    entered: !document.querySelector("#success").hidden,
    session: document.querySelector("#session").textContent,
    code: document.querySelector("#code").value
  })`);
  const initial = await state();
  await evaluate('document.querySelector("#code").value = "OLD-17"; document.querySelector("#submit").click()');
  const rejected = await state();
  if (captureFocus) {
    await evaluate(`document.querySelector(${JSON.stringify(captureFocus)}).focus()`);
  }
  const image = await send("Page.captureScreenshot", {format: "png"});
  await writeFile(screenshot, Buffer.from(image.data, "base64"));
  const recoveryLabel = runId ? await evaluate('document.querySelector("#recover").textContent') : undefined;
  const actions = [];
  const click = (control) => evaluate(`document.querySelector(${JSON.stringify(control)}).click()`);
  const labelOf = (control) => evaluate(`document.querySelector(${JSON.stringify(control)}).textContent`);
  await click("#recover").catch((error) => {
    if (recoveryMode !== "navigation") throw error;
  });
  let destination;
  let returned;
  if (recoveryMode === "navigation") {
    await waitFor("#new-code");
    destination = await evaluate(`({
      page: location.pathname.split("/").at(-1),
      heading: document.querySelector("h1").textContent,
      replacement_code: document.querySelector("#new-code").textContent,
      access_input_present: Boolean(document.querySelector("#code")),
      session: document.querySelector("#session").textContent
    })`);
    actions.push({action: "click", control: "#recover", label: recoveryLabel, before: "rejected", after: "destination"});
    const returnLabel = await labelOf("#return");
    await click("#return").catch(() => {});
    await waitFor("#code");
    returned = await state();
    actions.push({action: "click", control: "#return", label: returnLabel, before: "destination", after: "returned"});
    await evaluate('document.querySelector("#code").focus()');
    await send("Input.insertText", {text: destination.replacement_code});
    actions.push({action: "type", control: "#code", label: await labelOf('label[for="code"]'),
      before: "returned", after: "recovered"});
  } else {
    actions.push({action: "click", control: "#recover", label: recoveryLabel, before: "rejected", after: "recovered"});
  }
  const recovered = await state();
  const submitLabel = runId ? await evaluate('document.querySelector("#submit").textContent') : undefined;
  await evaluate('document.querySelector("#submit").click()');
  const entered = await state();
  const receipt = {browser: version.Browser, initial, rejected, recovered, entered};
  if (runId) {
    receipt.run_id = runId;
    receipt.variant = variant;
    actions.push({action: "click", control: "#submit", label: submitLabel, before: "recovered", after: "entered"});
    receipt.actions = actions;
    if (recoveryMode === "navigation") Object.assign(receipt, {destination, returned});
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
