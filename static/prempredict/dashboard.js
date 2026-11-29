const versions = JSON.parse(document.getElementById("model-data").textContent);
const byId = id => document.getElementById(id);
let active = versions.find(model => model.status === "Active");
let latestBatch = "October 2026 matches";

function range(model) {
  return model.start + " – " + model.end;
}

function showActive() {
  byId("active-id").textContent = active.id;
  byId("active-range").textContent = range(active);
}

document.querySelectorAll("[data-open]").forEach(button => {
  button.addEventListener("click", () => {
    const dialog = byId(button.dataset.open);
    dialog.returnValue = "";
    if (dialog.id === "retrain") {
      byId("run-summary").textContent = active.id + " / " + latestBatch;
    }
    dialog.showModal();
  });
});

const fileInput = byId("match-file");
const batchDialog = byId("batch");
const confirmBatch = batchDialog.querySelector(".confirm");

fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  confirmBatch.disabled = true;
  byId("file-sample").hidden = true;
  byId("file-note").textContent = "";
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".csv")) {
    byId("file-note").textContent = "Choose a file with the .csv extension.";
    return;
  }
  try {
    const text = await file.slice(0, 16384).text();
    if (file !== fileInput.files[0]) return;
    const lines = text.trim().split(/\r?\n/);
    if (lines.length < 2 || !lines[0].includes(",")) {
      byId("file-note").textContent = "Include a comma-separated header and at least one match.";
      return;
    }
    byId("file-note").textContent = "CSV preview (first five lines)";
    byId("file-sample").textContent = lines.slice(0, 5).join("\n");
    byId("file-sample").hidden = false;
    confirmBatch.disabled = false;
  } catch {
    byId("file-note").textContent = "Could not read this file. Choose it again.";
  }
});

batchDialog.addEventListener("close", () => {
  if (batchDialog.returnValue === "confirm") {
    latestBatch = fileInput.files[0].name;
    byId("batch-note").querySelector("strong").textContent = latestBatch;
    byId("feedback").textContent = "Batch added to demo: " + latestBatch;
  }
  fileInput.value = "";
  byId("file-sample").hidden = true;
  byId("file-note").textContent = "";
  confirmBatch.disabled = true;
});

byId("retrain").addEventListener("close", event => {
  if (event.target.returnValue !== "confirm") return;
  byId("training-note").textContent = "Demo run queued for " + active.id + " using " + latestBatch + ".";
  byId("feedback").textContent = "Retraining queued in this demo.";
});

showActive();
