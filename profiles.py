import json
import math
from pathlib import PurePosixPath

import folder_paths


BRANCHES = (
    "Turbo FP8",
    "Turbo INT8",
    "Moody v8",
    "Realism v3",
    "Muse v4",
    "Lustify v1",
    "SNOFS Turbo V14",
    "Raw INT8 + SNOFS",
)
LETTERS = ("A", "B", "C", "D")
CATEGORY = "Krea Studio/Compare"

DEFAULT_CONFIG = json.dumps(
    {
        "version": 1,
        "enabled": ["Turbo FP8"],
        "global": {
            "count": 2,
            "profiles": [
                {"name": "基线", "enabled": False, "loras": []},
                {"name": "", "enabled": True, "loras": []},
                {"name": "", "enabled": True, "loras": []},
                {"name": "", "enabled": True, "loras": []},
            ],
        },
        "overrides": {},
    },
    ensure_ascii=False,
    separators=(",", ":"),
)


def read_config(value):
    try:
        config = json.loads(value)
    except (TypeError, ValueError) as error:
        raise ValueError("对比设置无法读取。") from error

    if not isinstance(config, dict) or type(config.get("version")) is not int or config["version"] != 1:
        raise ValueError("对比设置的版本无效。")
    enabled = config.get("enabled")
    if not isinstance(enabled, list) or any(name not in BRANCHES for name in enabled):
        raise ValueError("对比设置中的模型分支列表无效。")
    return config


def resolve_scope(config, branch):
    overrides = config.get("overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError("分支独立设置无效。")
    override = overrides.get(branch, {})
    if not isinstance(override, dict) or type(override.get("enabled", False)) is not bool:
        raise ValueError(f"{branch} 的独立设置无效。")
    scope = override if override.get("enabled") else config.get("global")
    if not isinstance(scope, dict):
        raise ValueError(f"{branch} 的对比设置无效。")

    count = scope.get("count")
    profiles = scope.get("profiles")
    if type(count) is not int or not 1 <= count <= len(LETTERS):
        raise ValueError(f"{branch} 的对比列数必须为 1 至 4。")
    if not isinstance(profiles, list) or len(profiles) < count:
        raise ValueError(f"{branch} 缺少对比列设置。")
    return count, profiles


def lora_key(name):
    return name.replace("\\", "/")


def resolve_profile(profile, branch, letter, available):
    location = f"{branch} 的 {letter} 列"
    if not isinstance(profile, dict):
        raise ValueError(f"{location}设置无效。")
    name = profile.get("name", "")
    enabled = profile.get("enabled", True)
    if not isinstance(name, str) or type(enabled) is not bool:
        raise ValueError(f"{location}的名称或开关无效。")

    stack = []
    details = []
    if enabled:
        rows = profile.get("loras", [])
        if not isinstance(rows, list):
            raise ValueError(f"{location}的 LoRA 列表无效。")
        for row in rows:
            if not isinstance(row, dict) or type(row.get("enabled", True)) is not bool:
                raise ValueError(f"{location}的 LoRA 设置无效。")
            if not row.get("enabled", True):
                continue
            strength = row.get("strength")
            try:
                strength = float(strength) if type(strength) in (int, float) else math.nan
            except OverflowError:
                strength = math.nan
            if not math.isfinite(strength):
                raise ValueError(f"{location}的 LoRA 强度必须是有限数值。")
            if strength == 0:
                continue
            filename = row.get("name")
            if not isinstance(filename, str) or not filename:
                raise ValueError(f"{location}有一项 LoRA 未选择文件。")
            installed = available.get(lora_key(filename))
            if installed is None:
                raise ValueError(f"找不到 {location}使用的 LoRA 文件 {filename}。")
            stack.append((installed, strength, strength))
            details.append(f"{PurePosixPath(lora_key(installed)).stem} ×{strength:.12g}")

    heading = " ".join((letter, *name.split()))
    label = f"{heading} | {' + '.join(details) if details else '无附加 LoRA'}"
    return stack, label


class KreaStudioComparePanel:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"config": ("STRING", {"default": DEFAULT_CONFIG, "multiline": False})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("config",)
    FUNCTION = "publish"
    CATEGORY = CATEGORY

    def publish(self, config):
        read_config(config)
        return (config,)


class KreaStudioComparePlan:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "config": ("STRING", {"forceInput": True}),
                "branch": (list(BRANCHES),),
            },
        }

    RETURN_TYPES = ("BOOLEAN", "INT", *("LORA_STACK",) * 4, *("STRING",) * 4, "KREA_COMPARE_SCHEME")
    RETURN_NAMES = ("enabled", "count", "A stack", "B stack", "C stack", "D stack", "A label", "B label", "C label", "D label", "scheme")
    FUNCTION = "resolve"
    CATEGORY = CATEGORY

    def resolve(self, config, branch):
        state = read_config(config)
        stacks = [[] for _ in LETTERS]
        labels = [""] * len(LETTERS)
        if branch not in state["enabled"]:
            return (False, 1, *stacks, *labels, {"branch": branch, "enabled": False, "count": 1, "labels": labels})

        count, profiles = resolve_scope(state, branch)
        available = {lora_key(name): name for name in folder_paths.get_filename_list("loras")}
        for index in range(count):
            stacks[index], labels[index] = resolve_profile(profiles[index], branch, LETTERS[index], available)
        return (True, count, *stacks, *labels, {"branch": branch, "enabled": True, "count": count, "labels": labels})


NODE_CLASS_MAPPINGS = {
    "KreaStudioComparePanel": KreaStudioComparePanel,
    "KreaStudioComparePlan": KreaStudioComparePlan,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "KreaStudioComparePanel": "LoRA 对比设置",
    "KreaStudioComparePlan": "LoRA 分支设置",
}
