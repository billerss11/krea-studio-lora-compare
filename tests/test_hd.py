import asyncio
from concurrent.futures import ThreadPoolExecutor
import importlib
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from aiohttp import web
from PIL import Image
from PIL.PngImagePlugin import PngInfo
import torch


package = ModuleType("krea_hd_test")
package.__path__ = [str(Path(__file__).resolve().parents[1])]
server = ModuleType("server")
server.PromptServer = SimpleNamespace(instance=SimpleNamespace(routes=web.RouteTableDef()))
with patch.dict(sys.modules, {"server": server, package.__name__: package}):
    hd = importlib.import_module(f"{package.__name__}.hd")


class HDTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.original = (
            "Krea 2 LoRA Comparison/run-1/Originals/Raw_Turbo/"
            "Raw_Turbo_B_Favorite_seed-123_p002_n01_abcd.png"
        )
        self.path = self.root / self.original
        self.path.parent.mkdir(parents=True)
        self.lineage = {
            "kind": "original",
            "prompt_id": "run-1-full",
            "prompt_index": 1,
            "prompt_text": "Synthetic test text.",
            "seed": 123,
            "branch": "Raw Turbo",
            "profile": "B",
            "label": "Favorite",
            "batch_index": 0,
            "width": 3,
            "height": 2,
        }
        pnginfo = PngInfo()
        pnginfo.add_text("krea_compare", json.dumps(self.lineage))
        pnginfo.add_text("prompt", '{"base": {}}')
        pnginfo.add_text("workflow", '{"nodes": []}')
        Image.new("RGB", (3, 2), (255, 100, 0)).save(self.path, pnginfo=pnginfo)

        output = patch.object(hd.folder_paths, "get_output_directory", return_value=directory.name)
        output.start()
        self.addCleanup(output.stop)

    def test_off_and_empty_are_blocked(self):
        source = hd.KreaStudioHDSource()
        self.assertEqual(source.check_lazy_status([False], row_1=[None]), [])
        self.assertEqual(source.check_lazy_status([True], row_2=[None], row_3=[]), ["row_2"])
        for enabled, rows in ((False, [object()]), (True, []), (True, [{"profiles": []}])):
            records, active = source.collect([enabled], row_1=rows)
            self.assertEqual(len(records), 1)
            self.assertIsInstance(records[0], hd.ExecutionBlocker)
            self.assertFalse(active)

    def test_collect_preserves_active_case_and_profile_records(self):
        descriptor = {"filename": self.path.name, "subfolder": str(self.path.parent.relative_to(self.root)).replace("\\", "/")}
        row = {
            "prompt_id": "run-1-full",
            "prompt_index": 1,
            "prompt_text": "Synthetic test text.",
            "seed": 123,
            "branch": "Raw Turbo",
            "profiles": [
                {"profile": "B", "label": "Favorite", "images": [descriptor, descriptor]},
                {"profile": "C", "label": "Another", "images": [descriptor]},
            ],
        }
        records, active = hd.KreaStudioHDSource().collect([True], row_1=[row], row_8=[row])
        self.assertTrue(active)
        self.assertEqual([item["batch_index"] for item in records], [0, 1, 0, 0, 1, 0])
        for item in records:
            self.assertEqual(item["original"], self.original)
            self.assertEqual(item["seed"], 123)
            self.assertEqual(item["prompt_text"], row["prompt_text"])

    def test_pick_load_and_publish_derivative(self):
        original_bytes = self.path.read_bytes()
        source, active = hd.KreaStudioHDPick().pick(self.original)
        self.assertTrue(active)
        self.assertEqual(source["prompt_text"], self.lineage["prompt_text"])
        self.assertEqual(source["seed"], 123)
        tensor, = hd.KreaStudioHDLoad().load(source)
        self.assertEqual(tuple(tensor.shape), (1, 2, 3, 3))
        self.assertEqual(tensor[0, 0, 0].mul(255).round().tolist(), [255, 100, 0])
        images = torch.full((1, 4, 6, 3), 0.5)
        node = hd.KreaStudioHDSave()
        prompt = {"save": {"class_type": "KreaStudioHDSave", "inputs": {}}}

        def save(_):
            return node.save(
                images, source, 6, prompt=prompt, extra_pnginfo={"workflow": {"nodes": [{"id": "different"}]}}
            )["ui"]["images"][0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(save, range(2))
        self.assertNotEqual(first["filename"], second["filename"])
        self.assertEqual(first["subfolder"], "Krea 2 LoRA Comparison/run-1/HD/Raw_Turbo")
        self.assertTrue(first["filename"].startswith(f"{self.path.stem}_HD-6_"))
        with Image.open(self.root / first["subfolder"] / first["filename"]) as result:
            self.assertEqual(result.size, (6, 4))
            self.assertEqual(result.getpixel((0, 0)), (128, 128, 128))
            self.assertEqual(json.loads(result.text["prompt"]), {"base": {}})
            self.assertEqual(json.loads(result.text["workflow"]), {"nodes": []})
            self.assertEqual(json.loads(result.text["krea_hd_prompt"]), prompt)
            self.assertNotIn("krea_original_prompt", result.text)
            self.assertNotIn("krea_original_workflow", result.text)
            lineage = json.loads(result.text["krea_compare"])
            self.assertEqual(lineage["original"], self.original)
            self.assertEqual(lineage["recipe"]["engine"], "SeedVR2")
            self.assertEqual(lineage["recipe"]["long_edge"], 6)
            self.assertEqual(lineage["seed"], 123)
            self.assertEqual((lineage["width"], lineage["height"]), (6, 4))
        self.assertEqual(self.path.read_bytes(), original_bytes)

    def test_matching_metadata_and_fallback_do_not_duplicate_graphs(self):
        prompt = {"base": {}}
        workflow = {"nodes": []}
        images = torch.zeros((1, 4, 6, 3))
        for source_has_metadata in (True, False):
            with self.subTest(source_has_metadata=source_has_metadata):
                if not source_has_metadata:
                    with Image.new("RGB", (3, 2)) as image:
                        image.save(self.path)
                source, _ = hd.KreaStudioHDPick().pick(self.original)
                result = hd.KreaStudioHDSave().save(
                    images, source, 6, prompt=prompt, extra_pnginfo={"workflow": workflow}
                )["ui"]["images"][0]
                with Image.open(self.root / result["subfolder"] / result["filename"]) as image:
                    self.assertEqual(json.loads(image.text["prompt"]), prompt)
                    self.assertEqual(json.loads(image.text["workflow"]), workflow)
                    self.assertNotIn("krea_hd_prompt", image.text)
                    self.assertNotIn("krea_original_prompt", image.text)
                    self.assertNotIn("krea_original_workflow", image.text)

    def test_incomplete_png_is_not_published(self):
        source, _ = hd.KreaStudioHDPick().pick(self.original)
        target = self.path.parents[2] / "HD" / self.path.parent.name

        def fail_after_partial_write(image, stream, **kwargs):
            stream.write(b"partial PNG bytes")
            self.assertEqual(list(target.glob("*.png")), [])
            raise OSError("simulated write failure")

        with patch.object(Image.Image, "save", autospec=True, side_effect=fail_after_partial_write):
            with self.assertRaisesRegex(OSError, "simulated write failure"):
                hd.KreaStudioHDSave().save(torch.zeros((1, 4, 6, 3)), source, 6)
        self.assertEqual(list(target.iterdir()), [])

    def test_false_original_paths_and_non_png_files_are_rejected(self):
        node = hd.KreaStudioHDPick()
        invalid = (
            "../" + self.original,
            str(self.path),
            self.original.replace("Originals", "HD"),
            self.original.replace("Raw_Turbo/", "../Raw_Turbo/"),
            self.original.replace(".png", ".png:metadata"),
            self.original.replace(".png", ".missing.png"),
        )
        for item in invalid:
            with self.subTest(item=item), self.assertRaises((ValueError, OSError)):
                node.pick(item)
        with Image.new("RGB", (3, 2)) as jpeg:
            jpeg.save(self.path, format="JPEG")
        with self.assertRaises(OSError):
            node.pick(self.original)

    def test_originals_endpoint_lists_relative_paths_without_prompt_text(self):
        result = asyncio.run(hd.hd_originals(SimpleNamespace(query={"q": "favorite", "limit": "1"})))
        body = json.loads(result.text)
        self.assertFalse(body["has_more"])
        self.assertEqual(body["originals"][0]["original"], self.original)
        self.assertEqual(body["originals"][0]["branch"], "Raw_Turbo")
        self.assertEqual(body["originals"][0]["type"], "output")
        self.assertNotIn(self.lineage["prompt_text"], result.text)


if __name__ == "__main__":
    unittest.main()
