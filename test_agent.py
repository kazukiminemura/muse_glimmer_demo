import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image, ImageChops

from observe import NOCA, ROOT, demo_image, target


class ObservationTests(unittest.TestCase):
    @patch.dict("os.environ", {"NOCA_AGENT_SERVICES__BASE_HOST": "example.invalid",
                               "NOCA_AGENT_MODELS__DEFAULT__BASE_URL": "https://example.invalid"})
    def test_isolation(self):
        with target(demo_image()) as env:
            self.assertNotIn("NOCA_AGENT_SERVICES__BASE_HOST", env)
            self.assertNotIn("NOCA_AGENT_MODELS__DEFAULT__BASE_URL", env)
            url = env["NOCA_AGENT_SERVICES__COMPUTER_USE_URL"]
            with self.assertRaises(HTTPError) as err:
                urlopen(url + "/screenshot/", timeout=3)
            self.assertEqual(err.exception.code, 401)
            headers = {"Authorization": "Bearer " + env["NOCA_AGENT_SERVICES__AUTH_TOKEN"]}
            with self.assertRaises(HTTPError) as err:
                urlopen(Request(url + "/actions", data=b"{}", headers=headers), timeout=3)
            self.assertEqual(err.exception.code, 501)

    def test_noca_screenshot(self):
        source = demo_image()
        with tempfile.TemporaryDirectory(dir=ROOT / ".local") as state, target(source) as env:
            env["NOCA_AGENT_STATE_DIR"] = state

            def run(cmd):
                out = subprocess.check_output(
                    [NOCA, "--config", ROOT / "agent.toml", cmd], env=env, timeout=30)
                result = json.loads(out)
                self.assertTrue(result["ok"])
                return result["data"]

            run("lite-start")
            with Image.open(run("lite-view")["path"]) as captured:
                self.assertIsNone(ImageChops.difference(source, captured).getbbox())
            run("lite-terminate")


if __name__ == "__main__":
    unittest.main()
