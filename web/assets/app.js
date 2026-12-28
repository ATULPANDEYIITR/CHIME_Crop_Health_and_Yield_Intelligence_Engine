(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const ui = {
    fields: [],
    summary: null, analytics: null, audit: null, fieldPage: 0, pageSize: 50,
    fieldTotal: 0, fieldHasMore: false, searchTimer: null,
    token: sessionStorage.getItem("chime_api_token") || "", toastTimer: null,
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
    const term=$("#field-search").value.trim(), tbody=$("#field-rows"); tbody.replaceChildren();
    setText("#record-count", `${formatNumber(ui.fieldTotal,0)} RECORD${ui.fieldTotal===1?"":"S"}`);
    $("#export-button").disabled=ui.fields.length===0;
    const start=ui.fieldTotal===0?0:ui.fieldPage*ui.pageSize+1, end=ui.fieldPage*ui.pageSize+ui.fields.length;
    setText("#pagination-status", `Showing ${start}–${end} of ${formatNumber(ui.fieldTotal,0)} records`);
    $("#previous-page").disabled=ui.fieldPage===0; $("#next-page").disabled=!ui.fieldHasMore;
    if(!ui.fields.length){
      const row=document.createElement("tr"),cell=document.createElement("td");cell.colSpan=7;cell.className="empty-table";
      cell.append(makeText("span","⌖","empty-icon"),makeText("strong",term?"No matching fields":"Your field register is ready"));
      cell.append(makeText("span",term?"Try another search term or filter.":"Add a field observation to start building your crop intelligence view."));
      if(!term&&!ui.fieldTotal){const button=makeText("button","Add first field","button button-primary");button.type="button";button.addEventListener("click",openFieldDialog);cell.append(button);}
      row.append(cell);tbody.append(row);return;
    }
    ui.fields.forEach((field)=>{
      const row=document.createElement("tr"),identity=document.createElement("td");
      identity.append(makeText("div",field.name,"field-primary"),makeText("div",field.location,"field-secondary"));row.append(identity);
      const crop=document.createElement("td");crop.append(makeText("span",field.crop,"crop-chip"));row.append(crop);
      row.append(makeText("td",field.observation.growth_stage),makeText("td",`${formatNumber(field.area_ha,2)} ha`));
      const health=document.createElement("td");health.className="health-cell";health.append(makeText("span",formatNumber(field.health_score),"health-number"));
      const meterWrap=document.createElement("span");meterWrap.className="health-meter";const meter=document.createElement("meter");meter.min=0;meter.max=100;meter.value=field.health_score;
      meter.setAttribute("aria-label",`Health score ${field.health_score} out of 100`);meterWrap.append(meter);health.append(meterWrap);row.append(health);
      const risk=document.createElement("td");risk.append(makeText("span",field.risk_level,`risk-badge ${field.risk_level}`));row.append(risk);
      const action=document.createElement("td"),remove=makeText("button","×","row-action");remove.type="button";remove.setAttribute("aria-label",`Delete ${field.name}`);remove.title="Delete field";
      remove.addEventListener("click",()=>deleteField(field));action.append(remove);row.append(action);tbody.append(row);
    });
  }

  function renderAnalytics(report) {
    ui.analytics=report;const stats=$("#analytics-stats");stats.replaceChildren();
    [["OBSERVATIONS",formatNumber(report.field_count,0)],["MEAN HEALTH",`${formatNumber(report.average_health,1)}/100`],["INDICATIVE YIELD",`${formatNumber(report.expected_yield_tonnes,2)} t`]].forEach(([label,value])=>{
      const item=document.createElement("div");item.className="analytics-stat";item.append(makeText("span",label),makeText("strong",value));stats.append(item);
    });
    const host=$("#health-trend");host.replaceChildren();
    if(!report.daily_trend.length)host.append(makeText("div","No saved observations in this time window.","empty-inline"));
    else{
      const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");svg.setAttribute("viewBox","0 0 640 220");svg.setAttribute("role","img");svg.setAttribute("aria-label","Daily average crop-health scores from zero to one hundred");
      const add=(tag,attrs,label)=>{const node=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([key,value])=>node.setAttribute(key,String(value)));if(label)node.textContent=label;svg.append(node);return node;};
      const left=46,right=620,top=18,bottom=180;
      [0,50,100].forEach(value=>{const y=bottom-(value/100)*(bottom-top);add("line",{x1:left,y1:y,x2:right,y2:y,class:"chart-gridline"});add("text",{x:left-10,y:y+4,"text-anchor":"end",class:"chart-axis-label"},String(value));});
      const trend=report.daily_trend,xFor=i=>trend.length===1?(left+right)/2:left+(i/(trend.length-1))*(right-left),yFor=v=>bottom-(Math.max(0,Math.min(100,v))/100)*(bottom-top);
      add("polyline",{points:trend.map((item,i)=>`${xFor(i)},${yFor(item.average_health)}`).join(" "),class:"health-trend-line"});
      trend.forEach((item,i)=>add("circle",{cx:xFor(i),cy:yFor(item.average_health),r:4,class:"health-trend-point"}));
      [0,Math.floor((trend.length-1)/2),trend.length-1].filter((v,i,a)=>a.indexOf(v)===i).forEach(i=>add("text",{x:xFor(i),y:205,"text-anchor":i===0?"start":i===trend.length-1?"end":"middle",class:"chart-axis-label"},trend[i].date));
      host.append(svg);
    }
    const stressors=$("#top-stressors");stressors.replaceChildren();
    if(!report.top_stressors.length)stressors.append(makeText("div","No stress signals recorded in this window.","empty-inline"));
    else{
      const maximum=Math.max(...report.top_stressors.map(item=>item.occurrences),1);
      report.top_stressors.forEach(item=>{const row=document.createElement("div");row.className="stressor-row";const label=document.createElement("div");label.className="stressor-label";
        label.append(makeText("span",item.label),makeText("strong",formatNumber(item.occurrences,0)));const track=document.createElement("div");track.className="stressor-track";
        const bar=document.createElement("span");bar.style.width=`${item.occurrences/maximum*100}%`;track.append(bar);row.append(label,track);stressors.append(row);});
    }
  }

  function renderAudit(page) {
    ui.audit = page;
    const host = $("#activity-list");
    host.replaceChildren();
    if (!page.items.length) {
      host.append(makeText("div", "No field mutations have been recorded yet.", "empty-inline"));
      return;
    }
    const labels = {
      "field.created": "Field registered",
      "field.deleted": "Field removed",
    };
    page.items.forEach((event) => {
      const row = document.createElement("article"); row.className = "activity-row";
      const marker = makeText("span", event.event_type === "field.deleted" ? "−" : "+", "activity-marker");
      marker.setAttribute("aria-hidden", "true");
      const content = document.createElement("div"); content.className = "activity-content";
      const title = makeText("strong", labels[event.event_type] || event.event_type, "activity-title");
      const detail = makeText("span", `${event.actor.replaceAll("_", " ")} · field ${event.resource_id.slice(0, 8)} · request ${event.request_id.slice(0, 8)}`, "activity-detail");
      content.append(title, detail);
      const time = makeText("time", new Date(event.occurred_at).toLocaleString(), "activity-time");
      time.dateTime = event.occurred_at;
      row.append(marker, content, time);
      host.append(row);
    });
  }

  async function loadDashboard() {
    const days=Number($("#analytics-window").value||30);
    const [summary,analytics,audit]=await Promise.all([
      api("/api/v1/summary"),
      api(`/api/v1/analytics?days=${days}`),
      api("/api/v1/audit?limit=12"),
    ]);
    renderSummary(summary);renderAnalytics(analytics);renderAudit(audit);await loadFields();
  }
  async function loadFields() {
    const params=new URLSearchParams({limit:String(ui.pageSize),offset:String(ui.fieldPage*ui.pageSize)});
    const search=$("#field-search").value.trim(),crop=$("#crop-filter").value,risk=$("#risk-filter").value;
    if(search)params.set("search",search);if(crop)params.set("crop",crop);if(risk)params.set("risk_level",risk);
    const page=await api(`/api/v1/fields?${params.toString()}`);
    ui.fields=page.items;ui.fieldTotal=page.total;ui.fieldHasMore=page.has_more;renderFields();
  }
  async function loadAnalytics(){const days=Number($("#analytics-window").value||30);renderAnalytics(await api(`/api/v1/analytics?days=${days}`));}

  async function loadConfig() {
    const config = await api("/api/v1/config");
    const cropSelect = $("#crop-select"); cropSelect.replaceChildren();
    config.crops.forEach((crop) => cropSelect.add(new Option(crop, crop)));
    const stageSelect = $("#stage-select"); stageSelect.replaceChildren();
    config.growth_stages.forEach((stage) => stageSelect.add(new Option(stage, stage)));
    const cropFilter=$("#crop-filter");config.crops.forEach(crop=>cropFilter.add(new Option(crop,crop)));
  }

  function openFieldDialog() {
    $("#form-error").textContent = "";
    $("#field-dialog").showModal();
  }

  async function deleteField(field) {
    if (!window.confirm(`Remove ${field.name} from the field register? This cannot be undone.`)) return;
    try {
      await api(`/api/v1/fields/${encodeURIComponent(field.id)}`, { method: "DELETE" });
      if(ui.fields.length===1&&ui.fieldPage>0)ui.fieldPage-=1;
      await loadDashboard(); notify(`${field.name} was removed.`);
    } catch (error) { handleError(error); }
  }

  function handleError(error) {
    if (error instanceof ApiError && error.status === 401) { showAuth(); return; }
    notify(error.message || "Something went wrong.", true);
  }

  async function exportCsv() {
    if (!ui.fieldTotal) return;
    const button = $("#export-button");
    button.disabled = true;
    const filters = {
      search: $("#field-search").value.trim(),
      crop: $("#crop-filter").value,
      risk_level: $("#risk-filter").value,
    };
    try {
      const fields = [];
      let offset = 0;
      let hasMore = true;
      while (hasMore) {
        const params = new URLSearchParams({ limit: "200", offset: String(offset) });
        Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
        const page = await api(`/api/v1/fields?${params.toString()}`);
        if (!page.items.length && page.has_more) throw new Error("The export stopped because the server returned an empty page with more records pending.");
        fields.push(...page.items);
        offset += page.items.length;
        hasMore = page.has_more;
        if (offset > 1_000_000) throw new Error("The export exceeded the supported pagination range. Narrow the filters and try again.");
      }
      const columns = ["name", "location", "crop", "growth_stage", "area_ha", "ndvi", "soil_moisture_pct", "soil_ph", "temperature_c", "rainfall_7d_mm", "days_after_sowing", "health_score", "risk_level", "estimated_yield_t_ha", "estimated_total_yield_tonnes"];
      const rows = [columns.join(",")];
      fields.forEach((field) => {
        const record = { ...field.observation, health_score: field.health_score, risk_level: field.risk_level,
          estimated_yield_t_ha: field.analysis.estimated_yield_t_ha,
          estimated_total_yield_tonnes: field.analysis.estimated_total_yield_tonnes };
        rows.push(columns.map((key) => csvCell(record[key])).join(","));
      });
      const blob = new Blob(["\uFEFF", rows.join("\r\n")], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob); const link = document.createElement("a");
      link.href = url; link.download = `chime-fields-${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.append(link); link.click(); link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      notify(`Exported ${formatNumber(fields.length, 0)} filtered field records.`);
    } catch (error) { handleError(error); }
    finally { button.disabled = ui.fields.length === 0; }
  }

  function csvCell(value) {
    let text = String(value ?? "");
    // Only untrusted text fields need formula-prefix neutralization; numeric negatives remain numeric.
    if (typeof value === "string" && /^[\u0000-\u0020]*[=+\-@]/.test(text)) text = `'${text}`;
    return `"${text.replaceAll('"', '""')}"`;
  }

  $("#add-field-button").addEventListener("click", openFieldDialog);
  $("#empty-add-button").addEventListener("click", openFieldDialog);
  $("#export-button").addEventListener("click", exportCsv);
  $("#field-search").addEventListener("input",()=>{window.clearTimeout(ui.searchTimer);ui.searchTimer=window.setTimeout(()=>{ui.fieldPage=0;loadFields().catch(handleError);},250);});
  $("#crop-filter").addEventListener("change",()=>{ui.fieldPage=0;loadFields().catch(handleError);});
  $("#risk-filter").addEventListener("change",()=>{ui.fieldPage=0;loadFields().catch(handleError);});
  $("#previous-page").addEventListener("click",()=>{if(ui.fieldPage>0){ui.fieldPage-=1;loadFields().catch(handleError);}});
  $("#next-page").addEventListener("click",()=>{if(ui.fieldHasMore){ui.fieldPage+=1;loadFields().catch(handleError);}});
  $("#analytics-window").addEventListener("change",()=>loadAnalytics().catch(handleError));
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
      form.reset(); ui.fieldPage=0; closeDialog("field-dialog"); await loadDashboard();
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
