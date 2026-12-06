"use strict";

const data = window.EXPERIMENT_DATA ?? { runs: [] };
const runs = data.runs ?? [];
const names = {
  pending_confirmation: "待确认", approved: "已确认", preparing: "准备中",
  launching: "启动中", running: "运行中", completed: "已完成",
  failed: "失败", interrupted: "已中断", stopped: "已停止", imported: "已归档",
};
const colors = ["#28775c", "#465e9c", "#b46331", "#816096", "#637f90", "#936e38"];
const byId = (id) => document.getElementById(id);
const stateOf = (run) => run.workflow?.state ?? run.status ?? "imported";
const labelOf = (run) => names[stateOf(run)] ?? stateOf(run);
const content = (value) => value == null || value === "" ? "—"
  : typeof value === "object" ? JSON.stringify(value) : String(value);
const stamp = (value) => value ? new Date(value).toLocaleString() : "尚未同步";
const audit = (run) => run.lastCheck?.at ?? run.snapshotAt;
const lastStep = (run) => run.steps?.at(-1)?.step ?? run.progress?.step;
let selected = runs[0]?.id;
let chartRuns = [];

function node(tag, text, className) {
  const item = document.createElement(tag);
  if (text != null) item.textContent = text;
  if (className) item.className = className;
  return item;
}

function matchingRuns() {
  const term = byId("search").value.trim().toLowerCase();
  const state = byId("state").value;
  return runs.filter((run) => (!state || stateOf(run) === state)
    && [run.id, run.name, run.model, run.dataset].some((value) =>
      String(value ?? "").toLowerCase().includes(term)));
}

function stats() {
  const stats = [
    ["全部实验", runs.length],
    ["待确认", runs.filter((run) => ["pending_confirmation", "preparing"].includes(stateOf(run))).length],
    ["运行中", runs.filter((run) => ["launching", "running"].includes(stateOf(run))).length],
    ["已完成", runs.filter((run) => stateOf(run) === "completed").length],
  ];
  for (const [title, value] of stats) {
    const item = node("div");
    item.append(node("dt", title), node("dd", value));
    byId("stats").append(item);
  }
}

function details(run) {
  const panel = byId("detail");
  if (!run) {
    panel.replaceChildren(node("h2", "实验详情"),
      node("p", "选择已登记的实验查看配置和原始证据。", "empty"));
    return;
  }
  const logDepth = location.pathname.includes("/experiment-dashboard/agent-workspace/") ? "../../" : "../";
  const list = node("dl");
  const fields = [
    ["状态", labelOf(run)], ["方案", run.workflow?.revision?.slice(0, 12)],
    ["模型", run.model], ["数据", run.dataset], ["位置", run.node], ["输出", run.folder],
    ["最近核验", audit(run) ? stamp(audit(run)) : undefined],
    ["证据", run.lastCheck?.sources?.join("\n")], ["检查点", run.checkpointLatest],
  ];
  for (const [key, value] of fields.filter(([, value]) => value != null && value !== "")) {
    list.append(node("dt", key), node("dd", content(value)));
  }
  panel.replaceChildren(node("h2", run.name || run.id), list);
  if (run.lastCheck?.access === "unavailable") {
    panel.append(node("p", "最近一次核验未能访问来源。", "muted"));
  }
  for (const value of new Set([run.lastCheck?.note, run.progressNote].filter(Boolean))) {
    panel.append(node("p", value));
  }
  if (/^[a-zA-Z0-9][a-zA-Z0-9_-]*$/.test(run.id)) {
    const link = node("a", "打开 task.md");
    link.href = logDepth + "experiments/" + encodeURIComponent(run.id) + "/task.md";
    panel.append(link);
  }
  if (run.results && Object.keys(run.results).length) {
    panel.append(node("h3", "最近结果"), node("pre", JSON.stringify(run.results, null, 2)));
  }
  if (run.effectiveConfig) {
    panel.append(node("h3", "实际生效配置"), node("pre", JSON.stringify(run.effectiveConfig, null, 2)));
  }
  if (run.plan || run.configText || run.config) {
    const more = node("details");
    more.append(node("summary", "实验配置"), node("pre",
      run.plan ? JSON.stringify(run.plan, null, 2) : run.configText || JSON.stringify(run.config, null, 2)));
    panel.append(more);
  }
}

function table() {
  chartRuns = matchingRuns();
  const body = byId("runs");
  body.replaceChildren();
  if (!chartRuns.some((run) => run.id === selected)) selected = chartRuns[0]?.id;
  if (!chartRuns.length) {
    const row = node("tr");
    const cell = node("td", runs.length ? "没有符合筛选条件的实验。" : "登记第一项实验后，记录将显示在这里。", "empty");
    cell.colSpan = 4;
    row.append(cell);
    body.append(row);
  }
  for (const run of chartRuns) {
    const row = node("tr");
    row.dataset.selected = String(run.id === selected);
    const name = node("td");
    const button = node("button", run.name || run.id, "run-name");
    button.type = "button";
    button.addEventListener("click", () => {
      selected = run.id;
      table();
      [...byId("runs").querySelectorAll(".run-name")][chartRuns.indexOf(run)]?.focus();
    });
    name.append(button);
    const status = node("td");
    const badge = node("span", labelOf(run), "badge");
    badge.dataset.state = stateOf(run);
    status.append(badge);
    const step = lastStep(run);
    const progress = step == null ? "—" : run.total ? step + " / " + run.total : step;
    row.append(name, status, node("td", progress), node("td", audit(run) ? stamp(audit(run)) : "—"));
    body.append(row);
  }
  details(chartRuns.find((run) => run.id === selected));
  metricOptions();
  plot();
}

function metricOptions() {
  const select = byId("metric");
  const old = select.value;
  const keys = new Set();
  for (const run of chartRuns) for (const row of run.steps ?? []) {
    for (const [key, value] of Object.entries(row)) {
      if (key !== "step" && key !== "training/global_step" && Number.isFinite(value)) keys.add(key);
    }
  }
  select.replaceChildren(...(keys.size ? [...keys].sort().map((key) => new Option(key, key))
    : [new Option("暂无指标", "")]));
  if (keys.has(old)) select.value = old;
  else if (keys.has(data.primaryMetric)) select.value = data.primaryMetric;
  select.disabled = !keys.size;
}

function plot() {
  const canvas = byId("chart");
  const context = canvas.getContext("2d");
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height || !context) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  context.scale(ratio, ratio);
  const metric = byId("metric").value;
  const series = chartRuns.map((run, index) => ({
    name: run.name ?? run.id, color: colors[index % colors.length],
    points: (run.steps ?? []).filter((row) => Number.isFinite(row.step) && Number.isFinite(row[metric])),
  })).filter((run) => run.points.length);
  const legend = byId("legend");
  legend.replaceChildren();
  byId("chart-empty").hidden = series.length > 0;
  if (!series.length) return;
  let min = Infinity;
  let max = -Infinity;
  let first = Infinity;
  let last = 0;
  for (const { points } of series) for (const point of points) {
    min = Math.min(min, point[metric]);
    max = Math.max(max, point[metric]);
    first = Math.min(first, point.step);
    last = Math.max(last, point.step);
  }
  const padding = max === min ? Math.max(0.005, Math.abs(max) * 0.08) : (max - min) * 0.07;
  min -= padding;
  max += padding;
  const left = 54;
  const right = width - 15;
  const top = 16;
  const bottom = height - 29;
  const x = (step) => first === last ? (left + right) / 2
    : left + (step - first) / (last - first) * (right - left);
  const y = (value) => bottom - (value - min) / (max - min) * (bottom - top);
  context.font = "11px monospace";
  for (let i = 0; i <= 4; i++) {
    const value = min + i * (max - min) / 4;
    context.beginPath();
    context.moveTo(left, y(value));
    context.lineTo(right, y(value));
    context.strokeStyle = "#d6e2dc";
    context.lineWidth = 1;
    context.stroke();
    context.fillStyle = "#516860";
    context.textAlign = "right";
    context.fillText(Number(value.toPrecision(3)), left - 7, y(value) + 4);
  }
  const ticks = new Set(first === last ? [first]
    : Array.from({ length: 5 }, (_, index) => Math.round(first + index * (last - first) / 4)));
  context.textAlign = "center";
  for (const tick of ticks) context.fillText(tick, x(tick), bottom + 18);
  for (const { name, color, points } of series) {
    context.beginPath();
    points.forEach((point, index) => {
      if (index === 0) context.moveTo(x(point.step), y(point[metric]));
      else context.lineTo(x(point.step), y(point[metric]));
    });
    context.strokeStyle = color;
    context.lineWidth = 2.2;
    context.stroke();
    context.fillStyle = color;
    for (const point of points) {
      context.beginPath();
      context.arc(x(point.step), y(point[metric]), 2.8, 0, Math.PI * 2);
      context.fill();
    }
    const item = node("span", name);
    const line = node("i");
    line.style.background = color;
    item.prepend(line);
    legend.append(item);
  }
}

byId("project").textContent = data.projectName ?? "工作区";
byId("sync").textContent = data.syncedAt ? "最新同步 · " + stamp(data.syncedAt) : "尚未同步";
for (const state of new Set(runs.map(stateOf))) byId("state").add(new Option(names[state] ?? state, state));
byId("search").addEventListener("input", table);
byId("state").addEventListener("change", table);
byId("metric").addEventListener("change", plot);
if (typeof ResizeObserver === "function") new ResizeObserver(plot).observe(byId("chart").parentElement);
else window.addEventListener("resize", plot);
stats();
table();
