"""The same bounded page checks run on the desktop and in GitHub Actions."""
from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Target = Literal["windows", "ubuntu", "macos"]
BROWSERS = {"windows": "Edge", "ubuntu": "Chrome", "macos": "WebKit"}
SYSTEMS = {"windows": "Windows", "ubuntu": "Linux", "macos": "Darwin"}
VIEWPORTS = {"desktop": (1366, 768), "mobile": (390, 844)}
MAX_SCREENSHOT = 4 * 1024 * 1024


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    url: str = Field(min_length=1, max_length=2048)
    expected_text: str = Field(default="", max_length=160)
    viewport: Literal["desktop", "mobile"] = "desktop"

    @field_validator("url")
    @classmethod
    def validate_url(cls, value):
        parts = urlsplit(value)
        if (parts.scheme not in {"https", "http"} or not parts.hostname or parts.username is not None
                or parts.password is not None or "\\" in value or any(c.isspace() or ord(c) < 32 for c in value)):
            raise ValueError("Use an HTTP or HTTPS page URL without embedded credentials.")
        if parts.port == 0:
            raise ValueError("Choose a valid port.")
        return value

    def require_public(self):
        parts = urlsplit(self.url)
        host = parts.hostname.rstrip(".").lower()
        if (parts.scheme != "https" or parts.query or parts.fragment or parts.port not in (None, 443)
                or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host)
                or host.endswith((".local", ".localhost", ".internal", ".test"))):
            raise ValueError("GitHub checks require a public HTTPS address without a query, fragment or custom port.")
        if host.rsplit(".", 1)[-1].isdigit():
            raise ValueError("Use a public domain name for GitHub checks.")


class Probe(Check):
    run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    target: Target

    @model_validator(mode="after")
    def remote_constraints(self):
        if self.target != "windows":
            self.require_public()
        return self


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    target: Target
    browser: str = Field(max_length=80)
    os_version: str = Field(max_length=100)
    status: Literal["passed", "failed"]
    http_status: int | None = Field(default=None, ge=100, le=599)
    title: str = Field(default="", max_length=250)
    duration_ms: int = Field(default=0, ge=0, le=300000)
    failures: list[str] = Field(default_factory=list, max_length=15)
    log: list[str] = Field(default_factory=list, max_length=40)
    screenshot: bool = False

    @model_validator(mode="after")
    def validate_result(self):
        if any(len(line) > 600 for line in self.log + self.failures):
            raise ValueError("Browser output is too long.")
        if self.status == "passed" and (self.failures or not self.screenshot or not self.http_status
                                        or self.http_status >= 400):
            raise ValueError("Incomplete successful result.")
        if self.status == "failed" and not self.failures:
            raise ValueError("Missing failure details.")
        return self


def run_probe(probe: Probe, folder: Path) -> Evidence:
    from playwright.sync_api import sync_playwright

    started = time.monotonic()
    target = probe.target
    result = Evidence(run_id=probe.run_id, target=target, browser=BROWSERS[target],
                      os_version=platform.release(), status="failed", failures=["Browser did not finish."])
    result.failures.clear()

    def record(message):
        if len(result.log) < 40:
            result.log.append(message[:600])

    def fail(message):
        if len(result.failures) < 15:
            result.failures.append(message[:600])

    try:
        if platform.system() != SYSTEMS[target]:
            raise RuntimeError("This check is running on the wrong operating system.")
        if target == "ubuntu":
            release = platform.freedesktop_os_release()
            if release.get("ID") != "ubuntu":
                raise RuntimeError("The runner is not Ubuntu.")
            result.os_version = release["VERSION_ID"]
        elif target == "macos":
            result.os_version = platform.mac_ver()[0]
        else:
            result.os_version = platform.version()

        width, height = VIEWPORTS[probe.viewport]
        with sync_playwright() as runtime:
            if target == "macos":
                browser = runtime.webkit.launch(headless=True, timeout=20000)
            else:
                browser = runtime.chromium.launch(
                    channel="msedge" if target == "windows" else "chrome",
                    headless=True, chromium_sandbox=True, timeout=20000,
                )
            try:
                result.browser += " " + browser.version
                context = browser.new_context(viewport={"width": width, "height": height}, accept_downloads=False,
                                              service_workers="block", permissions=[])
                page = context.new_page()
                page.set_default_timeout(5000)
                page.on("console", lambda msg: record(f"{msg.type}: {msg.text}")
                        if msg.type in {"warning", "error"} else None)
                page.on("pageerror", lambda error: fail(f"Uncaught JavaScript error: {error}"))
                page.on("requestfailed", lambda req: record(f"{req.resource_type}: {req.failure}"))
                try:
                    response = page.goto(probe.url, wait_until="domcontentloaded", timeout=25000)
                    if response is None:
                        fail("The page returned no HTTP response.")
                    else:
                        result.http_status = response.status
                        record(f"HTTP {response.status} · {width} × {height}")
                        if response.status >= 400:
                            fail(f"The page returned HTTP {response.status}.")
                    page.locator("body").wait_for(state="visible")
                    result.title = page.title()[:250]
                    if probe.expected_text:
                        page.get_by_text(probe.expected_text, exact=False).filter(visible=True).first.wait_for(
                            state="visible"
                        )
                        record("Expected text is visible.")
                    overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
                    if overflow > 2:
                        fail(f"The page overflows the viewport horizontally by {overflow} px.")
                except Exception as exc:
                    fail(f"Page check failed: {exc}")
                try:
                    image = page.screenshot(animations="disabled", timeout=7000, type="png")
                    if len(image) > MAX_SCREENSHOT:
                        fail("The screenshot exceeded the 4 MiB limit.")
                    else:
                        (folder / "screen.png").write_bytes(image)
                        result.screenshot = True
                except Exception as exc:
                    fail(f"Screenshot unavailable: {exc}")
            finally:
                browser.close()
    except Exception as exc:
        fail(f"Unable to run the browser: {exc}")
    result.duration_ms = round((time.monotonic() - started) * 1000)
    result.status = "failed" if result.failures else "passed"
    return result


def main():
    # The only user-controlled values are data. No URL or assertion is interpolated into a shell.
    if os.getenv("GITHUB_ACTIONS") == "true":
        payload = json.loads(os.environ["OMNIOS_CHECK"])
        probe = Probe.model_validate({key: payload[key] for key in ("url", "expected_text", "viewport", "run_id")}
                                     | {"target": os.environ["OMNIOS_TARGET"]})
        probe.require_public()
    else:
        probe = Probe.model_validate_json(sys.stdin.buffer.read(8192))
    folder = Path("website-result")
    folder.mkdir(exist_ok=False)
    result = run_probe(probe, folder)
    (folder / "result.json").write_text(result.model_dump_json(), encoding="utf-8")
    return 0 if result.status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
