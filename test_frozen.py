import unittest
from pathlib import Path
from unittest.mock import patch

from dayjob.frozen import preview
from dayjob.research import clean_query
from dayjob.work import CASES, Frozen, execute


class FrozenTest(unittest.TestCase):
    def test_no_web_and_repeatable(self):
        fixture = Frozen(Path(__file__).parent / "fixtures/frozen.json")

        def ask(prompt):
            if "Wähle bis zu" in prompt:
                return "2,3"
            return "test"

        with (
            patch("httpx.get", side_effect=AssertionError),
            patch("httpx.post", side_effect=AssertionError),
        ):
            for case in fixture.pages:
                a = execute(CASES[case], ask, None, frozen=fixture)
                self.assertEqual(a, execute(CASES[case], ask, None, frozen=fixture))
                self.assertEqual(a["status"], "review")
                self.assertEqual(a["sources"][0]["url"], fixture.pages[case][1]["url"])
                self.assertEqual(a["search"][0]["time"], fixture.now.isoformat())
            self.assertEqual(
                set(fixture.pages),
                {k for k, v in CASES.items() if v["suite"] == "research"},
            )
            with self.assertRaises(KeyError):
                fixture.for_case("missing")
            with self.assertRaises(KeyError):
                fixture.for_case("web05")("https://outside.example", True)

    def test_preview_fallback(self):
        page = {"body": "  Erste   Zeile\n" + "mehr " * 60}
        for snippet in (None, "", "  "):
            value = preview(dict(page, snippet=snippet))
            self.assertTrue(value.startswith("Erste Zeile mehr"))
            self.assertTrue(value.endswith("…"))
            self.assertLessEqual(len(value), 91)
        self.assertEqual(preview(dict(page, snippet="Redaktion")), "Redaktion")

    def test_all_selection_prompts_have_previews(self):
        fixture = Frozen(Path(__file__).parent / "fixtures/frozen.json")
        for case, pages in fixture.pages.items():
            prompts = []

            def choose(text, prompts=prompts):
                if "Wähle bis zu" in text:
                    prompts.append(text)
                    return "1"
                return "test"

            result = execute(CASES[case], choose, None, frozen=fixture)
            self.assertTrue(prompts)
            for page in pages:
                self.assertTrue(preview(page).strip())
                self.assertIn(preview(page), prompts[0])
            self.assertEqual(result["sources"][0]["body"], pages[0]["body"])

    def test_queries(self):
        for raw in [
            "**Websuchanfrage:**\n\n`Destatis 2025`\nKommentar",
            "**Suchanfrage:**\n```\nDestatis 2025\n```",
            "Kurze Websuchanfrage: **„Destatis 2025“**",
        ]:
            self.assertEqual(clean_query(raw), "Destatis 2025")
        self.assertEqual(
            clean_query('"Apache License" site:apache.org'),
            '"Apache License" site:apache.org',
        )
