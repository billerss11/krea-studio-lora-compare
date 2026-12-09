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
from PIL.PngImagePlugin import PngImageFile, PngInfo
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
        self.flat_original = (
            "Krea 2 LoRA Comparison/run-1/"
            "01_原图_Raw_Turbo_v2__C_Favorite__B_with_underscores_seed-456_p003_n02_abcd.png"
        )
        self.flat_path = self.root / self.flat_original
        Image.new("RGB", (3, 2)).save(self.flat_path)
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
        self.assertEqual(first["subfolder"], "Krea 2 LoRA Comparison/run-1")
        self.assertTrue(first["filename"].startswith(f"02_高清_{self.path.stem}_HD-6_"))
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
        self.assertFalse((self.flat_path.parent / "HD").exists())

    def test_flat_originals_work_when_metadata_is_disabled(self):
        source, active = hd.KreaStudioHDPick().pick(self.flat_original)
        self.assertTrue(active)
        self.assertEqual(source, {
            "branch": "Raw Turbo v2",
            "profile": "C",
            "label": "Favorite B with underscores",
            "seed": 456,
            "prompt_index": 2,
            "batch_index": 1,
            "width": 3,
            "height": 2,
            "original": self.flat_original,
        })
        images, = hd.KreaStudioHDLoad().load(source)
        with patch.object(hd.args, "disable_metadata", True):
            saved = hd.KreaStudioHDSave().save(images, source, 3)["ui"]["images"][0]
        self.assertEqual(saved["subfolder"], "Krea 2 LoRA Comparison/run-1")
        self.assertRegex(saved["filename"], (
            r"^02_高清_Raw_Turbo_v2__C_Favorite__B_with_underscores_seed-456_p003_n02_abcd"
            r"_HD-3_[0-9a-f]{12}\.png$"
        ))
        with Image.open(self.root / saved["subfolder"] / saved["filename"]) as image:
            self.assertEqual(image.text, {})

    def test_duplicate_hd_name_does_not_replace_existing_image(self):
        source, _ = hd.KreaStudioHDPick().pick(self.original)
        target = self.flat_path.parent
        stem = f"02_高清_{self.path.stem}_HD-6"
        existing = target / f"{stem}_111111111111.png"
        existing.write_bytes(b"previous output")
        uuids = [SimpleNamespace(hex="111111111111"), SimpleNamespace(hex="222222222222")]
        with patch.object(hd, "uuid4", side_effect=uuids):
            file = hd.KreaStudioHDSave().save(torch.zeros((1, 4, 6, 3)), source, 6)["ui"]["images"][0]
        self.assertEqual(file["filename"], f"{stem}_222222222222.png")
        self.assertEqual(existing.read_bytes(), b"previous output")
        self.assertEqual(list(target.glob(".krea-hd-*.tmp")), [])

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
        target = self.flat_path.parent
        before = set(target.iterdir())

        def fail_after_partial_write(image, stream, **kwargs):
            stream.write(b"partial PNG bytes")
            self.assertEqual(list(target.glob("02_高清_*.png")), [])
            raise OSError("simulated write failure")

        with patch.object(Image.Image, "save", autospec=True, side_effect=fail_after_partial_write):
            with self.assertRaisesRegex(OSError, "simulated write failure"):
                hd.KreaStudioHDSave().save(torch.zeros((1, 4, 6, 3)), source, 6)
        self.assertEqual(set(target.iterdir()), before)

    def test_false_original_paths_and_non_png_files_are_rejected(self):
        node = hd.KreaStudioHDPick()
        invalid = (
            "../" + self.original,
            str(self.path),
            self.original.replace("Originals", "HD"),
            self.original.replace("Raw_Turbo/", "../Raw_Turbo/"),
            self.original.replace(".png", ".png:metadata"),
            self.original.replace(".png", ".missing.png"),
            self.flat_original.replace("run-1/", "run-1/../run-1/"),
            self.flat_original.replace("/", "\\"),
            self.flat_original.replace(".png", ".png:metadata"),
        )
        for item in invalid:
            with self.subTest(item=item), self.assertRaises((ValueError, OSError)):
                node.pick(item)
        with Image.new("RGB", (3, 2)) as jpeg:
            jpeg.save(self.path, format="JPEG")
        with self.assertRaises(OSError):
            node.pick(self.original)

    def test_originals_endpoint_lists_relative_paths_without_prompt_text(self):
        run = self.flat_path.parent
        unrelated = (
            run / "00_总览_LoRA_Comparison_Favorite_seed-456_p003_abcd.png",
            run / "02_高清_Raw_Turbo__C_Favorite_seed-456_p003_n02_abcd_HD-6_abcd.png",
            run / "01_原图_Favorite_other_abcd.png",
            run / "Favorite_other_abcd.png",
        )
        for path in unrelated:
            Image.new("RGB", (3, 2)).save(path)
            with self.subTest(path=path), self.assertRaises(ValueError):
                hd.KreaStudioHDPick().pick(path.relative_to(self.root).as_posix())
        with patch.object(Image, "open", side_effect=AssertionError("Picker should read names only")):
            result = asyncio.run(hd.hd_originals(SimpleNamespace(query={"q": "favorite", "limit": "2"})))
        body = json.loads(result.text)
        self.assertFalse(body["has_more"])
        records = {item["original"]: item for item in body["originals"]}
        self.assertEqual(set(records), {self.original, self.flat_original})
        self.assertEqual(records[self.original]["branch"], "Raw_Turbo")
        self.assertEqual(records[self.flat_original], {
            "original": self.flat_original,
            "filename": self.flat_path.name,
            "subfolder": "Krea 2 LoRA Comparison/run-1",
            "type": "output",
            "title": "Raw Turbo v2 · C · Favorite B with underscores · p003 · #2",
            "branch": "Raw_Turbo_v2",
            "run": "run-1",
        })
        self.assertNotIn(self.lineage["prompt_text"], result.text)
        first_page = asyncio.run(hd.hd_originals(SimpleNamespace(query={"q": "favorite", "limit": "1"})))
        self.assertTrue(json.loads(first_page.text)["has_more"])

    def test_renamed_legacy_originals_require_valid_header_metadata(self):
        renamed = self.path.with_name("Selected portrait.png")
        original = renamed.relative_to(self.root).as_posix()
        self.path.rename(renamed)
        invalid = {
            "kind": "hd",
            "branch": "Other model",
            "profile": "AB",
            "seed": "123",
            "prompt_index": True,
            "batch_index": -1,
        }
        with Image.new("RGB", (3, 2)) as image:
            unidentified = renamed.with_name("unidentified.png")
            image.save(unidentified)
            for key, value in invalid.items():
                metadata = PngInfo()
                metadata.add_text("krea_compare", json.dumps({**self.lineage, key: value}))
                image.save(renamed.with_name(f"invalid {key}.png"), pnginfo=metadata)
            optional = PngInfo()
            optional.add_text("krea_compare", json.dumps({
                key: value for key, value in self.lineage.items() if key != "label"
            }))
            image.save(renamed.with_name("No label.png"), pnginfo=optional)

        with patch.object(PngImageFile, "load", side_effect=AssertionError("Listing should read the header only")):
            records = hd._original_choices("", 60)["originals"]
        titles = {record["filename"]: record["title"] for record in records}
        self.assertEqual(titles, {
            self.flat_path.name: "Raw Turbo v2 · C · Favorite B with underscores · p003 · #2",
            renamed.name: "Raw Turbo · B · Favorite · p002 · #1",
            "No label.png": "Raw Turbo · B · No label · p002 · #1",
        })

        picker = hd.KreaStudioHDPick()
        source, active = picker.pick(original)
        self.assertTrue(active)
        self.assertEqual(source, {**self.lineage, "original": original})
        with self.assertRaises(ValueError):
            picker.pick(unidentified.relative_to(self.root).as_posix())


if __name__ == "__main__":
    unittest.main()
