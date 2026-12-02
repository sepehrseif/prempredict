const versions = JSON.parse(document.getElementById("model-data").textContent);
const byId = id => document.getElementById(id);
let active = versions.find(model => model.status === "Active");
const deploymentHistory = [versions.find(model => model.status === "Previous"), active];
let operation;
let latestBatch = "October 2026 matches";

function range(model) {
  return model.start + " – " + model.end;
}

function showActive() {
  const previous = deploymentHistory.at(-2);
  for (const model of versions) {
    const badge = document.querySelector(`[data-version="${model.id}"] .status`);
    let state = "Candidate";
    if (model === active) state = "Active";
    else if (model === previous) state = "Previous";
    else if (deploymentHistory.includes(model)) state = "Archived";
    badge.textContent = state;
    badge.dataset.state = state;
  }
  byId("deploy-button").disabled = !candidate();
  byId("rollback-button").disabled = !previous;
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
    if (dialog.id === "evaluate") {
      byId("evaluation-version").value = active.id;
      showEvaluation();
    }
    if (dialog.id === "compare") {
      byId("first-version").value = active.id;
      byId("second-version").value = (candidate() || deploymentHistory.at(-2)).id;
      showComparison();
    }
    if (dialog.id === "release") {
      operation = button.dataset.operation;
      byId("candidate-field").hidden = operation !== "deploy";
      const candidates = byId("candidate-version");
      candidates.replaceChildren();
      for (const model of versions.filter(model => !deploymentHistory.includes(model))) {
        candidates.add(new Option(model.id, model.id));
      }
      byId("release-title").textContent = button.textContent;
      showRelease();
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

function candidate() {
  return versions.find(model => !deploymentHistory.includes(model));
}

function releaseTarget() {
  return operation === "deploy" ? selected("candidate-version") : deploymentHistory.at(-2);
}

function showRelease() {
  const target = releaseTarget();
  byId("release-note").textContent = "Switch demo predictions from " + active.id + " to " + target.id + "?";
  byId("confirm-release").textContent = byId("release-title").textContent + " (" + target.id + ")";
}
byId("candidate-version").addEventListener("change", showRelease);

byId("release").addEventListener("close", event => {
  if (event.target.returnValue !== "confirm") return;
  const target = releaseTarget();
  if (operation === "deploy") deploymentHistory.push(target);
  else deploymentHistory.pop();
  active = target;
  showActive();
  if (window.matchMedia("(prefers-reduced-motion: no-preference)").matches) {
    byId("active-id").animate([{opacity: .45}, {opacity: 1}], {duration: 180});
  }
  byId("feedback").textContent = active.id + " is now active for demo predictions.";
  // The opener can become disabled after the switch.
  if (byId(operation + "-button").disabled) {
    byId(operation === "deploy" ? "rollback-button" : "deploy-button").focus();
  }
});

for (const id of ["evaluation-version", "first-version", "second-version"]) {
  for (const model of versions) byId(id).add(new Option(model.id, model.id));
}

function selected(id) {
  return versions.find(model => model.id === byId(id).value);
}

function showEvaluation() {
  const model = selected("evaluation-version");
  byId("evaluation-accuracy").textContent = model.accuracy;
  byId("evaluation-loss").textContent = model.loss;
}
byId("evaluation-version").addEventListener("change", showEvaluation);

function showComparison() {
  const first = selected("first-version");
  const secondSelect = byId("second-version");
  if (first.id === secondSelect.value) {
    secondSelect.value = versions.find(model => model !== first).id;
  }
  for (const option of secondSelect.options) option.disabled = option.value === first.id;
  const second = selected("second-version");
  const body = byId("comparison-values");
  body.replaceChildren();
  for (const [label, value] of [
    ["Training data", range], ["Trees", model => model.trees], ["Max depth", model => model.depth],
    ["Accuracy", model => model.accuracy], ["Log loss", model => model.loss],
  ]) {
    const row = body.insertRow();
    const heading = document.createElement("th");
    heading.scope = "row";
    heading.textContent = label;
    row.append(heading);
    row.insertCell().textContent = value(first);
    row.insertCell().textContent = value(second);
  }
}
byId("first-version").addEventListener("change", showComparison);
byId("second-version").addEventListener("change", showComparison);

showActive();
