"""Linux Chromium smoke tests against loopback; independent of runtime imports."""
import csv
import io
import json
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

URL = "http://127.0.0.1:8501"
ROUTES = {
    "": "Executive Overview", "demographics": "Demographics", "poverty-income": "Poverty & Income",
    "economic-intelligence": "Economic Intelligence", "labor-market": "Labor Market",
    "province-comparison": "Province Comparison", "geographic-intelligence": "Geographic Intelligence",
    "statistical-explorer": "Statistical Explorer", "dataset-explorer": "Dataset Explorer",
    "forecasting-lab": "Forecasting Lab", "scenario-simulator": "Scenario Simulator",
    "synthetic-generator": "Synthetic Generator", "export-center": "Export Center",
    "methodology": "Methodology & About",
}


def canvas(page, color):
    page.wait_for_function(
        "color => getComputedStyle(document.querySelector('[data-testid=stApp]')).backgroundColor === color", arg=color)


def download(page, name):
    with page.expect_download() as pending:
        page.get_by_text(name, exact=True).click()
    return pending.value.path().read_bytes()


def verify_route(page, slug, title, theme):
    page.goto(f"{URL}/{slug}")
    expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
    expect(page.get_by_text("SYNTHETIC DATA ONLY", exact=True)).to_be_visible()
    color = "rgb(250, 250, 250)" if theme == "light" else "rgb(9, 9, 11)"
    if page.locator("[data-testid=stApp]").evaluate("(el)=>getComputedStyle(el).backgroundColor") != color:
        page.locator("[data-testid=stMainMenu] button").click()
        page.get_by_text(theme.capitalize(), exact=True).click()
        page.get_by_role("heading", name=title, exact=True).click()
    canvas(page, color)
    if theme == "light":
        page.get_by_role("button", name="Sync chart theme").click()
    if slug == "":
        ink = "#141417" if theme == "light" else "#F5F5F5"
        page.wait_for_function("ink => document.querySelector('.js-plotly-plot')?.layout?.font.color === ink", arg=ink)
    if slug == "geographic-intelligence":
        page.get_by_text("Load offline map", exact=True).click()
        expect(page.locator(".shapelayer path")).to_have_count(6)
    if slug == "forecasting-lab":
        page.get_by_role("button", name="Apply forecast filters").click()
        expect(page.get_by_text(re.compile("Validation-selected model:"))).to_be_visible()
        page.get_by_text("Hypothetical projections", exact=True).click()
        expect(page.get_by_text(re.compile("Leads 13.24 are beyond"))).to_be_visible()
    if slug == "scenario-simulator":
        page.get_by_role("button", name="Apply scenario").click()
        expect(page.get_by_role("heading", name=re.compile("^Applied"))).to_be_visible()
        page.get_by_role("button", name="Reset", exact=True).click()
        expect(page.get_by_text("Apply assumptions to load", exact=False)).to_be_visible()
    if slug == "synthetic-generator":
        page.get_by_role("button", name="Apply preview configuration").click()
        expect(page.get_by_text("validation checks passed", exact=False)).to_be_visible()
        page.get_by_role("button", name="Reset", exact=True).click()
        expect(page.get_by_text("Apply a configuration to generate", exact=False)).to_be_visible()
    if slug == "export-center":
        page.get_by_role("button", name="Prepare export").click()
        entries = list(csv.DictReader(io.StringIO(download(page, "Download CSV").decode("utf-8-sig"))))
        assert entries and "generation_run_id" in entries[0]
        assert json.loads(download(page, "Download JSON"))["records"]
        html = download(page, "Download offline HTML")
        assert b"MIT License" in html and b"Synthetic" in html and b"connect-src 'none'" in html
    expect(page.locator("[data-testid=stException]")).to_have_count(0)
    print(f"{theme}: {title} passed", flush=True)


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for theme in ("dark", "light"):
        context = browser.new_context(viewport={"width": 1440, "height": 1050}, color_scheme=theme)
        context.route("**/*", lambda route: route.continue_() if urlsplit(route.request.url).hostname == "127.0.0.1" else route.abort())
        page = context.new_page()
        page.set_default_timeout(20_000)
        for slug, title in ROUTES.items():
            verify_route(page, slug, title, theme)
        context.close()
    browser.close()
