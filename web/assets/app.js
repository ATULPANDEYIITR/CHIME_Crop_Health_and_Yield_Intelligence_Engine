(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const ui = {
    fields: [],
    summary: null,
    token: sessionStorage.getItem("chime_api_token") || "",
    toastTimer: null,
  };

  class ApiError extends Error {
    constructor(status, message) { super(message); this.status = status; }
  }

  async function api(path, options = {}) {
    const headers = new Headers(options.headers || {});
    headers.set("Accept", "application/json");
    if (options.body) headers.set("Content-Type", "application/json");
    if (ui.token) headers.set("Authorization", `Bearer ${ui.token}`);
    const response = await fetch(path, { ...options, headers, credentials: "same-origin" });
    if (response.status === 204) return null;
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new ApiError(response.status, payload.message || `Request failed (${response.status}).`);
    return payload;
  }

  function notify(message, isError = false) {
    const toast = $("#toast");
    toast.textContent = message;
    toast.classList.toggle("error", isError);
    toast.classList.add("show");
    window.clearTimeout(ui.toastTimer);
    ui.toastTimer = window.setTimeout(() => toast.classList.remove("show"), 3200);
  }

  function showAuth() {
    const dialog = $("#auth-dialog");
    if (!dialog.open) dialog.showModal();
    $("#auth-error").textContent = "";
    $("#api-token-input").focus();
  }

  function closeDialog(id) {
    const dialog = document.getElementById(id);
    if (dialog && dialog.open) dialog.close();
  }

  function formatNumber(value, digits = 1) {
    return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: digits });
  }

  function setText(selector, value) { $(selector).textContent = value; }

  function renderSummary(summary) {
    ui.summary = summary;
    setText("#stat-fields", formatNumber(summary.field_count, 0));
    setText("#stat-health", formatNumber(summary.average_health, 1));
    setText("#stat-yield", formatNumber(summary.expected_yield_tonnes, 2));
    setText("#stat-risk", formatNumber(summary.risk_counts?.elevated || 0, 0));
    setText("#last-updated", `Updated ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`);

    const cropHost = $("#crop-breakdown");
    cropHost.replaceChildren();
    if (!summary.crop_breakdown.length) {
      cropHost.append(makeText("div", "Add field observations to see crop performance.", "empty-inline"));
    } else {
      summary.crop_breakdown.forEach((item) => {
        const row = document.createElement("div"); row.className = "crop-row";
        row.append(makeText("span", item.crop, "crop-name"));
        const track = document.createElement("div"); track.className = "crop-track";
        const meter = document.createElement("meter"); meter.min = 0; meter.max = 100; meter.value = item.average_health;
        meter.setAttribute("aria-label", `${item.crop} average health ${item.average_health} out of 100`);
        track.append(meter); row.append(track);
        row.append(makeText("span", formatNumber(item.average_health), "crop-score")); cropHost.append(row);
      });
    }

    const riskHost = $("#risk-breakdown"); riskHost.replaceChildren();
    const risks = summary.risk_counts || {};
    const total = Math.max(1, summary.field_count);
    [["Stable", "stable"], ["Watch", "watch"], ["Elevated", "elevated"]].forEach(([label, key]) => {
      const count = Number(risks[key] || 0);
      const row = document.createElement("div"); row.className = `risk-row ${key}`;
      row.append(makeText("span", label, "risk-name"));
      const track = document.createElement("div"); track.className = "risk-track";
      const meter = document.createElement("meter"); meter.min = 0; meter.max = total; meter.value = count;
      meter.setAttribute("aria-label", `${label}: ${count} fields`); track.append(meter); row.append(track);
      row.append(makeText("span", String(count), "risk-count")); riskHost.append(row);
    });
  }

  function makeText(tag, value, className) {
    const element = document.createElement(tag);
    element.textContent = value;
    if (className) element.className = className;
    return element;
  }

  function renderFields() {
    const term = $("#field-search").value.trim().toLowerCase();
    const filtered = ui.fields.filter((field) => [field.name, field.location, field.crop].join(" ").toLowerCase().includes(term));
    const tbody = $("#field-rows"); tbody.replaceChildren();
    setText("#record-count", `${filtered.length} RECORD${filtered.length === 1 ? "" : "S"}`);
    $("#export-button").disabled = ui.fields.length === 0;
    if (!filtered.length) {
      const row = document.createElement("tr"); const cell = document.createElement("td"); cell.colSpan = 7; cell.className = "empty-table";
      cell.append(makeText("span", "⌖", "empty-icon"));
      cell.append(makeText("strong", term ? "No matching fields" : "Your field register is ready"));
      cell.append(makeText("span", term ? "Try a different search term." : "Add a field observation to start building your crop intelligence view."));
      if (!term) { const button = makeText("button", "Add first field", "button button-primary"); button.type = "button"; button.addEventListener("click", openFieldDialog); cell.append(button); }
      row.append(cell); tbody.append(row); return;
    }

    filtered.forEach((field) => {
      const row = document.createElement("tr");
      const identity = document.createElement("td");
      identity.append(makeText("div", field.name, "field-primary"), makeText("div", field.location, "field-secondary")); row.append(identity);
      const crop = document.createElement("td"); crop.append(makeText("span", field.crop, "crop-chip")); row.append(crop);
      row.append(makeText("td", field.observation.growth_stage));
      row.append(makeText("td", `${formatNumber(field.area_ha, 2)} ha`));
      const health = document.createElement("td"); health.className = "health-cell";
      health.append(makeText("span", formatNumber(field.health_score), "health-number"));
      const meterWrap = document.createElement("span"); meterWrap.className = "health-meter";
      const meter = document.createElement("meter"); meter.min = 0; meter.max = 100; meter.value = field.health_score;
      meter.setAttribute("aria-label", `Health score ${field.health_score} out of 100`); meterWrap.append(meter); health.append(meterWrap); row.append(health);
      const risk = document.createElement("td"); risk.append(makeText("span", field.risk_level, `risk-badge ${field.risk_level}`)); row.append(risk);
      const actionCell = document.createElement("td");
      const remove = makeText("button", "×", "row-action"); remove.type = "button"; remove.setAttribute("aria-label", `Delete ${field.name}`); remove.title = "Delete field";
      remove.addEventListener("click", () => deleteField(field)); actionCell.append(remove); row.append(actionCell);
      tbody.append(row);
    });
  }

  async function loadDashboard() {
    const [summary, fields] = await Promise.all([api("/api/v1/summary"), api("/api/v1/fields?limit=200")]);
    renderSummary(summary); ui.fields = fields.items; renderFields();
  }

  async function loadConfig() {
    const config = await api("/api/v1/config");
    const cropSelect = $("#crop-select"); cropSelect.replaceChildren();
    config.crops.forEach((crop) => cropSelect.add(new Option(crop, crop)));
    const stageSelect = $("#stage-select"); stageSelect.replaceChildren();
    config.growth_stages.forEach((stage) => stageSelect.add(new Option(stage, stage)));
  }

  function openFieldDialog() {
    $("#form-error").textContent = "";
    $("#field-dialog").showModal();
  }

  async function deleteField(field) {
    if (!window.confirm(`Remove ${field.name} from the field register? This cannot be undone.`)) return;
    try {
      await api(`/api/v1/fields/${encodeURIComponent(field.id)}`, { method: "DELETE" });
      await loadDashboard(); notify(`${field.name} was removed.`);
    } catch (error) { handleError(error); }
  }

  function handleError(error) {
    if (error instanceof ApiError && error.status === 401) { showAuth(); return; }
    notify(error.message || "Something went wrong.", true);
  }

  function exportCsv() {
    if (!ui.fields.length) return;
    const columns = ["name", "location", "crop", "growth_stage", "area_ha", "ndvi", "soil_moisture_pct", "soil_ph", "temperature_c", "rainfall_7d_mm", "days_after_sowing", "health_score", "risk_level", "estimated_yield_t_ha", "estimated_total_yield_tonnes"];
    const rows = [columns.join(",")];
    ui.fields.forEach((field) => {
      const record = { ...field.observation, health_score: field.health_score, risk_level: field.risk_level,
        estimated_yield_t_ha: field.analysis.estimated_yield_t_ha,
        estimated_total_yield_tonnes: field.analysis.estimated_total_yield_tonnes };
      rows.push(columns.map((key) => csvCell(record[key])).join(","));
    });
    const blob = new Blob(["\uFEFF", rows.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob); const link = document.createElement("a");
    link.href = url; link.download = `chime-fields-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.append(link); link.click(); link.remove(); URL.revokeObjectURL(url);
  }

  function csvCell(value) {
    let text = String(value ?? "");
    // Prevent spreadsheet formula execution from user-controlled text cells.
    if (/^[\u0000-\u0020]*[=+\-@]/.test(text)) text = `'${text}`;
    return `"${text.replaceAll('"', '""')}"`;
  }

  $("#add-field-button").addEventListener("click", openFieldDialog);
  $("#empty-add-button").addEventListener("click", openFieldDialog);
  $("#export-button").addEventListener("click", exportCsv);
  $("#field-search").addEventListener("input", renderFields);
  document.querySelectorAll("[data-close]").forEach((button) => button.addEventListener("click", () => closeDialog(button.dataset.close)));

  $("#field-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    if (!form.reportValidity()) return;
    const formData = new FormData(form);
    const payload = {
      name: formData.get("name"), location: formData.get("location"), crop: formData.get("crop"), growth_stage: formData.get("growth_stage"),
      area_ha: Number(formData.get("area_ha")), days_after_sowing: Number(formData.get("days_after_sowing")),
      ndvi: Number(formData.get("ndvi")), soil_moisture_pct: Number(formData.get("soil_moisture_pct")), soil_ph: Number(formData.get("soil_ph")),
      temperature_c: Number(formData.get("temperature_c")), rainfall_7d_mm: Number(formData.get("rainfall_7d_mm")),
    };
    const saveButton = $("#save-field-button"); saveButton.disabled = true;
    try {
      const created = await api("/api/v1/fields", { method: "POST", body: JSON.stringify(payload) });
      form.reset(); closeDialog("field-dialog"); await loadDashboard();
      notify(`${created.name} was assessed and saved.`);
    } catch (error) { $("#form-error").textContent = error.message; if (error.status === 401) showAuth(); }
    finally { saveButton.disabled = false; }
  });

  $("#token-button").addEventListener("click", showAuth);
  $("#auth-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    ui.token = $("#api-token-input").value.trim();
    try {
      await loadDashboard();
      sessionStorage.setItem("chime_api_token", ui.token);
      closeDialog("auth-dialog"); notify("Connected to the protected CHIME workspace.");
    } catch (error) {
      $("#auth-error").textContent = error.status === 401 ? "The API token was not accepted." : error.message;
      ui.token = ""; sessionStorage.removeItem("chime_api_token");
    }
  });
  $("#clear-token-button").addEventListener("click", () => {
    ui.token = ""; sessionStorage.removeItem("chime_api_token"); $("#api-token-input").value = "";
    closeDialog("auth-dialog"); loadDashboard().catch(handleError);
  });

  async function init() {
    try { await loadConfig(); await loadDashboard(); }
    catch (error) { if (error.status === 401) showAuth(); else handleError(error); }
  }
  init();
})();
