import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from dayjob.availability import exclusive, guarded, probe


class Availability(unittest.TestCase):
    def test_exclusion_across_output_folders(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(Path, "home", return_value=Path(td)),
        ):
            with exclusive(), self.assertRaises(RuntimeError), exclusive():
                self.fail("double admission")
            with exclusive():
                pass

    def test_model_identity(self):
        for model in ["original", "substitute"]:

            def answer(req, model=model):
                return httpx.Response(
                    200,
                    json={"model": model, "choices": [{"message": {"content": "OK"}}]},
                )

            with httpx.Client(
                base_url="https://gateway.invalid/v1/",
                transport=httpx.MockTransport(answer),
            ) as client:
                if model == "original":
                    probe(client, "public", "original")
                else:
                    with self.assertRaises(RuntimeError):
                        probe(client, "public", "original")

    def test_placement_failure_prevents_inference(self):
        a = SimpleNamespace(
            production_id="public",
            model="original",
            base_url="http://test.invalid/v1",
            production_url="https://gateway.invalid/v1",
            route_check=Path("/bin/false"),
            window_minutes=1,
        )
        import subprocess

        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(Path, "home", return_value=Path(td)),
            patch.dict(os.environ, DAYJOB_PRODUCTION_KEY="test"),
            patch("dayjob.availability.probe") as check,
        ):
            with guarded(a) as admit, self.assertRaises(subprocess.CalledProcessError):
                admit()
            check.assert_not_called()
            a.production_url = "https://test.invalid/v1"
            with self.assertRaises(ValueError), guarded(a):
                self.fail("same host")
