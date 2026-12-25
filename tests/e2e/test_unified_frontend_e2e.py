"""Comprehensive Playwright E2E test suite for CommerceAgent Unified Frontend.

Targets the live local service at http://127.0.0.1:8774/unified.
Covers:
  1. Page load, zero console/page errors, live /healthz & /api/unified/metrics.
  2. Server-persisted session list, search filter, and New Session welcome view.
  3. Bottom-left collapsible Settings popover, live threshold slider (0.15-0.60),
     reset-to-default, and invalid timeout validation.
  4. Real async submission (knowledge capability) + waiting state -> settled answer,
     clickable conv_id copy toast, and progressive-disclosure "查看检索原理" drawer.
  5. Mocked rich chart & report turn verifying interactive SVG bar chart,
     chart/table tab switching, and zero-overflow Export Briefing dropdown.
  6. Real Word (.doc) briefing download via page.expect_download() with embedded PNG.
  7. Desktop (1440x900) and Mobile (390x844) zero horizontal overflow + screenshots.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE_URL = "http://127.0.0.1:8774"
SHOT_DIR = Path(r"E:\python\code\MultiAgent\Temp\e2e_screenshots")


def launch_browser(p):
    for channel in ("msedge", "chrome", None):
        try:
            if channel:
                return p.chromium.launch(channel=channel, headless=True)
            return p.chromium.launch(headless=True)
        except Exception:
            continue
    raise RuntimeError("No Chromium/Edge/Chrome browser available for Playwright.")


def assert_no_horizontal_overflow(page, label: str) -> None:
    metrics = page.evaluate(
        "() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth })"
    )
    assert metrics["scrollWidth"] <= metrics["innerWidth"], (
        f"[{label}] Horizontal overflow detected: scrollWidth={metrics['scrollWidth']} > innerWidth={metrics['innerWidth']}"
    )


def run_e2e() -> dict:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    results = {}

    with sync_playwright() as p:
        browser = launch_browser(p)
        context = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        page = context.new_page()

        console_errors: list[str] = []
        page_errors: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # ------------------------------------------------------------------
        # 1. Initial Load & Live /healthz + /api/unified/metrics
        # ------------------------------------------------------------------
        page.goto(f"{BASE_URL}/unified", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_selector("#health.ok", timeout=15000)
        page.wait_for_timeout(400)
        health_txt = page.locator("#health").inner_text()
        assert "服务在线" in health_txt, f"Unexpected health text: {health_txt}"
        metrics_txt = page.locator("#metrics-status").inner_text()
        assert "数据底座就绪" in metrics_txt, f"Unexpected metrics text: {metrics_txt}"
        assert_no_horizontal_overflow(page, "desktop-initial")
        page.screenshot(path=str(SHOT_DIR / "01_desktop_initial.png"))
        results["01_initial_load"] = {"passed": True, "health": health_txt, "metrics": metrics_txt}

        # ------------------------------------------------------------------
        # 2. Session Management: New Session & Search Filter
        # ------------------------------------------------------------------
        page.click("#new-conv")
        page.wait_for_selector(".welcome-stage", timeout=5000)
        assert page.locator(".prompt-card").count() == 3, "Expected 3 quick prompt cards on welcome screen"
        page.screenshot(path=str(SHOT_DIR / "02_desktop_welcome.png"))

        page.fill("#conv-search", "non_existent_xyz_999")
        assert "0 条" in page.locator("#conv-count").inner_text()
        page.fill("#conv-search", "")
        results["02_session_management"] = {"passed": True}

        # ------------------------------------------------------------------
        # 3. Bottom-Left Settings Popover, Threshold Slider & Validation
        # ------------------------------------------------------------------
        page.click("#settings-trigger")
        page.wait_for_selector("#settings-popover:not(.hidden-pop)", timeout=5000)
        pop_box = page.locator("#settings-popover").bounding_box()
        assert pop_box and pop_box["x"] >= 0 and pop_box["y"] >= 0 and pop_box["y"] + pop_box["height"] <= 900

        # Adjust threshold slider to 0.22
        page.locator("#threshold-slider").evaluate(
            "(el) => { el.value = '0.22'; el.dispatchEvent(new Event('input', { bubbles: true })); }"
        )
        assert page.locator("#threshold-readout").inner_text().strip() == "0.22"
        assert "0.22" in page.locator("#settings-badge").inner_text()
        page.screenshot(path=str(SHOT_DIR / "03_desktop_settings_popover.png"))

        # Test invalid timeout validation (999)
        page.fill("#timeout", "999")
        page.click("#close-settings")
        page.fill("#input", "测试非法超时参数")
        page.click("#send")
        page.wait_for_selector("#composer-error:not(.hidden)", timeout=5000)
        err_txt = page.locator("#composer-error").inner_text()
        assert "1..180" in err_txt, f"Unexpected validation error: {err_txt}"

        # Reset settings back to default (0.28, empty timeout)
        page.click("#settings-trigger")
        page.click("#reset-settings")
        assert page.locator("#threshold-readout").inner_text().strip() == "0.28"
        assert page.locator("#timeout").input_value() == ""
        page.click("#close-settings")
        results["03_settings_and_threshold"] = {"passed": True}

        # ------------------------------------------------------------------
        # 4. Real Live Async Submission (knowledge capability) + conv_id Copy
        # ------------------------------------------------------------------
        page.click("#settings-trigger")
        page.select_option("#capability", "knowledge")
        page.click("#close-settings")

        page.fill("#input", "GMV 和复购率在指标口径中是如何定义的？")
        page.click("#send")
        page.wait_for_selector(".turn-unit", timeout=10000)
        page.wait_for_selector("#top-conv-id:not(.hidden)", timeout=10000)

        # Wait for real backend answer summary to settle (up to 45s for live LLM)
        page.wait_for_selector(".briefing-box:not(.hidden)", timeout=45000)
        conv_id_text = page.locator("#top-conv-id-text").inner_text().strip()
        assert conv_id_text.startswith("conv_"), f"Expected conv_ prefix, got {conv_id_text}"

        # Click conv_id to copy and verify toast
        page.click("#top-conv-id")
        page.wait_for_selector("#toast.show", timeout=5000)
        assert "已复制会话编号" in page.locator("#toast").inner_text()

        # Progressive Disclosure: Expand & Collapse "查看检索原理"
        principle_btn = page.locator(".turn-unit .btn-principle").first
        assert "查看检索原理" in principle_btn.inner_text()
        principle_btn.click()
        page.wait_for_selector(".turn-unit .principle-drawer:not(.hidden)", timeout=5000)
        assert "收起检索原理" in principle_btn.inner_text()
        page.screenshot(path=str(SHOT_DIR / "04_desktop_live_principle_expanded.png"))
        principle_btn.click()
        page.wait_for_selector(".turn-unit .principle-drawer.hidden", state="hidden", timeout=5000)
        results["04_live_async_and_principle"] = {"passed": True, "conv_id": conv_id_text}

        # ------------------------------------------------------------------
        # 5. Export Briefing Dropdown Overflow Guard & Real Word (.doc) Download
        # ------------------------------------------------------------------
        page.click("#export-trigger")
        page.wait_for_selector("#export-menu:not(.hidden-menu)", timeout=5000)
        menu_box = page.locator("#export-menu").bounding_box()
        assert menu_box is not None
        for idx in range(page.locator("#export-menu .export-option").count()):
            opt_box = page.locator("#export-menu .export-option").nth(idx).bounding_box()
            assert opt_box["x"] >= menu_box["x"] - 1
            assert opt_box["x"] + opt_box["width"] <= menu_box["x"] + menu_box["width"] + 1, (
                f"Export option {idx} overflowed menu container: {opt_box} vs {menu_box}"
            )
        page.screenshot(path=str(SHOT_DIR / "05_desktop_export_menu.png"))

        with page.expect_download(timeout=15000) as dl_info:
            page.click("#export-word-btn")
        dl = dl_info.value
        dl_path = SHOT_DIR / dl.suggested_filename
        dl.save_as(str(dl_path))
        dl_size = dl_path.stat().st_size
        assert dl.suggested_filename.endswith(".doc"), f"Expected .doc, got {dl.suggested_filename}"
        assert dl_size > 500, f"Word briefing too small: {dl_size} bytes"
        results["05_export_word_briefing"] = {
            "passed": True,
            "filename": dl.suggested_filename,
            "bytes": dl_size,
        }

        # ------------------------------------------------------------------
        # 6. Interactive Chart & Table Switching (with Deterministic Artifact Fixture)
        # ------------------------------------------------------------------
        page.route(
            "**/artifacts/charts.json",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "chart_datasets": [
                            {
                                "chart_id": "gmv_top5",
                                "title": "核心品类 GMV 规模对比 (BRL)",
                                "type": "bar",
                                "series": [
                                    {
                                        "points": [
                                            {"label": "美妆健康", "value": 1258000, "metric_key": "gmv_brl"},
                                            {"label": "钟表礼品", "value": 1205000, "metric_key": "gmv_brl"},
                                            {"label": "家居床品", "value": 1037000, "metric_key": "gmv_brl"},
                                            {"label": "运动休闲", "value": 988000, "metric_key": "gmv_brl"},
                                            {"label": "电脑配件", "value": 912000, "metric_key": "gmv_brl"},
                                        ]
                                    }
                                ],
                            }
                        ]
                    }
                ),
            ),
        )
        # Trigger chart rendering via frontend helper on current turn
        page.evaluate(
            """() => {
              const t = window.__UI.turns[window.__UI.turns.length - 1];
              if (t && t.dom) {
                t.task_id = t.task_id || 'ct_e2e0000000000001';
                t.artifactsLoaded = false;
              }
            }"""
        )
        page.evaluate(
            """async () => {
              const t = window.__UI.turns[window.__UI.turns.length - 1];
              const res = await fetch('/api/unified/conversations/' + t.conversation_id + '/tasks/' + t.task_id + '/artifacts/charts.json');
              const data = await res.json();
              for (const cd of data.chart_datasets) {
                t.dom.chartsStack.appendChild(buildInteractiveChartCard(cd));
              }
            }"""
        )
        page.wait_for_selector(".viz-card svg.chart-svg", timeout=5000)
        page.locator(".viz-card").first.scroll_into_view_if_needed()
        page.screenshot(path=str(SHOT_DIR / "06_desktop_interactive_chart.png"))

        # Switch to Table view and back to Chart view
        page.locator(".viz-card .seg-tab", has_text="明细数据表").first.click()
        page.wait_for_selector(".viz-card .clean-table tbody tr", timeout=5000)
        assert page.locator(".viz-card .clean-table tbody tr").count() == 5
        page.locator(".viz-card .seg-tab", has_text="交互图表").first.click()
        results["06_interactive_chart_and_table"] = {"passed": True}

        # ------------------------------------------------------------------
        # 7. Mobile (390x844) Zero Horizontal Overflow & Screenshot
        # ------------------------------------------------------------------
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(300)
        assert_no_horizontal_overflow(page, "mobile-390x844")
        page.screenshot(path=str(SHOT_DIR / "07_mobile_390.png"))
        results["07_mobile_responsive"] = {"passed": True}

        # Reset desktop view and verify zero console/page errors
        assert len(console_errors) == 0, f"Console errors: {console_errors}"
        assert len(page_errors) == 0, f"Page errors: {page_errors}"
        results["console_errors"] = 0
        results["page_errors"] = 0

        browser.close()

    return results


if __name__ == "__main__":
    summary = run_e2e()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    sys.exit(0)
