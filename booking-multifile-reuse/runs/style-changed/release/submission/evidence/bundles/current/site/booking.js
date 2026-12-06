const params = new URLSearchParams(location.search);
const bookingId = params.get("booking") ?? "BOOKED-001";
let at = 0;
let receipt = false;

async function downloadReceipt(id) {
  const response = await fetch("receipt.json");
  if (!response.ok) throw new Error("Missing receipt template");
  const template = await response.json();
  const link = document.createElement("a");
  link.download = "receipt.txt";
  link.href = "data:text/plain," + encodeURIComponent(template.prefix + id);
  link.click();
}

function paint() {
  const step = steps[at];
  const view = document.getElementById("view");
  const title = document.createElement("h1");
  title.textContent = step;
  const button = document.createElement("button");
  button.id = "action";
  button.textContent = step === "done" ? "下载回执" : "下一步";
  view.replaceChildren(title, button);
  button.addEventListener("click", () => {
    if (step === "done") {
      receipt = true;
      void downloadReceipt(bookingId);
      return;
    }
    at += 1;
    paint();
  });
}

function checkpoint() {
  const focus = document.activeElement;
  return {step: steps[at], focus: focus.id, receipt,
          outline_width: focus.id === "action" ? getComputedStyle(focus).outlineWidth : null};
}
paint();
