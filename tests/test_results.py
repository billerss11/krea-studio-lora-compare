import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
import torch

import results


class ResultLayoutTests(unittest.TestCase):
    def test_originals_and_grids_share_one_run_directory(self):
        plan = {"enabled": True, "count": 2, "branch": "Turbo FP8", "labels": ["Baseline", "B", "", ""]}
        sample = torch.zeros((1, 8, 8, 3))
        with TemporaryDirectory() as tmp, patch.object(results.folder_paths, "get_output_directory", return_value=tmp):
            output = results.KreaStudioCompareResult().save(
                [plan], [42], image_a=[sample, sample], image_b=[sample, sample],
                prompt_text=["first", "second"],
            )
            rows, = output["result"]
            originals = output["ui"]["comparison_images"]
            grids = results.KreaStudioCompareOverview().save(row_1=rows)["ui"]["images"]
            self.assertEqual((len(originals), len(grids)), (4, 2))
            directory = Path(tmp) / originals[0]["subfolder"]
            self.assertEqual(directory.parent, Path(tmp) / results.OUTPUT_FOLDER)
            self.assertEqual(set(directory.iterdir()), {directory / f["filename"] for f in originals + grids})
            for record in originals + grids:
                self.assertEqual(Path(tmp) / record["subfolder"], directory)
            for record in originals:
                self.assertTrue(record["filename"].startswith(f"01_原图_Turbo_FP8__{record['profile']}_"))
            for index, record in enumerate(grids):
                self.assertTrue(record["filename"].startswith(f"00_总览_p{index + 1:03}_"))
                with Image.open(directory / record["filename"]) as image:
                    grid = json.loads(image.text[results.METADATA_KEY])
                self.assertEqual(grid["prompt_index"], index)
                for profile in grid["rows"][0]["profiles"]:
                    file = profile["images"][0]
                    self.assertTrue((directory / file["filename"]).is_file())
