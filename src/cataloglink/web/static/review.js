const csrf = document.querySelector('meta[name="cataloglink-csrf"]').content;
const feedback = document.getElementById("feedback");

function show(message) {
  feedback.textContent = message;
  feedback.hidden = false;
}

async function write(url, body, headers = {}) {
  const response = await fetch(url, {
    method: "POST", body, headers: {"X-CatalogLink-CSRF": csrf, ...headers},
  });
  const data = await response.json();
  if (response.ok) return data;
  const rowErrors = data.errors?.map(error => `Row ${error.row}: ${error.reason}`).join("\n");
  throw new Error(rowErrors || (typeof data.detail === "string" ? data.detail : "Request failed."));
}

for (const form of document.querySelectorAll("[data-upload]")) {
  let key;
  const fileInput = form.querySelector("input[type=file]");
  fileInput.addEventListener("change", () => { key = undefined; });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      key ||= crypto.randomUUID();
      const data = await write(form.dataset.upload, fileInput.files[0], {"Idempotency-Key": key});
      if (data.job_id) location.assign(`/jobs/${data.job_id}/review`);
      else location.reload();
    } catch (error) {
      show(error.message);
    } finally {
      button.disabled = false;
    }
  });
}

const actions = document.querySelector("[data-decision]");
if (actions) {
  actions.addEventListener("click", async event => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const {decision, row, revision} = actions.dataset;
    button.disabled = true;
    try {
      await write(decision, JSON.stringify({
        row_number: Number(row), revision: Number(revision),
        action: button.dataset.action, sku_id: button.dataset.sku || null,
      }), {"Content-Type": "application/json"});
      location.reload();
    } catch (error) {
      show(error.message);
      button.disabled = false;
    }
  });
}

const retry = document.querySelector("[data-retry]");
if (retry) retry.addEventListener("click", async () => {
  try {
    await write(`/jobs/${retry.dataset.retry}/retry`);
    location.reload();
  } catch (error) { show(error.message); }
});

const heading = document.querySelector("[data-job]");
if (heading && ["pending", "running"].includes(heading.dataset.state)) {
  const timer = setInterval(async () => {
    try {
      const state = await fetch(`/jobs/${heading.dataset.job}`).then(response => response.json());
      const rowScored = heading.dataset.rowPending === "yes"
        && state.processed >= Number(heading.dataset.rowNumber);
      if (rowScored || !["pending", "running"].includes(state.state)) {
        clearInterval(timer);
        location.reload();
      }
    } catch {
      clearInterval(timer);
      show("Unable to refresh the job. Reload this page to try again.");
    }
  }, 1400);
}
