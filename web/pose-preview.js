import { app } from "../../scripts/app.js";

const syncedPickers = new WeakSet();
const previewClass = "krea-compare-pose-preview";
const lineMode = "线稿＋General Edit";
let previewStyle;

function findWidget(node, name) {
  return node.widgets?.find(widget => widget.name === name);
}

function widenPreview(picker) {
  const preview = findWidget(picker, "pca_preview")?.element;
  if (!preview) return;

  if (!previewStyle) {
    previewStyle = document.createElement("style");
    previewStyle.textContent = `.${previewClass} .pca-node-thumb-card img { height: 200px; }`;
    document.head.append(previewStyle);
  }
  preview.classList.add(previewClass);
}

function bindPosePreview(graph, picker) {
  const modeId = picker.properties?.kreaComparePoseModeNodeId;
  if (picker.type !== "PoseGalleryNode" || modeId == null || syncedPickers.has(picker)) return;

  const mode = graph.getNodeById(modeId);
  const depth = findWidget(picker, "use_depth");
  if (!mode || !findWidget(mode, "choice") || !depth || !picker.pcaRefreshPreview) return;

  // The pose-mode subgraph treats every choice except line mode as depth.
  const usesDepth = () => findWidget(mode, "choice")?.value !== lineMode;

  function refresh() {
    depth.value = usesDepth();
    picker.pcaRefreshPreview();
    graph.setDirtyCanvas(true, true);
  }

  const onModeChanged = mode.onWidgetChanged;
  mode.onWidgetChanged = function(name, ...args) {
    const result = onModeChanged?.call(this, name, ...args);
    if (name === "choice") refresh();
    return result;
  };

  // The gallery modal also writes this widget when it applies a pose.
  const onDepthChanged = depth.callback;
  depth.callback = function(_value, ...args) {
    depth.value = usesDepth();
    return onDepthChanged?.call(this, depth.value, ...args);
  };

  syncedPickers.add(picker);
  widenPreview(picker);
  refresh();
}

app.registerExtension({
  name: "KreaStudioCompare.PosePreview",
  afterConfigureGraph() {
    const graph = app.rootGraph ?? app.graph;
    for (const node of graph?.nodes ?? []) bindPosePreview(graph, node);
  },
});
