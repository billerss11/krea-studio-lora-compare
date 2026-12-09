import asyncio
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import uuid4

from aiohttp import web
import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo
import torch

from comfy.cli_args import args
from comfy_execution.graph_utils import ExecutionBlocker
import folder_paths
from server import PromptServer

from .results import CATEGORY, HIDDEN, METADATA_KEY, OUTPUT_FOLDER, ROW_INPUTS


LONG_EDGE = {"default": 2048, "min": 64, "max": 16384, "step": 1, "display_name": "目标长边（px）"}
_INVALID_PATH_CHAR = re.compile(r'[<>:"\\|?*\x00-\x1f]')
_ORIGINAL_NAME = re.compile(
    r"(?P<profile>[A-D])_(?P<label>.+)_seed-(?P<seed>\d+)"
    r"_p(?P<prompt>\d+)_n(?P<batch>\d+)_[0-9a-f]+$"
)


def _original_path(original):
    parts = original.split("/")
    if (
        len(parts) != 5 or parts[0] != OUTPUT_FOLDER or parts[2] != "Originals"
        or Path(parts[-1]).suffix.lower() != ".png"
        or any(not part or part.endswith((".", " ")) or _INVALID_PATH_CHAR.search(part) for part in parts)
    ):
        raise ValueError("请选择本地 Krea 对比运行中 Originals 文件夹内的原始 PNG")

    root = Path(folder_paths.get_output_directory()).resolve()
    path = root.joinpath(*parts)
    if path.resolve() != path or not path.is_file():
        raise ValueError("找不到所选的 Krea 对比原始 PNG")
    return root, path


def _name_details(path):
    branch = path.parent.name
    match = _ORIGINAL_NAME.fullmatch(path.stem.removeprefix(f"{branch}_"))
    if match is None:
        return {"branch": branch}
    return {
        "branch": branch.replace("_", " "),
        "profile": match["profile"],
        "label": match["label"].replace("_", " "),
        "seed": int(match["seed"]),
        "prompt_index": int(match["prompt"]) - 1,
        "batch_index": int(match["batch"]) - 1,
    }


def _original_lineage(image, path):
    lineage = _name_details(path)
    try:
        saved = json.loads(image.text.get(METADATA_KEY, "null"))
    except (TypeError, ValueError):
        saved = None
    if isinstance(saved, dict):
        if saved.get("kind", "original") != "original":
            raise ValueError("请选择原始 PNG")
        lineage.update(saved)
    lineage.update(width=image.width, height=image.height)
    return lineage


def _hd_metadata(text, lineage, prompt, extra_pnginfo):
    if args.disable_metadata:
        return None

    metadata = PngInfo()
    fields = dict(text)
    fields[METADATA_KEY] = json.dumps(lineage, ensure_ascii=False)
    workflow = (extra_pnginfo or {}).get("workflow")
    if workflow and not fields.get("workflow"):
        fields["workflow"] = json.dumps(workflow, ensure_ascii=False)
    if prompt:
        original_prompt = fields.get("prompt")
        if original_prompt:
            try:
                same_prompt = json.loads(original_prompt) == prompt
            except ValueError:
                same_prompt = False
            if not same_prompt:
                fields["krea_hd_prompt"] = json.dumps(prompt, ensure_ascii=False)
        else:
            fields["prompt"] = json.dumps(prompt, ensure_ascii=False)

    for key, value in fields.items():
        metadata.add_text(key, value)
    return metadata


def _write_hd(image, target, stem, metadata):
    temporary = None
    try:
        with NamedTemporaryFile(prefix=".krea-hd-", suffix=".tmp", dir=target, delete=False) as stream:
            temporary = Path(stream.name)
            image.save(stream, format="PNG", pnginfo=metadata, compress_level=4)
        while True:
            path = target / f"{stem}_{uuid4().hex[:12]}.png"
            try:
                # Both operations publish the completed file and fail if the name already exists.
                if os.name == "nt":
                    temporary.rename(path)
                else:
                    os.link(temporary, path)
            except FileExistsError:
                continue
            return path.name
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class KreaStudioHDControls:
    CATEGORY = CATEGORY
    FUNCTION = "settings"
    RETURN_TYPES = ("BOOLEAN", "INT")
    RETURN_NAMES = ("enabled", "long_edge")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "enabled": ("BOOLEAN", {"default": False, "display_name": "本轮对比全部高清"}),
            "long_edge": ("INT", LONG_EDGE),
        }}

    def settings(self, enabled, long_edge):
        return enabled, long_edge


class KreaStudioHDSource:
    CATEGORY = CATEGORY
    FUNCTION = "collect"
    RETURN_TYPES = ("KREA_HD_SOURCE", "BOOLEAN")
    RETURN_NAMES = ("source", "active")
    INPUT_IS_LIST = True
    OUTPUT_IS_LIST = (True, False)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"enabled": ("BOOLEAN", {"default": False})},
            "optional": {name: ("KREA_COMPARE_ROW", {"lazy": True}) for name in ROW_INPUTS},
        }

    def check_lazy_status(self, enabled, **rows):
        if not any(enabled):
            return []
        return [name for name, values in rows.items() if values and values[0] is None]

    def collect(self, enabled, **rows):
        records = []
        if any(enabled):
            for name in ROW_INPUTS:
                for row in rows.get(name, ()):
                    if not row:
                        continue
                    for profile in row["profiles"]:
                        for index, image in enumerate(profile["images"]):
                            records.append({
                                "original": f"{image['subfolder']}/{image['filename']}",
                                "prompt_id": row["prompt_id"],
                                "prompt_index": row["prompt_index"],
                                "prompt_text": row["prompt_text"],
                                "seed": row["seed"],
                                "branch": row["branch"],
                                "profile": profile["profile"],
                                "label": profile["label"],
                                "batch_index": index,
                            })
        return (records, True) if records else ([ExecutionBlocker(None)], False)


class KreaStudioHDLoad:
    CATEGORY = CATEGORY
    FUNCTION = "load"
    RETURN_TYPES = ("IMAGE",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"source": ("KREA_HD_SOURCE",)}}

    def load(self, source):
        _, path = _original_path(source["original"])
        with Image.open(path, formats=("PNG",)) as png, png.convert("RGB") as rgb:
            pixels = np.array(rgb, dtype=np.float32) / 255.0
        return (torch.from_numpy(pixels).unsqueeze(0),)


class KreaStudioHDPick:
    CATEGORY = CATEGORY
    FUNCTION = "pick"
    RETURN_TYPES = ("KREA_HD_SOURCE", "BOOLEAN")
    RETURN_NAMES = ("source", "active")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"original": ("STRING", {"default": "", "display_name": "原图"})}}

    def pick(self, original):
        _, path = _original_path(original)
        with Image.open(path, formats=("PNG",)) as png:
            lineage = _original_lineage(png, path)
        return {**lineage, "original": original}, True


class KreaStudioHDSave:
    CATEGORY = CATEGORY
    FUNCTION = "save"
    RETURN_TYPES = ()
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": ("IMAGE",),
                "source": ("KREA_HD_SOURCE",),
                "long_edge": ("INT", LONG_EDGE),
            },
            "hidden": HIDDEN,
        }

    @classmethod
    def IS_CHANGED(cls, **inputs):
        return float("nan")

    def save(self, images, source, long_edge, prompt=None, extra_pnginfo=None):
        root, path = _original_path(source["original"])
        target = path.parents[2]
        for part in ("HD", path.parent.name):
            target = target / part
            target.mkdir(exist_ok=True)
            if target.resolve(strict=True) != target:
                raise ValueError("高清输出须保存在 Krea 对比运行的 HD 文件夹内")
        subfolder = target.relative_to(root).as_posix()

        with Image.open(path, formats=("PNG",)) as png:
            # Keep the row's values when the original was saved with PNG metadata disabled.
            lineage = {**_original_lineage(png, path), **source}
            text = dict(png.text)
            source_width, source_height = png.size

        files = []
        for data in images:
            pixels = data.detach().cpu().numpy()
            pixels = np.rint(np.clip(pixels, 0, 1) * 255).astype(np.uint8)
            with Image.fromarray(pixels) as image:
                metadata = _hd_metadata(text, {
                    **lineage,
                    "kind": "hd",
                    "source_width": source_width,
                    "source_height": source_height,
                    "width": image.width,
                    "height": image.height,
                    "recipe": {"engine": "SeedVR2", "long_edge": long_edge},
                }, prompt, extra_pnginfo)
                filename = _write_hd(image, target, f"{path.stem}_HD-{long_edge}", metadata)
            files.append({"filename": filename, "subfolder": subfolder, "type": "output"})
        return {"ui": {"images": files}}


def _is_plain_directory(path):
    return path.is_dir() and path.resolve() == path


def _original_choices(query, limit):
    root = Path(folder_paths.get_output_directory()).resolve()
    comparison = root / OUTPUT_FOLDER
    if not _is_plain_directory(comparison):
        return {"originals": [], "has_more": False}

    runs = sorted(
        (run for run in comparison.iterdir() if _is_plain_directory(run)),
        key=lambda run: run.stat().st_mtime,
        reverse=True,
    )
    items = []
    search = query.casefold().split()
    for run in runs:
        originals = run / "Originals"
        if not _is_plain_directory(originals):
            continue
        matches = []
        for branch in originals.iterdir():
            if not _is_plain_directory(branch):
                continue
            for path in branch.glob("*.png"):
                if not path.is_file() or path.resolve() != path:
                    continue
                original = path.relative_to(root).as_posix()
                details = _name_details(path)
                title = path.stem
                if "profile" in details:
                    title = (
                        f"{details['branch']} · {details['profile']} · {details['label']}"
                        f" · p{details['prompt_index'] + 1:03} · #{details['batch_index'] + 1}"
                    )
                searchable = f"{original} {title}".casefold()
                if all(word in searchable for word in search):
                    matches.append((path.stat().st_mtime, original, title))
        matches.sort(reverse=True)
        for _, original, title in matches:
            if len(items) == limit:
                return {"originals": items, "has_more": True}
            file = Path(original)
            items.append({
                "original": original, "filename": file.name, "subfolder": file.parent.as_posix(),
                "type": "output", "title": title, "branch": file.parent.name, "run": run.name,
            })
    return {"originals": items, "has_more": False}


@PromptServer.instance.routes.get("/krea-studio-lora-compare/hd-originals")
async def hd_originals(request):
    try:
        limit = min(200, max(1, int(request.query.get("limit", "60"))))
    except ValueError:
        return web.json_response({"error": "limit must be a number"}, status=400)
    query = request.query.get("q", "")[:200]
    items = await asyncio.to_thread(_original_choices, query, limit)
    return web.json_response(items, headers={"Cache-Control": "no-store"})


NODE_CLASS_MAPPINGS = {
    cls.__name__: cls for cls in (
        KreaStudioHDControls, KreaStudioHDSource, KreaStudioHDLoad, KreaStudioHDPick, KreaStudioHDSave,
    )
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "KreaStudioHDControls": "SeedVR2 高清设置",
    "KreaStudioHDSource": "本轮对比原图",
    "KreaStudioHDLoad": "读取对比原图",
    "KreaStudioHDPick": "选择对比原图",
    "KreaStudioHDSave": "保存 SeedVR2 高清图",
}
