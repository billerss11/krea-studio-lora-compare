import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import uuid4

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

from comfy.cli_args import args
from comfy_execution.utils import get_executing_context
import folder_paths


CATEGORY = "Krea Studio / LoRA Comparison"
OUTPUT_FOLDER = "Krea 2 LoRA Comparison"
GRID_PREFIX = "00_总览_"
ORIGINAL_PREFIX = "01_原图_"
HD_PREFIX = "02_高清_"
PROFILES = "ABCD"
IMAGE_INPUTS = tuple(f"image_{letter.lower()}" for letter in PROFILES)
ROW_INPUTS = tuple(f"row_{index}" for index in range(1, 9))
SEED_MAX = 0xffffffffffffffff
METADATA_KEY = "krea_compare"
HIDDEN = {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO"}


def _slug(name, fallback, limit=36):
    clean = re.sub(r"[^\w.-]+", "_", str(name), flags=re.UNICODE).strip("._-")
    return clean[:limit].rstrip("._-") or fallback


def _value(values, index, default=None):
    if not values:
        return default
    return values[min(index, len(values) - 1)]


def _active_profiles(plan):
    return max((scheme["count"] for scheme in plan if scheme["enabled"]), default=0)


def _metadata(prompt, extra_pnginfo, comparison):
    if args.disable_metadata:
        return None
    metadata = PngInfo()
    if prompt is not None:
        metadata.add_text("prompt", json.dumps(prompt))
    for key, data in (extra_pnginfo or {}).items():
        if key not in {"prompt", METADATA_KEY}:
            metadata.add_text(key, json.dumps(data))
    metadata.add_text(METADATA_KEY, json.dumps(comparison, ensure_ascii=False))
    return metadata


def _save_png(image, run_id, name, metadata):
    subfolder = os.path.join(OUTPUT_FOLDER, _slug(run_id, "run", 16))
    output_dir = Path(folder_paths.get_output_directory())
    target = output_dir / subfolder
    if not folder_paths.is_within_directory(output_dir, target):
        raise ValueError("Krea comparison output must stay inside the ComfyUI output folder")
    target.mkdir(parents=True, exist_ok=True)
    filename = f"{name}_{uuid4().hex[:12]}.png"

    temporary = None
    try:
        with NamedTemporaryFile(prefix=".krea-", suffix=".tmp", dir=target, delete=False) as stream:
            temporary = Path(stream.name)
            image.save(stream, format="PNG", pnginfo=metadata, compress_level=4)
        temporary.replace(target / filename)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {"filename": filename, "subfolder": subfolder.replace(os.sep, "/"), "type": "output"}


class KreaStudioCompareResult:
    CATEGORY = CATEGORY
    DESCRIPTION = "Save each active LoRA result at full size and compare two profiles with a slider."
    FUNCTION = "save"
    RETURN_TYPES = ("KREA_COMPARE_ROW",)
    RETURN_NAMES = ("comparison row",)
    OUTPUT_NODE = True
    INPUT_IS_LIST = True
    OUTPUT_IS_LIST = (True,)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "plan": ("KREA_COMPARE_SCHEME", {"display_name": "对比方案"}),
                "seed": ("INT", {"forceInput": True, "min": 0, "max": SEED_MAX, "display_name": "种子"}),
            },
            "optional": {
                **{name: ("IMAGE", {"lazy": True}) for name in IMAGE_INPUTS},
                "prompt_text": ("STRING", {"forceInput": True}),
            },
            "hidden": HIDDEN,
        }

    @classmethod
    def IS_CHANGED(cls, **inputs):
        # Save a new set of files when someone queues the same seed and settings again.
        return float("nan")

    def check_lazy_status(self, plan, **inputs):
        return [
            name for name in IMAGE_INPUTS[:_active_profiles(plan)]
            if name in inputs and inputs[name] and inputs[name][0] is None
        ]

    def save(self, plan, seed, prompt=None, extra_pnginfo=None, prompt_text=None, **inputs):
        active = _active_profiles(plan)
        if not active:
            return {"ui": {"comparison_images": []}, "result": ([],)}

        context = get_executing_context()
        run_id = context.prompt_id if context else uuid4().hex
        lanes = IMAGE_INPUTS[:active]
        case_count = max(
            len(plan), len(seed), len(prompt_text or ()),
            *(len(inputs.get(name) or ()) for name in lanes),
        )

        # Comfy broadcasts scalar settings across the list. Rendered images must
        # have a distinct entry for each prompt to avoid cross-prompt comparisons.
        cases = []
        for index in range(case_count):
            scheme = _value(plan, index)
            if not scheme["enabled"]:
                continue
            profiles = []
            for letter, name, label in zip(PROFILES, IMAGE_INPUTS, scheme["labels"][:scheme["count"]]):
                rendered = inputs.get(name) or ()
                if index >= len(rendered) or rendered[index] is None or not len(rendered[index]):
                    raise ValueError(
                        f"{scheme['branch']} 方案 {letter} 缺少提示词 {index + 1} 的生成图像"
                    )
                profiles.append((letter, label or f"方案 {letter}", rendered[index]))
            cases.append((index, scheme["branch"], profiles))

        rows = []
        ui_images = []
        for index, branch_name, profiles in cases:
            seed_value = _value(seed, index)
            row = {
                "prompt_id": run_id,
                "prompt_index": index,
                "prompt_text": _value(prompt_text, index),
                "seed": seed_value,
                "branch": branch_name,
                "profiles": [],
            }
            profile_labels = {letter: label for letter, label, _ in profiles}
            branch_slug = re.sub(r"_+", "_", _slug(branch_name, "Krea_2", 28))
            for letter, label, rendered in profiles:
                files = []
                for batch_index, data in enumerate(rendered):
                    pixels = 255.0 * data.detach().cpu().numpy()
                    with Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8)) as image:
                        lineage = {
                            "kind": "original",
                            "prompt_id": run_id,
                            "prompt_index": index,
                            "prompt_text": row["prompt_text"],
                            "seed": seed_value,
                            "branch": branch_name,
                            "profile": letter,
                            "label": label,
                            "profile_labels": profile_labels,
                            "batch_index": batch_index,
                            "width": image.width,
                            "height": image.height,
                        }
                        name = (
                            f"{ORIGINAL_PREFIX}{branch_slug}__{letter}_{_slug(label, 'Profile')}_seed-{seed_value}"
                            f"_p{index + 1:03}_n{batch_index + 1:02}"
                        )
                        file = _save_png(
                            image, run_id, name,
                            _metadata(_value(prompt, 0), _value(extra_pnginfo, 0), lineage),
                        )
                    files.append(file)
                    ui_images.append({
                        **file, "profile": letter, "label": label,
                        "prompt_index": index, "batch_index": batch_index, "seed": str(seed_value),
                    })
                row["profiles"].append({"profile": letter, "label": label, "images": files})
            rows.append(row)
        return {"ui": {"comparison_images": ui_images}, "result": (rows,)}


def _font(size):
    for filename in (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "msyh.ttc", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(str(filename), size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _wrapped_lines(label, font, width):
    text = " ".join(label.split())
    if len(text) > 155:
        text = f"{text[:108]}…{text[-45:]}"
    lines = []
    while font.getlength(text) > width:
        limit = 1
        while limit < len(text) and font.getlength(text[:limit + 1]) <= width:
            limit += 1
        space = text.rfind(" ", 0, limit + 1)
        if space > 0:
            limit = space
        lines.append(text[:limit].rstrip())
        text = text[limit:].lstrip()
    return [*lines, text]


def _load_thumbnail(record, width, height):
    output_dir = Path(folder_paths.get_output_directory())
    path = output_dir / record["subfolder"] / record["filename"]
    if not folder_paths.is_within_directory(output_dir, path):
        raise ValueError("Krea comparison source image must stay inside the ComfyUI output folder")
    with Image.open(path) as original:
        original.thumbnail((width, height), Image.Resampling.LANCZOS)
        return original.convert("RGBA")


def _contact_sheet(rows):
    margin, gap, row_label = 24, 12, 182
    width, thumb_height = 322, 285
    title_font, row_font, caption_font = _font(30), _font(22), _font(17)
    background, cell = "#10171b", "#1b272d"
    text, muted, accent = "#f5f7f7", "#a2b5bf", "#8ed8cb"
    sample = rows[0]
    columns = 1 + max(PROFILES.index(profile["profile"]) for row in rows for profile in row["profiles"])
    captions = [
        [_wrapped_lines(profile["label"], caption_font, width - 28) for profile in row["profiles"]]
        for row in rows
    ]
    heights = [thumb_height + 20 + 23 * max(map(len, labels)) for labels in captions]
    top = 114
    grid_size = (2 * margin + row_label + columns * (width + gap), top + sum(heights) + gap * len(rows) + margin)
    grid = Image.new("RGB", grid_size, background)
    draw = ImageDraw.Draw(grid)
    draw.text((margin, 18), "Krea 2 LoRA 对比", font=title_font, fill=text)
    draw.text(
        (margin, 62), f"提示词 {sample['prompt_index'] + 1}  ·  种子 {sample['seed']}",
        font=caption_font, fill=muted,
    )

    def column_x(column):
        return margin + row_label + column * (width + gap)

    for column in range(columns):
        draw.text((column_x(column), 86), f"方案 {PROFILES[column]}", font=caption_font, fill=accent)

    y = top
    for row, labels, height in zip(rows, captions, heights):
        for index, line in enumerate(_wrapped_lines(row["branch"], row_font, row_label - gap)):
            draw.text((margin, y + 10 + 28 * index), line, font=row_font, fill=text)
        by_letter = {profile["profile"]: (profile, lines) for profile, lines in zip(row["profiles"], labels)}
        for column in range(columns):
            x = column_x(column)
            letter = PROFILES[column]
            draw.rectangle((x, y, x + width, y + height), fill=cell)
            if letter not in by_letter:
                continue
            info, lines = by_letter[letter]
            with _load_thumbnail(info["images"][0], width - 12, thumb_height - 12) as thumb:
                offset = (x + (width - thumb.width) // 2, y + (thumb_height - thumb.height) // 2)
                grid.paste(thumb, offset, thumb)
            for index, line in enumerate(lines):
                draw.text((x + 14, y + thumb_height + 5 + 23 * index), line, font=caption_font, fill=text)
        y += height + gap
    return grid


class KreaStudioCompareOverview:
    CATEGORY = CATEGORY
    DESCRIPTION = "Save a contact sheet of the active model rows for each prompt and seed."
    FUNCTION = "save"
    RETURN_TYPES = ()
    OUTPUT_NODE = True
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {},
            "optional": {name: ("KREA_COMPARE_ROW",) for name in ROW_INPUTS},
            "hidden": HIDDEN,
        }

    @classmethod
    def IS_CHANGED(cls, **inputs):
        return float("nan")

    def save(self, prompt=None, extra_pnginfo=None, **inputs):
        context = get_executing_context()
        groups = {}
        for name in ROW_INPUTS:
            for row in inputs.get(name, ()):
                if not row or not row["profiles"]:
                    continue
                if context and row["prompt_id"] != context.prompt_id:
                    continue
                key = row["prompt_id"], row["prompt_index"], row["seed"]
                groups.setdefault(key, []).append(row)

        files = []
        for (run_id, prompt_index, seed), rows in sorted(groups.items()):
            comparison = {
                "kind": "contact_sheet",
                "prompt_id": run_id,
                "prompt_index": prompt_index,
                "prompt_text": rows[0]["prompt_text"],
                "seed": seed,
                "rows": rows,
            }
            prefix = f"{GRID_PREFIX}p{prompt_index + 1:03}_seed-{seed}"
            with _contact_sheet(rows) as sheet:
                files.append(_save_png(
                    sheet, run_id, prefix,
                    _metadata(_value(prompt, 0), _value(extra_pnginfo, 0), comparison),
                ))
        return {"ui": {"images": files}}
