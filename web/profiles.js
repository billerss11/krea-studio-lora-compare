import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const BRANCHES = [
  "Turbo FP8", "Turbo INT8", "Moody v8", "Realism v3",
  "Muse v4", "Lustify v1", "SNOFS Turbo V14", "Raw INT8 + SNOFS",
];
const LETTERS = ["A", "B", "C", "D"];
const NODE_HEIGHT = 365;
const NODE_WIDTH = 630;

function insertStyles() {
  if (document.getElementById("krea-compare-style")) return;
  const style = document.createElement("style");
  style.id = "krea-compare-style";
  style.textContent = `.kc-panel {
  --line: var(--border-color, #454a50);
  --field: var(--comfy-input-bg, #20242a);
  --muted: var(--descrip-text, #aeb6bd);
  --focus: #79c8c0;
  color: var(--fg-color, #ebedef);
  display: flex; flex-direction: column; gap: 6px;
  width: 100%; height: 100%; min-height: 303px; box-sizing: border-box;
  padding: 6px 5px; font: 13px/1.25 system-ui, "Microsoft YaHei UI", sans-serif;
  container-type: inline-size;
}
.kc-panel * { box-sizing: border-box; }
.kc-panel :where(button,select,input:not([type="checkbox"])) {
  font: inherit; color: inherit; background: var(--field); min-width: 0;
  border: 1px solid var(--line); border-radius: 4px; height: 27px; padding: 3px 7px;
}
.kc-panel button { cursor: pointer; }
.kc-panel :where(button,select,input):disabled { opacity: .55; cursor: default; }
.kc-panel :where(button,select,input):focus-visible { outline: 2px solid var(--focus); outline-offset: -2px; }
.kc-panel input[type="checkbox"] { accent-color: var(--focus); margin: 0 3px 0 0; vertical-align: middle; }
.kc-panel :where(label, button) { white-space: nowrap; }
.kc-panel :where(span,select,button) { min-width: 0; }
.kc-heading, .kc-controls, .kc-profile, .kc-view, .kc-footer:not([hidden]) { display: flex; align-items: center; gap: 8px; }
.kc-heading, .kc-profile { justify-content: space-between; }
.kc-muted, .kc-caption { color: var(--muted); font-size: 12px; }
.kc-caption:empty { display: none; }
.kc-branches { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 4px 7px; }
.kc-branches label {
  padding: 3px 4px; overflow: hidden; text-overflow: ellipsis;
  color: var(--muted); cursor: pointer;
}
.kc-branches label:has(input:checked) { color: inherit; font-weight: 600; }
.kc-controls { flex-wrap: wrap; padding-top: 7px; border-top: 1px solid var(--line); }
.kc-controls label { display: inline-flex; align-items: center; gap: 4px; }
.kc-count { margin-left: auto; }
.kc-tabs { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 5px; }
.kc-tabs button { text-overflow: ellipsis; overflow: hidden; text-align: left; }
.kc-tabs button[aria-current="true"] { border-bottom: 2px solid var(--focus); font-weight: 700; }
.kc-tabs button[data-active="false"] { color: var(--muted); }
.kc-profile input[type="text"] { flex: 1; }
.kc-scroll { min-height: 63px; flex: 1; overflow: auto; padding: 2px 3px 2px 0; }
.kc-loras, .kc-picker-results { display: grid; gap: 5px; align-content: start; }
.kc-row { display: grid; grid-template-columns: minmax(40px,1fr) 76px auto auto 27px; gap: 6px; align-items: center; }
.kc-row button:first-child { overflow: hidden; text-overflow: ellipsis; text-align: left; }
.kc-row input[type="number"] { font-variant-numeric: tabular-nums; }
.kc-order { display: flex; gap: 3px; }
.kc-order button { width: 25px; padding: 0; text-align: center; }
.kc-view button[aria-pressed="true"] { border-bottom: 2px solid var(--focus); font-weight: 700; }
.kc-matrix { width: 100%; border-spacing: 0; table-layout: fixed; font-size: 12px; }
.kc-matrix :where(th,td) {
  border-bottom: 1px solid var(--line); padding: 5px; vertical-align: middle;
}
.kc-matrix th { text-align: left; }
.kc-matrix thead th {
  position: sticky; top: 0; z-index: 1; background: var(--comfy-menu-bg, #292d32);
}
.kc-matrix tbody th { font-weight: 500; overflow-wrap: anywhere; }
.kc-matrix-profile, .kc-matrix-cell { display: flex; align-items: center; gap: 4px; }
.kc-matrix-profile input[type="text"], .kc-matrix-cell input[type="number"] { width: 100%; }
.kc-matrix-cell[data-active="false"] input[type="number"] { opacity: .62; }
.kc-matrix-cell input[type="number"] { font-variant-numeric: tabular-nums; padding-inline: 4px; }
.kc-matrix-cell button { max-width: 100%; }
.kc-footer label { display: flex; align-items: center; gap: 4px; }
.kc-picker-header { display: flex; gap: 5px; padding-bottom: 5px; position: sticky; top: 0; background: var(--comfy-menu-bg, #292d32); }
.kc-picker-header input { flex: 1; }
.kc-picker-results button { text-align: left; overflow: hidden; text-overflow: ellipsis; }
.kc-add { align-self: start; }
@container (max-width: 515px) {
  .kc-branches { grid-template-columns: repeat(2,minmax(0,1fr)); }
}`;
  document.head.append(style);
}

function element(tag, content = "", className = "") {
  const item = document.createElement(tag);
  if (content) item.textContent = content;
  item.className = className;
  return item;
}

function button(text, action, title = text) {
  const item = element("button", text);
  item.type = "button";
  item.title = title;
  item.setAttribute("aria-label", title);
  item.addEventListener("click", action);
  return item;
}

function select(items, value, label) {
  const item = element("select");
  item.setAttribute("aria-label", label);
  for (const [key, text] of items) item.add(new Option(text, key));
  item.value = value;
  return item;
}

function checkbox(text, checked, action) {
  const label = element("label");
  const input = element("input");
  input.type = "checkbox";
  input.checked = checked;
  input.addEventListener("change", () => action(input.checked));
  label.append(input, document.createTextNode(text));
  return { label, input };
}

function inputField(type, value, label) {
  const item = element("input");
  item.type = type;
  item.value = value;
  item.setAttribute("aria-label", label);
  return item;
}

function modelName(path) {
  return path.replaceAll("\\", "/").split("/").at(-1).replace(/\.[^.]+$/, "");
}

function normalizeScope(scope = {}) {
  return {
    count: Number.isInteger(scope?.count) && scope.count >= 1 && scope.count <= 4 ? scope.count : 2,
    profiles: LETTERS.map((_, index) => {
      const profile = scope?.profiles?.[index];
      return {
        name: typeof profile?.name === "string" ? profile.name : "",
        enabled: profile?.enabled !== false,
        loras: Array.isArray(profile?.loras) ? profile.loras.map((row) => ({
          name: typeof row?.name === "string" ? row.name : "",
          strength: Number.isFinite(row?.strength) ? row.strength : 1,
          enabled: row?.enabled !== false,
        })) : [],
      };
    }),
  };
}

function readState(value) {
  const data = JSON.parse(value);
  if (data?.version !== 1 || !Array.isArray(data.enabled)) throw new Error("Unsupported settings");
  return {
    version: 1,
    enabled: BRANCHES.filter((branch) => data.enabled.includes(branch)),
    global: normalizeScope(data.global),
    overrides: Object.fromEntries(BRANCHES.filter((branch) => data.overrides?.[branch]).map((branch) => [
      branch, { enabled: data.overrides[branch].enabled === true, ...normalizeScope(data.overrides[branch]) },
    ])),
  };
}

let pendingChange;
function rememberEdit(node) {
  node.setDirtyCanvas?.(true, true);
  clearTimeout(pendingChange);
  pendingChange = setTimeout(() => {
    const tracker = (app.extensionManager?.workflow?.activeWorkflow
      ?? app.workflowManager?.activeWorkflow)?.changeTracker;
    if (tracker?.captureCanvasState) tracker.captureCanvasState();
    else tracker?.checkState?.();
  }, 100);
}

function hideNativeWidget(widget) {
  // Keep the ordinary STRING widget in the prompt and the workflow.
  widget.hidden = true;
  widget.options ??= {};
  widget.options.hidden = true;
  widget.computeSize = () => [0, -4];
  widget.computeLayoutSize = () => ({ minWidth: 0, minHeight: 0 });
  widget.draw = () => {};
  if (widget.element) widget.element.style.display = "none";
  if (widget.inputEl) widget.inputEl.style.display = "none";
}

let request;
function installedLoras() {
  if (!request) {
    request = api.fetchApi("/models/loras")
      .then((response) => {
        if (!response.ok) throw new Error("Unable to read installed LoRAs");
        return response.json();
      })
      .then((files) => {
        if (!Array.isArray(files)) throw new Error("Invalid LoRA response");
        return files.filter((file) => typeof file === "string");
      })
      .finally(() => { request = null; });
  }
  return request;
}

function mountPanel(node, storage, defaultValue) {
  insertStyles();
  hideNativeWidget(storage);
  const root = element("div", "", "kc-panel");
  const body = element("div", "", "kc-scroll kc-loras");
  const footer = element("div", "", "kc-footer");
  const add = button("+ 添加 LoRA", () => openPicker());
  add.className = "kc-add";

  let state, savedValue, malformed;
  let branch = "";
  let column = 1;
  let view = "matrix";
  let pickerSession = null;
  let removed = false;

  const override = () => state.overrides[branch];
  const scope = () => override()?.enabled ? override() : state.global;
  const profile = () => scope().profiles[column];
  const editable = () => !branch || !!override()?.enabled;

  function commit(repaint = true) {
    savedValue = JSON.stringify(state);
    malformed = false;
    storage.value = savedValue;
    rememberEdit(node);
    if (repaint) render();
  }

  function sync() {
    hideNativeWidget(storage);
    if (removed || (state && savedValue === storage.value)) return;
    savedValue = storage.value;
    pickerSession = null;
    malformed = false;
    try {
      state = readState(savedValue);
    } catch {
      malformed = true;
      state = readState(defaultValue);
    }
    column = Math.min(column, scope().count - 1);
    render();
  }

  function strengthField(row, label) {
    const strength = inputField("number", row.strength, label);
    strength.step = "0.05";
    strength.title = "LoRA 强度，可输入负值";
    strength.disabled = !editable();
    strength.addEventListener("input", () => {
      if (!Number.isFinite(strength.valueAsNumber)) return;
      row.strength = strength.valueAsNumber;
      commit(false);
    });
    strength.addEventListener("change", () => {
      if (!Number.isFinite(strength.valueAsNumber)) strength.value = row.strength;
    });
    return strength;
  }

  function renderRows() {
    body.className = "kc-scroll kc-loras";
    body.replaceChildren();

    profile().loras.forEach((row, index) => {
      const line = element("div", "", "kc-row");
      const name = button(row.name ? modelName(row.name) : "选择 LoRA", () => openPicker(index), row.name || "选择 LoRA");
      const strength = strengthField(row, LETTERS[column] + " 列 LoRA 强度");
      const enabled = checkbox("", row.enabled, (checked) => {
        row.enabled = checked;
        commit(false);
      });
      enabled.input.setAttribute("aria-label", "启用 " + (row.name || "此 LoRA"));
      enabled.label.title = "启用此 LoRA";
      const remove = button("×", () => {
        profile().loras.splice(index, 1);
        commit();
      }, "移除此 LoRA");
      const order = element("span", "", "kc-order");
      const move = (offset) => {
        const rows = profile().loras;
        rows.splice(index + offset, 0, rows.splice(index, 1)[0]);
        commit();
      };
      const up = button("↑", () => move(-1), "上移此 LoRA");
      const down = button("↓", () => move(1), "下移此 LoRA");
      up.disabled = !editable() || index === 0;
      down.disabled = !editable() || index === profile().loras.length - 1;
      order.append(up, down);
      for (const input of [name, enabled.input, remove]) input.disabled = !editable();
      line.append(name, strength, enabled.label, order, remove);
      body.append(line);
    });

    if (!profile().loras.length) body.append(element("span", "无附加 LoRA", "kc-muted"));
  }

  function renderMatrix() {
    body.className = "kc-scroll";
    const active = scope().profiles.slice(0, scope().count);
    const rows = new Map();
    for (const [index, target] of active.entries()) {
      for (const lora of target.loras) {
        const key = lora.name.replaceAll("\\", "/");
        if (!rows.has(key)) rows.set(key, { name: lora.name, cells: active.map(() => []) });
        rows.get(key).cells[index].push(lora);
      }
    }

    const table = element("table", "", "kc-matrix");
    table.setAttribute("aria-label", "LoRA 强度对比");
    table.style.minWidth = 153 + 78 * active.length + "px";
    const widths = element("colgroup");
    const loraWidth = element("col");
    loraWidth.style.width = "clamp(150px, 39%, 245px)";
    widths.append(loraWidth);
    for (const _ of active) widths.append(element("col"));
    table.append(widths);

    const header = table.createTHead().insertRow();
    const loRA = element("th", "LoRA");
    loRA.scope = "col";
    header.append(loRA);
    for (const [index, target] of active.entries()) {
      const letter = LETTERS[index];
      const cell = element("th");
      cell.scope = "col";
      const group = element("div", "", "kc-matrix-profile");
      const label = "启用 " + letter + " 列 LoRA";
      const toggle = checkbox(letter, target.enabled, (checked) => {
        target.enabled = checked;
        for (const item of table.querySelectorAll('[data-column="' + index + '"]')) {
          item.dataset.active = String(checked && item.dataset.loraEnabled === "true");
        }
        commit(false);
      });
      toggle.label.title = label;
      toggle.input.setAttribute("aria-label", label);
      const name = inputField("text", target.name, letter + " 列名称");
      name.placeholder = "列名称";
      name.title = target.name || letter + " 列";
      name.addEventListener("input", () => {
        target.name = name.value;
        name.title = name.value || letter + " 列";
        commit(false);
      });
      toggle.input.disabled = name.disabled = !editable();
      group.append(toggle.label, name);
      cell.append(group);
      header.append(cell);
    }

    const tableBody = table.createTBody();
    for (const { name, cells } of rows.values()) {
      const row = tableBody.insertRow();
      const rowName = element("th", name ? modelName(name) : "未选择 LoRA");
      rowName.scope = "row";
      rowName.title = name;
      row.append(rowName);

      for (const [index, matches] of cells.entries()) {
        const target = active[index];
        const letter = LETTERS[index];
        const cell = element("div", "", "kc-matrix-cell");
        if (!matches.length) {
          const addToCell = button("+", () => {
            const strength = cells.find((entries) => entries.length)[0].strength;
            target.loras.push({ name, strength, enabled: true });
            commit();
          }, "添加 " + name + " 到 " + letter + " 列");
          addToCell.disabled = !editable() || !name;
          cell.append(addToCell);
        } else if (matches.length > 1) {
          cell.append(button(matches.length + " 项", () => {
            column = index;
            view = "detail";
            render();
          }, letter + " 列重复添加了此 LoRA，查看方案详情"));
        } else {
          const [lora] = matches;
          const field = strengthField(lora, letter + " 列 " + name + " 强度");
          cell.dataset.column = String(index);
          const showState = () => {
            cell.dataset.loraEnabled = String(lora.enabled);
            cell.dataset.active = String(target.enabled && lora.enabled);
          };
          const toggle = checkbox("", lora.enabled, (checked) => {
            lora.enabled = checked;
            showState();
            commit(false);
          });
          toggle.label.title = "启用此 LoRA";
          toggle.input.setAttribute("aria-label", "启用 " + letter + " 列 " + name);
          toggle.input.disabled = !editable();
          showState();
          cell.append(toggle.label, field);
        }
        row.insertCell().append(cell);
      }
    }

    if (!rows.size) {
      const empty = tableBody.insertRow().insertCell();
      empty.colSpan = active.length + 1;
      empty.className = "kc-muted";
      empty.textContent = "无附加 LoRA";
    }
    body.replaceChildren(table);
  }

  function renderBody() {
    pickerSession = null;
    footer.hidden = !editable();
    if (view === "matrix") renderMatrix();
    else renderRows();
  }

  function openPicker(index = null) {
    if (!editable()) return;
    const session = {};
    pickerSession = session;
    footer.hidden = true;
    body.className = "kc-scroll";
    const search = inputField("search", "", "搜索本机 LoRA");
    search.placeholder = "搜索本机 LoRA";
    const header = element("div", "", "kc-picker-header");
    const results = element("div", "", "kc-picker-results");
    const cancel = button("取消", () => { renderBody(); add.focus(); });
    header.append(search, cancel);
    body.replaceChildren(header, results);
    body.scrollTop = 0;
    search.focus();
    let files = [];
    let matches = [];

    function choose(filename) {
      if (pickerSession !== session) return;
      if (index === null) profile().loras.push({ name: filename, strength: 1, enabled: true });
      else profile().loras[index].name = filename;
      commit();
      if (index === null) body.scrollTop = body.scrollHeight;
    }

    function filter() {
      const terms = search.value.toLowerCase().trim().split(/\s+/);
      matches = files.filter((file) => terms.every((term) => file.toLowerCase().includes(term)));
      results.replaceChildren();
      if (!matches.length) results.append(element("span", "没有找到 LoRA", "kc-muted"));
      for (const file of matches) results.append(button(file, () => choose(file)));
    }

    function load() {
      results.replaceChildren(element("span", "正在读取本机 LoRA", "kc-muted"));
      installedLoras().then((list) => {
        if (pickerSession !== session) return;
        files = list;
        filter();
      }).catch(() => {
        if (pickerSession !== session) return;
        results.replaceChildren(element("span", "无法读取本机 LoRA", "kc-muted"), button("重试", load));
      });
    }

    search.addEventListener("input", filter);
    search.addEventListener("keydown", (event) => {
      if (event.isComposing) return;
      if (event.key === "Enter" && search.value.trim() && matches.length) {
        event.preventDefault();
        choose(matches[0]);
      }
    });
    body.onkeydown = (event) => {
      if (event.key === "Escape" && pickerSession) cancel.click();
    };
    load();
  }

  function render() {
    const heading = element("div", "", "kc-heading");
    const summary = element("span", "", "kc-muted");
    const updateSummary = () => {
      summary.textContent = "已选 " + state.enabled.length + " / " + BRANCHES.length;
    };
    updateSummary();
    heading.append(element("strong", "生成分支"), summary);
    const branches = element("div", "", "kc-branches");
    for (const key of BRANCHES) {
      const control = checkbox(key, state.enabled.includes(key), (checked) => {
        if (checked) state.enabled.push(key);
        else state.enabled = state.enabled.filter((name) => name !== key);
        commit(false);
        updateSummary();
      });
      control.label.title = key;
      branches.append(control.label);
    }

    const controls = element("div", "", "kc-controls");
    const scopeSelect = select([
      ["", "全局设置"],
      ...BRANCHES.map((key) => [key, key + (state.overrides[key]?.enabled ? "（独立）" : "")]),
    ], branch, "编辑范围");
    scopeSelect.addEventListener("change", () => {
      branch = scopeSelect.value;
      column = Math.min(column, scope().count - 1);
      render();
    });
    const scopeLabel = element("label", "编辑范围");
    scopeLabel.append(scopeSelect);
    controls.append(scopeLabel);

    if (branch) {
      controls.append(button(override()?.enabled ? "改用全局设置" : "改用独立设置", () => {
        if (override()) override().enabled = !override().enabled;
        else state.overrides[branch] = { ...structuredClone(state.global), enabled: true };
        commit();
      }));
      if (override()?.enabled) {
        controls.append(button("复制全局到此分支", () => {
          state.overrides[branch] = { ...structuredClone(state.global), enabled: true };
          commit();
        }, "复制全局设置并覆盖此分支的独立设置"));
      }
    }

    const count = select(LETTERS.map((_, index) => [index + 1, String(index + 1)]), scope().count, "列数");
    count.disabled = !editable();
    count.addEventListener("change", () => {
      scope().count = Number(count.value);
      if (column >= scope().count) column = scope().count - 1;
      commit();
    });
    const countLabel = element("label", "列数", "kc-count");
    countLabel.append(count);
    controls.append(countLabel);

    const chooser = element("div", "", "kc-view");
    for (const [key, label] of [["matrix", "表格"], ["detail", "方案详情"]]) {
      const tab = button(label, () => { view = key; render(); });
      tab.setAttribute("aria-pressed", String(view === key));
      chooser.append(tab);
    }
    root.replaceChildren(heading, branches, controls, chooser);
    if (malformed) root.prepend(element("span", "原设置无法读取。编辑后将保存为新设置。", "kc-caption"));
    footer.replaceChildren();
    if (view === "matrix") {
      column = Math.min(column, scope().count - 1);
      const destinations = LETTERS.slice(0, scope().count).map((letter, index) => [index, letter + " 列"]);
      const target = select(destinations, column, "添加 LoRA 到哪一列");
      target.addEventListener("change", () => { column = Number(target.value); });
      const label = element("label", "添加到");
      label.append(target);
      footer.append(label);
    } else {
      renderDetails();
    }
    footer.append(add);
    root.append(body, footer);
    renderBody();
  }

  function renderDetails() {
    const tabs = element("div", "", "kc-tabs");
    function labelFor(index) {
      const name = scope().profiles[index].name.trim();
      return LETTERS[index] + (name ? "  " + name : "");
    }

    const columnButtons = LETTERS.map((letter, index) => {
      const title = letter + " 列" + (index >= scope().count ? "（未参与生成）" : "");
      const tab = button(labelFor(index), () => { column = index; render(); }, title);
      tab.dataset.active = String(index < scope().count);
      tab.setAttribute("aria-current", String(index === column));
      tabs.append(tab);
      return tab;
    });

    const editor = element("div", "", "kc-profile");
    const name = inputField("text", profile().name, LETTERS[column] + " 列名称");
    name.placeholder = "列名称";
    name.disabled = !editable();
    name.addEventListener("input", () => {
      profile().name = name.value;
      columnButtons[column].textContent = labelFor(column);
      commit(false);
    });
    const useLoras = checkbox("启用此列 LoRA", profile().enabled, (checked) => {
      profile().enabled = checked;
      commit(false);
    });
    useLoras.input.disabled = !editable();
    const destinations = LETTERS.flatMap((letter, index) => index === column ? [] : [[index, letter + " 列"]]);
    const copy = select([["", "复制此列到…"], ...destinations], "", "复制此列到另一列");
    copy.disabled = !editable();
    copy.addEventListener("change", () => {
      if (!copy.value) return;
      const destination = Number(copy.value);
      scope().profiles[destination] = structuredClone(profile());
      column = destination;
      commit();
    });
    editor.append(name, useLoras.label, copy);
    root.append(tabs, editor);
  }

  const widget = node.addDOMWidget("compare_controls", "krea_compare", root, {
    serialize: false,
    hideOnZoom: false,
    margin: 4,
    getMinHeight: () => 334,
  });
  widget.serialize = false;
  Object.defineProperty(widget, "width", {
    configurable: true,
    get: () => undefined,
    set: () => {},
  });

  for (const event of ["pointerdown", "dblclick", "keydown", "keyup", "wheel"]) {
    root.addEventListener(event, (input) => input.stopPropagation());
  }

  const onConfigure = node.onConfigure;
  node.onConfigure = function(info) {
    const result = onConfigure?.call(this, info);
    queueMicrotask(sync);
    requestAnimationFrame(sync);
    return result;
  };

  const onWidgetChanged = node.onWidgetChanged;
  node.onWidgetChanged = function(...args) {
    const result = onWidgetChanged?.apply(this, args);
    if (args[0] === storage.name) queueMicrotask(sync);
    return result;
  };

  const onRemoved = node.onRemoved;
  node.onRemoved = function(...args) {
    removed = true;
    pickerSession = null;
    return onRemoved?.apply(this, args);
  };
  sync();
}

app.registerExtension({
  name: "KreaStudio.CompareProfiles",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "KreaStudioComparePanel") return;
    const onCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function(...args) {
      const result = onCreated?.apply(this, args);
      const storage = this.widgets?.find((widget) => widget.name === "config");
      if (!storage || !this.addDOMWidget) return result;
      mountPanel(this, storage, nodeData.input?.required?.config?.[1]?.default ?? storage.value);
      this.setSize?.([Math.max(this.size?.[0] || 0, NODE_WIDTH), Math.max(this.size?.[1] || 0, NODE_HEIGHT)]);
      return result;
    };
  },
});
