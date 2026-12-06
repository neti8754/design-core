import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "tools" / "version.py"
spec = importlib.util.spec_from_file_location("design_core_version", path)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

class VersionTests(unittest.TestCase):
    def test_bumps(self):
        self.assertEqual(v.next_version("1.2.3", "major"), "2.0.0")
        self.assertEqual(v.next_version("1.2.3", "minor"), "1.3.0")
        self.assertEqual(v.next_version("1.2.3", "patch"), "1.2.4")

    def test_invalid_versions(self):
        for value in ("v1.0.0", "01.0.0", "1.0", "1.0.0-beta", "-1.0.0"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                v.parse(value)

    def test_tag_scopes(self):
        self.assertEqual(v.tag_name("system", "1.0.0"), "design-core/v1.0.0")
        self.assertEqual(v.tag_name("simulation", "1.0.0"), "simulation/v1.0.0")
        self.assertEqual(v.tag_name("contract", "1.0.0", "openai/button"), "component/openai/button/contract/v1.0.0")
        self.assertEqual(v.tag_name("implementation", "1.0.0", "openai/button", "android"), "component/openai/button/android/v1.0.0")
        self.assertEqual(v.tag_name("prototype", "1.0.0"), "prototype/v1.0.0")
        self.assertEqual(v.tag_name("app", "1.0.0"), "app/v1.0.0")

    def test_invalid_tags(self):
        for args in [("implementation", "1.0.0", "openai/button", None), ("implementation", "1.0.0", "openai/button", "contract"), ("contract", "1.0.0", "../button", None), ("system", "1.0.0", "openai/button", None), ("contract", "1.0.0", "other/button", None)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                v.tag_name(*args)

    def test_foundation(self):
        self.assertIn("validated", v.check())

if __name__ == "__main__":
    unittest.main()
