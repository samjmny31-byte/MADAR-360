"""Run: python qatools/test_ui.py index.html [--static-only]. Requires Playwright Chromium for live checks."""
import argparse
import json
from pathlib import Path

TABS = {
    "الحسابات": "إدارة الحسابات والتكليفات",
    "التفويض": "التفويض المؤسسي المؤقت",
    "نقل المسؤوليات": "نقل المسؤوليات المؤسسية",
    "العهد والأصول": "إدارة العهد والأصول",
    "الرواتب": "إعداد المستحقات والرواتب",
    "القبول": "مركز مراجعة أهلية القبول",
    "التقارير": "مركز المؤشرات والتقارير",
    "الأتمتة": "الأتمتة والمتابعة المؤسسية",
    "الأكاديميات": "الأكاديميات والنتائج",
}


def static_checks(path):
    source = path.read_text(encoding="utf-8")
    modules, _ = json.JSONDecoder().raw_decode(source.split("const modules=", 1)[1])
    assert list(modules) == list(TABS), "Missing or reordered deep links"
    for name, html in modules.items():
        assert 'dir="rtl"' in html and TABS[name] in html, name
    print("9 static module checks passed. No browser results yet.")


def run(path):
    from playwright.sync_api import sync_playwright, expect
    failures = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in (390, 768, 1440):
            page = browser.new_page(viewport={"width": width, "height": 850})
            page.set_default_timeout(5000)
            page.on("pageerror", lambda error: failures.append(f"{width}: {error}"))
            page.goto(path.resolve().as_uri())
            menu = page.locator("nav select")
            frame = page.frame_locator("iframe")
            for index, (name, title) in enumerate(TABS.items()):
                try:
                    button = page.locator("nav").get_by_role("button", name=name, exact=True, include_hidden=True)
                    if menu.is_visible():
                        menu.select_option(label=name)
                    else:
                        button.click()
                    expect(frame.locator("h1")).to_have_text(title)
                    expect(button).to_have_attribute("aria-pressed", "true")
                    expect(menu).to_have_value(str(index))
                    if index:
                        assert page.url.endswith(f"#unit-{index + 1}"), page.url
                    for root in (page, frame):
                        html = root.locator("html")
                        expect(html).to_have_css("direction", "rtl")
                        excess = html.evaluate("el => el.scrollWidth - el.clientWidth")
                        assert excess <= 1, f"horizontal overflow {excess}px"
                    if name == "القبول":
                        frame.locator("#scenario").select_option(label="وثائق ناقصة")
                        expect(frame.get_by_text("القرار محجوب", exact=False)).to_be_visible()
                    if name == "الأتمتة":
                        frame.locator("#title").fill("مراجعة دورية")
                        frame.locator("#details").fill("اختبار جدولة محلي")
                        frame.locator("#create").click()
                        expect(frame.locator("#info")).to_contain_text("إنشاء 3 مهام")
                    print(width, name, "PASS")
                except Exception as error:
                    failures.append(f"{width} {name}: {error}")
            page.close()
        browser.close()
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("preview", type=Path)
    cli.add_argument("--static-only", action="store_true")
    args = cli.parse_args()
    static_checks(args.preview)
    if not args.static_only:
        run(args.preview)
