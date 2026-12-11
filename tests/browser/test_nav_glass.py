import argparse
import unittest
from itertools import product
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright


PREVIEW = Path(__file__).resolve().parents[2] / "dev" / "nav-glass.html"
COLORS = ("#ffd900", "#005860")
VIEWPORTS = ((320, 568), (390, 844))
LABELS = ("TIMETABLE", "FILES", "BOOKS")


class NavGlassTest(unittest.TestCase):
    channel = None
    screenshots = None

    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(channel=cls.channel)
        cls.addClassCleanup(cls.browser.close)

    def test_nav_at_mobile_widths(self):
        for (width, height), brand in product(VIEWPORTS, COLORS):
            with self.subTest(width=width, brand=brand):
                self.check_nav(width, height, brand)

    def check_nav(self, width, height, brand):
        context = self.browser.new_context(
            viewport={"width": width, "height": height},
            is_mobile=True,
            has_touch=True,
        )
        self.addCleanup(context.close)
        page = context.new_page()
        page.goto(f"{PREVIEW.as_uri()}?{urlencode({'brand': brand})}")
        expect(page.locator("html")).to_have_css("--brand", brand)

        nav = page.locator("#bottomNav")
        buttons = nav.get_by_role("button")
        expect(buttons).to_have_text(list(LABELS))
        for index, label in enumerate(LABELS):
            with self.subTest(label=label):
                button = nav.get_by_role("button", name=label, exact=True)
                if index:
                    button.tap()
                expect(nav.locator('[aria-current="page"]')).to_have_count(1)
                expect(button).to_have_attribute("aria-current", "page")
                nav.evaluate("""async nav => {
                    await Promise.all(nav.getAnimations({subtree: true})
                        .map(animation => animation.finished));
                }""")
                self.check_layout(nav, width, height)
                indicator = nav.locator("#navIndicator").bounding_box()
                target = button.bounding_box()
                self.assertAlmostEqual(indicator["x"], target["x"], delta=1)
                self.assertAlmostEqual(indicator["width"], target["width"], delta=1)

                if self.screenshots:
                    page.screenshot(path=self.screenshots / f"{width}-{brand[1:]}-{label.lower()}.png")

        nav.get_by_role("button", name=LABELS[0], exact=True).press("Enter")
        expect(nav.locator('[aria-current="page"]')).to_have_text(LABELS[0])

    def check_layout(self, nav, width, height):
        # 要素の箱に加えて、実際の文字列が占める範囲を測る。
        items = nav.locator(".navbtn").evaluate_all("""buttons => buttons.map(button => {
            const label = button.querySelector(".navpill > span");
            const range = new Range();
            range.selectNodeContents(label);
            return {
                label: label.textContent,
                button: button.getBoundingClientRect().toJSON(),
                text: range.getBoundingClientRect().toJSON(),
                lines: range.getClientRects().length,
            };
        })""")
        for item in items:
            with self.subTest(visible_label=item["label"]):
                box, text = item["button"], item["text"]
                self.assertGreaterEqual(box["width"], 44)
                self.assertGreaterEqual(box["height"], 44)
                self.assertGreaterEqual(box["left"], 0)
                self.assertGreaterEqual(box["top"], 0)
                self.assertLessEqual(box["right"], width)
                self.assertLessEqual(box["bottom"], height)
                self.assertEqual(item["lines"], 1)
                self.assertGreater(text["width"], 0)
                self.assertGreater(text["height"], 0)
                self.assertGreaterEqual(text["left"], box["left"])
                self.assertLessEqual(text["right"], box["right"])
                self.assertGreaterEqual(text["top"], box["top"])
                self.assertLessEqual(text["bottom"], box["bottom"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="t-podのボトムナビをスマホ幅で確認します。")
    parser.add_argument("--channel", choices=("chrome", "msedge"), help="インストール済みのブラウザを使う")
    parser.add_argument("--screenshots", type=Path, help="比較用のPNGをこのフォルダに保存する")
    args = parser.parse_args()
    NavGlassTest.channel = args.channel
    NavGlassTest.screenshots = args.screenshots
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    unittest.main(argv=[__file__], verbosity=2)
