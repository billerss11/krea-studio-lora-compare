import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { buildHDResultActions } from "./hd.js";

const RESULT_NODE = "KreaStudioCompareResult";
const OVERVIEW_NODE = "KreaStudioCompareOverview";
const STYLE = document.createElement("style");
STYLE.textContent = [
  ".krea-compare { height: 100%; min-height: 229px; box-sizing: border-box; padding: 3px 2px 7px; display: flex; flex-direction: column; gap: 5px; color: #d7e3e9; font: 12px system-ui, sans-serif; }",
  ".krea-compare:has(.krea-compare-hd:not([hidden])) { min-height: 253px; }",
  ".krea-compare [hidden] { display: none !important; }",
  ".krea-compare-toolbar, .krea-compare-labels { display: flex; justify-content: space-between; align-items: center; gap: 5px; min-height: 20px; }",
  ".krea-compare-toolbar select { min-width: 0; max-width: 100%; text-overflow: ellipsis; color: inherit; background: #222c32; border: 1px solid #495960; border-radius: 4px; font: inherit; }",
  ".krea-compare-stage { position: relative; min-height: 146px; flex: 1; isolation: isolate; overflow: hidden; background: #141d22; border: 1px solid #42555d; border-radius: 5px; user-select: none; }",
  ".krea-compare-stage[data-slider] { cursor: ew-resize; touch-action: none; }",
  ".krea-compare-stage img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; pointer-events: none; }",
  ".krea-compare-stage img:nth-of-type(2) { background: #141d22; clip-path: inset(0 0 0 var(--split, 50%)); }",
  ".krea-compare-divider { position: absolute; inset: 0 auto 0 var(--split, 50%); width: 2px; background: #e6f7f7; box-shadow: 0 0 4px #162024; pointer-events: none; }",
  ".krea-compare-divider::after { content: ''; position: absolute; top: 50%; left: 50%; width: 13px; height: 13px; border: 1px solid #233137; border-radius: 50%; background: #e6f7f7; transform: translate(-50%, -50%); }",
  ".krea-compare-status { position: absolute; inset: 0; display: grid; place-content: center; color: #aabbc4; }",
  ".krea-compare input[type=range] { width: 100%; margin: 0; min-height: 12px; accent-color: #8ed8cb; }",
  ".krea-compare-labels a { min-width: 0; color: #c9e3e6; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; text-decoration: none; }",
  ".krea-compare-labels a:hover { text-decoration: underline; }",
].join("\n");
document.head.append(STYLE);

function create(tag, parent, className) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  parent.append(element);
  return element;
}

function imageUrl(record) {
  const params = new URLSearchParams({
    filename: record.filename,
    subfolder: record.subfolder,
    type: record.type,
  });
  return api.apiURL("/view?" + params);
}

function option(select, value, text) {
  const element = create("option", select);
  element.value = value;
  element.textContent = text;
}

function collectGroups(files) {
  const groups = new Map();
  for (const file of files) {
    const key = [file.prompt_index, file.batch_index, file.seed].join("/");
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(file);
  }
  return Array.from(groups.values()).sort((left, right) =>
    left[0].prompt_index - right[0].prompt_index || left[0].batch_index - right[0].batch_index
  );
}

function buildPreview(node) {
  if (node.kreaComparePreview) return node.kreaComparePreview;

  const root = document.createElement("div");
  root.className = "krea-compare";
  const toolbar = create("div", root, "krea-compare-toolbar");
  const groupSelect = create("select", toolbar);
  groupSelect.setAttribute("aria-label", "提示词与图像");
  const leftSelect = create("select", toolbar);
  leftSelect.setAttribute("aria-label", "左侧方案");
  const rightSelect = create("select", toolbar);
  rightSelect.setAttribute("aria-label", "右侧方案");
  const stage = create("div", root, "krea-compare-stage");
  const leftImage = create("img", stage);
  const rightImage = create("img", stage);
  for (const image of [leftImage, rightImage]) {
    image.decoding = "async";
    image.loading = "lazy";
    image.draggable = false;
  }
  const divider = create("div", stage, "krea-compare-divider");
  const status = create("div", stage, "krea-compare-status");
  status.setAttribute("role", "status");
  const range = create("input", root);
  range.type = "range";
  range.min = "0";
  range.max = "100";
  range.value = "50";
  range.setAttribute("aria-label", "对比分割线");
  const labels = create("div", root, "krea-compare-labels");
  const leftLink = create("a", labels);
  const rightLink = create("a", labels);
  for (const link of [leftLink, rightLink]) {
    link.target = "_blank";
    link.rel = "noopener";
  }
  const setHDActions = buildHDResultActions(node, root);

  let groups = [];
  let selected = [];
  let left = 0;
  let right = 1;
  let dragPointer = null;

  function setSplit(value) {
    range.value = String(value);
    stage.style.setProperty("--split", range.value + "%");
  }

  function display(record, image, link) {
    image.hidden = link.hidden = !record;
    if (!record) {
      image.removeAttribute("src");
      link.removeAttribute("href");
      return;
    }
    const url = imageUrl(record);
    const label = record.profile + " · " + record.label;
    if (link.getAttribute("href") !== url) image.src = url;
    image.alt = label;
    link.href = url;
    link.textContent = label;
    link.title = "打开原图 " + label;
  }

  function updatePair() {
    const hasPair = selected.length >= 2;
    leftSelect.value = String(left);
    rightSelect.value = String(right);
    const leftRecord = selected[left];
    const rightRecord = hasPair ? selected[right] : null;
    display(leftRecord, leftImage, leftLink);
    display(rightRecord, rightImage, rightLink);
    setHDActions(leftRecord, rightRecord);
    stage.toggleAttribute("data-slider", hasPair);
    labels.hidden = selected.length === 0;
    divider.hidden = range.hidden = !hasPair;
  }

  function selectGroup() {
    selected = [...(groups[Number(groupSelect.value)] ?? [])]
      .sort((a, b) => a.profile.localeCompare(b.profile));
    left = 0;
    right = 1;
    leftSelect.replaceChildren();
    rightSelect.replaceChildren();
    for (const [index, file] of selected.entries()) {
      option(leftSelect, String(index), file.profile);
      option(rightSelect, String(index), file.profile);
    }
    leftSelect.hidden = rightSelect.hidden = selected.length <= 2;
    toolbar.hidden = groups.length <= 1 && selected.length <= 2;
    setSplit(50);
    updatePair();
  }

  function setFiles(files, didRun) {
    groups = collectGroups(files);
    groupSelect.replaceChildren();
    for (const [index, group] of groups.entries()) {
      const file = group[0];
      option(groupSelect, String(index),
        "提示词 " + (file.prompt_index + 1) + " · 图像 " + (file.batch_index + 1) + " · 种子 " + file.seed);
    }
    groupSelect.hidden = groups.length <= 1;
    groupSelect.value = "0";
    status.textContent = didRun ? "此模型未启用" : "运行后显示对比图";
    status.hidden = groups.length > 0;
    selectGroup();
  }

  function drag(event) {
    const bounds = stage.getBoundingClientRect();
    if (bounds.width > 0) {
      setSplit(Math.round(100 * Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width))));
    }
  }

  groupSelect.addEventListener("change", selectGroup);
  leftSelect.addEventListener("change", () => {
    const next = Number(leftSelect.value);
    if (next === right) right = left;
    left = next;
    updatePair();
  });
  rightSelect.addEventListener("change", () => {
    const next = Number(rightSelect.value);
    if (next === left) left = right;
    right = next;
    updatePair();
  });
  range.addEventListener("input", () => setSplit(range.value));
  stage.addEventListener("pointerdown", (event) => {
    if (selected.length < 2 || event.button !== 0) return;
    dragPointer = event.pointerId;
    stage.setPointerCapture(dragPointer);
    drag(event);
  });
  stage.addEventListener("pointermove", (event) => {
    if (dragPointer === event.pointerId) drag(event);
  });
  stage.addEventListener("lostpointercapture", () => { dragPointer = null; });
  root.addEventListener("pointerdown", (event) => event.stopPropagation());
  root.addEventListener("keydown", (event) => event.stopPropagation());

  const widget = node.addDOMWidget("LoRA 对比预览", "krea_compare", root, {
    serialize: false,
    hideOnZoom: false,
    getMinHeight: () => root.querySelector(".krea-compare-hd:not([hidden])") ? 260 : 236,
  });
  widget.serialize = false;
  setFiles([], false);
  return (node.kreaComparePreview = { setFiles });
}

function buildOverviewStatus(node) {
  if (node.kreaOverviewStatus) return node.kreaOverviewStatus;

  const status = document.createElement("div");
  status.setAttribute("role", "status");
  Object.assign(status.style, { color: "#aabbc4", padding: "3px 8px", font: "12px system-ui, sans-serif" });
  status.textContent = "运行后显示汇总图";
  const statusHeight = 22;
  const widget = node.addDOMWidget("汇总状态", "krea_comparison_status", status, {
    serialize: false,
    margin: 0,
    getMinHeight: () => statusHeight,
    getMaxHeight: () => statusHeight,
  });
  widget.serialize = false;
  return (node.kreaOverviewStatus = { element: status, widget });
}

function clearOverviewPreview(node) {
  node.imgs = [];
  node.images = [];
  node.imageIndex = null;
  node.preview = undefined;
  const index = node.widgets?.findIndex((widget) => widget.name === "$$canvas-image-preview") ?? -1;
  if (index >= 0) {
    node.widgets[index].onRemove?.();
    node.widgets.splice(index, 1);
  }
}

app.registerExtension({
  name: "kreaStudio.compareResults",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name === OVERVIEW_NODE) {
      const originalDraw = nodeType.prototype.onDrawBackground;
      nodeType.prototype.onDrawBackground = function (...args) {
        if (this.kreaOverviewIsEmpty) {
          // A prior image request can finish after the empty result arrives.
          if (this.imgs?.length) clearOverviewPreview(this);
          return;
        }
        return originalDraw?.apply(this, args);
      };
      const originalCreated = nodeType.prototype.onNodeCreated;
      nodeType.prototype.onNodeCreated = function (...args) {
        const result = originalCreated?.apply(this, args);
        buildOverviewStatus(this);
        return result;
      };
      const originalExecuted = nodeType.prototype.onExecuted;
      nodeType.prototype.onExecuted = function (output) {
        originalExecuted?.call(this, output);
        if (!Array.isArray(output?.images)) return;
        const { element, widget } = buildOverviewStatus(this);
        this.kreaOverviewIsEmpty = output.images.length === 0;
        element.hidden = widget.hidden = !this.kreaOverviewIsEmpty;
        if (this.kreaOverviewIsEmpty) {
          element.textContent = "未启用对比模型";
          clearOverviewPreview(this);
        }
        this.arrange?.();
        this.setDirtyCanvas(true, true);
      };
      return;
    }
    if (nodeData.name !== RESULT_NODE) return;
    const originalCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      const result = originalCreated?.apply(this, args);
      buildPreview(this);
      return result;
    };
    const originalExecuted = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (output) {
      originalExecuted?.call(this, output);
      if (Array.isArray(output?.comparison_images)) {
        buildPreview(this).setFiles(output.comparison_images, true);
        this.arrange?.();
        this.setDirtyCanvas(true, true);
      }
    };
  },
});
