import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const CONTROLS = "KreaStudioHDControls";
const SOURCE = "KreaStudioHDSource";
const LOAD = "KreaStudioHDLoad";
const SAVE = "KreaStudioHDSave";
const PICK = "KreaStudioHDPick";
const ORIGINALS_URL = "/krea-studio-lora-compare/hd-originals";
const actions = new Map();
let submitting = false;

const style = document.createElement("style");
style.textContent = [
  ".krea-hd-picker, .krea-compare-hd { color: #d7e3e9; font: 12px system-ui, sans-serif; }",
  ".krea-hd-picker { height: 100%; padding: 3px 2px; box-sizing: border-box; }",
  ".krea-hd-fields, .krea-compare-hd { display: flex; align-items: center; gap: 5px; min-width: 0; }",
  ".krea-hd-picker [hidden], .krea-compare-hd[hidden] { display: none !important; }",
  ".krea-hd-fields :is(input, select), .krea-hd-button { color: inherit; background: #222c32; border: 1px solid #495960; border-radius: 4px; font: inherit; padding: 2px 6px; min-width: 0; }",
  ".krea-hd-fields input { flex: 0 1 124px; }",
  ".krea-hd-fields select { flex: 1 1 100px; text-overflow: ellipsis; }",
  ".krea-hd-button { cursor: pointer; white-space: nowrap; flex-shrink: 0; }",
  ".krea-hd-button:disabled { opacity: .55; cursor: default; }",
  ".krea-hd-status { display: block; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: #aabbc4; }",
  ".krea-hd-messages { display: flex; justify-content: space-between; gap: 8px; margin-top: 5px; }",
  ".krea-hd-messages .krea-hd-status { flex: 0 1 auto; }",
  ".krea-hd-messages .krea-hd-status:last-child { flex-shrink: 0; }",
  ".krea-hd-status a, .krea-hd-fields a { color: #a4dfd6; white-space: nowrap; }",
].join("\n");
document.head.append(style);

function append(parent, tag, text = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  parent.append(element);
  return element;
}

function button(parent, text) {
  const element = append(parent, "button", text);
  element.type = "button";
  element.className = "krea-hd-button";
  return element;
}

function statusElement(parent) {
  const element = append(parent, "span");
  element.className = "krea-hd-status";
  element.setAttribute("role", "status");
  return element;
}

function status(element, message, url) {
  element.title = message;
  element.textContent = message;
  if (url) {
    element.textContent = "";
    const link = append(element, "a", message);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener";
  }
}

function viewUrl(record) {
  const params = new URLSearchParams({
    filename: record.filename, subfolder: record.subfolder, type: record.type,
  });
  return api.apiURL("/view?" + params);
}

function comparisonGraph(node) {
  const graph = app.rootGraph ?? app.graph;
  if (node.graph !== graph || !graph?.nodes?.some(n => n.type === CONTROLS) ||
      !graph.nodes.some(n => n.type === SAVE)) return null;
  return graph;
}

function linkId(value) {
  if (!Array.isArray(value) || value.length !== 2 || !Number.isInteger(value[1])) return null;
  return typeof value[0] === "string" ? value[0] : null;
}

export function singleHDPrompt(prompt, original) {
  const saves = Object.entries(prompt).filter(([, node]) => node.class_type === SAVE);
  if (saves.length !== 1) throw new Error("请检查 SeedVR2 保存节点是否已启用。");

  const [saveId, save] = saves[0];
  const sourceId = linkId(save.inputs.source);
  const controlsId = linkId(save.inputs.long_edge);
  const imageId = linkId(save.inputs.images);
  const posePrefix = imageId?.slice(0, imageId.lastIndexOf(":") + 1);
  if (prompt[sourceId]?.class_type !== SOURCE || prompt[controlsId]?.class_type !== CONTROLS || !posePrefix) {
    throw new Error("SeedVR2 连线不完整，请检查高清流程。");
  }

  const output = {};
  function visit(id) {
    if (Object.hasOwn(output, id)) return;
    if (id === sourceId) {
      output[id] = { class_type: PICK, inputs: { original } };
      return;
    }

    const node = prompt[id];
    if (!node) throw new Error("SeedVR2 缺少节点 " + id + "。");
    // Keep the Pose subgraph and its HD inputs only. The comparison rows stop at the replaced source.
    if (id !== saveId && id !== controlsId && node.class_type !== LOAD && !id.startsWith(posePrefix)) {
      throw new Error("SeedVR2 连到了高清流程之外的节点。");
    }
    output[id] = node;
    for (const value of Object.values(node.inputs)) {
      const inputId = linkId(value);
      if (inputId !== null) visit(inputId);
    }
  }
  visit(saveId);
  return { output, saveId };
}

async function queueOriginal(event, node, original, label, element, update) {
  if (!original || event.detail > 1) return;
  if (submitting) {
    status(element, "正在提交上一张图，请稍候。");
    return;
  }
  const graph = comparisonGraph(node);
  if (!graph) {
    status(element, "请打开带 SeedVR2 的 Krea LoRA 对比工作流。");
    return;
  }

  submitting = true;
  update(true);
  status(element, "正在提交 " + label);
  try {
    const snapshot = await (typeof app.ue_modified_prompt === "function"
      ? app.ue_modified_prompt()
      : app.graphToPrompt());
    if (comparisonGraph(node) !== graph) throw new Error("工作流已切换，请重试。");
    const { output, saveId } = singleHDPrompt(snapshot.output, original);
    const response = await api.queuePrompt(0, { output, workflow: snapshot.workflow }, {
      partialExecutionTargets: [saveId],
    });
    if (!response?.prompt_id) throw new Error("ComfyUI 未返回任务编号。");
    actions.set(response.prompt_id, { saveId, label, element, node });
    status(element, "已排队 · " + label);
  } catch (error) {
    status(element, "提交失败 · " + (error?.response?.error?.message || error?.message || String(error)));
  } finally {
    submitting = false;
    update(false);
  }
}

api.addEventListener("executed", ({ detail }) => {
  const action = actions.get(detail.prompt_id);
  if (!action || String(detail.node) !== action.saveId) return;
  actions.delete(detail.prompt_id);
  const image = detail.output?.images?.[0];
  status(action.element, image ? "打开高清图 · " + action.label : "高清已完成 · " + action.label,
    image ? viewUrl(image) : undefined);
  comparisonGraph(action.node)?.getNodeById(680)?.kreaHDPreview?.(detail.output?.images);
});

for (const event of ["execution_error", "execution_interrupted", "execution_success"]) {
  api.addEventListener(event, ({ detail }) => {
    const action = actions.get(detail.prompt_id);
    if (!action) return;
    actions.delete(detail.prompt_id);
    const message = {
      execution_error: detail.exception_message || "高清处理失败",
      execution_interrupted: "高清已取消",
      execution_success: "高清已完成",
    };
    status(action.element, message[event] + " · " + action.label);
  });
}

export function buildHDResultActions(node, root) {
  const row = append(root, "div");
  row.className = "krea-compare-hd";
  const left = button(row, "高清左图");
  const right = button(row, "高清右图");
  const message = statusElement(row);
  let leftFile;
  let rightFile;

  function show(leftRecord, rightRecord) {
    leftFile = leftRecord;
    rightFile = rightRecord;
    row.hidden = !leftFile || !comparisonGraph(node);
    right.hidden = !rightFile;
    left.textContent = rightFile ? "高清左图" : "只高清此图";
    for (const [control, file] of [[left, leftFile], [right, rightFile]]) {
      control.title = file ? [
        file.profile + " · " + file.label,
        "提示词 " + (file.prompt_index + 1),
        "图像 " + (file.batch_index + 1),
      ].join(" · ") : "";
    }
  }

  function bind(control, getFile) {
    control.addEventListener("click", (event) => {
      const file = getFile();
      if (!file || file.type !== "output") return;
      const original = [file.subfolder, file.filename].filter(Boolean).join("/").replaceAll("\\", "/");
      queueOriginal(event, node, original, control.title, message, (busy) => {
        left.disabled = right.disabled = busy;
      });
    });
  }
  bind(left, () => leftFile);
  bind(right, () => rightFile);
  return show;
}

function buildPicker(node) {
  const root = document.createElement("div");
  root.className = "krea-hd-picker";
  const fields = append(root, "div");
  fields.className = "krea-hd-fields";
  const search = append(fields, "input");
  search.type = "search";
  search.placeholder = "搜索原图";
  search.setAttribute("aria-label", "搜索已保存原图");
  const select = append(fields, "select");
  select.setAttribute("aria-label", "已保存原图");
  const refresh = button(fields, "刷新");
  const run = button(fields, "只高清此图");
  const open = append(fields, "a", "打开原图");
  open.target = "_blank";
  open.rel = "noopener";
  const messages = append(root, "div");
  messages.className = "krea-hd-messages";
  const message = statusElement(messages);
  const latest = statusElement(messages);
  latest.hidden = true;
  node.kreaHDPreview = (images) => {
    const image = images?.at(-1);
    if (!image) return;
    latest.hidden = false;
    status(latest, images.length === 1 ? "打开最新高清图" : "打开最新高清图 · 共 " + images.length + " 张",
      viewUrl(image));
  };
  let originals = new Map();
  let loading = false;
  let busy = false;
  let pending;
  let searchTimer;

  function update() {
    const record = originals.get(select.value);
    select.disabled = loading || !originals.size;
    run.disabled = loading || busy || !record;
    open.hidden = !record;
    select.title = record?.original ?? "";
    if (record) open.href = viewUrl(record);
  }

  async function load() {
    clearTimeout(searchTimer);
    pending?.abort();
    const request = new AbortController();
    pending = request;
    loading = true;
    status(message, "正在读取已保存原图…");
    update();
    const query = new URLSearchParams({ q: search.value.trim(), limit: "100" });
    try {
      const response = await api.fetchApi(ORIGINALS_URL + "?" + query, { signal: request.signal });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      if (request.signal.aborted) return;
      const previous = select.value;
      originals = new Map(data.originals.map((record) => [record.original, record]));
      select.replaceChildren(new Option("选择已保存原图", ""));
      for (const record of originals.values()) {
        const title = record.title || record.filename;
        const item = new Option(record.run ? title + " · " + record.run : title, record.original);
        item.title = record.original;
        select.add(item);
      }
      select.value = originals.has(previous) ? previous : "";
      status(message, !originals.size ? "没有找到对比原图。"
        : data.has_more ? "仅显示最近 100 张匹配原图，可用搜索缩小范围。" : "");
    } catch (error) {
      if (request.signal.aborted) return;
      originals.clear();
      select.replaceChildren(new Option("选择已保存原图", ""));
      status(message, "读取原图失败 · " + (error.message || String(error)));
    } finally {
      if (pending === request && !request.signal.aborted) {
        pending = undefined;
        loading = false;
        update();
      }
    }
  }

  search.addEventListener("input", () => {
    clearTimeout(searchTimer);
    pending?.abort();
    loading = true;
    update();
    searchTimer = setTimeout(load, 180);
  });
  refresh.addEventListener("click", load);
  select.addEventListener("change", update);
  run.addEventListener("click", (event) => {
    const record = originals.get(select.value);
    queueOriginal(event, node, record?.original, record?.title || record?.filename, message, (pending) => {
      busy = pending;
      update();
    });
  });
  root.addEventListener("pointerdown", (event) => event.stopPropagation());
  root.addEventListener("keydown", (event) => event.stopPropagation());

  const widgetHeight = 54;
  const widget = node.addDOMWidget("已保存原图", "krea_hd_picker", root, {
    serialize: false,
    hideOnZoom: false,
    getMinHeight: () => widgetHeight,
    getMaxHeight: () => widgetHeight,
  });
  widget.serialize = false;
  select.add(new Option("选择已保存原图", ""));
  load();
}

app.registerExtension({
  name: "kreaStudio.hdControls",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name === SAVE) {
      const onExecuted = nodeType.prototype.onExecuted;
      nodeType.prototype.onExecuted = function (output) {
        onExecuted?.call(this, output);
        const controls = comparisonGraph(this)?.nodes.find(n => n.type === CONTROLS);
        controls?.kreaHDPreview?.(output?.images);
      };
      return;
    }
    if (nodeData.name !== CONTROLS) return;
    const onCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      const result = onCreated?.apply(this, args);
      buildPicker(this);
      return result;
    };
  },
});
