import asyncio
import json
import os
import re
import time

from scrapling.fetchers import StealthyFetcher

PROXY_KEY_RE = re.compile(r"^PROXY_(\d+)$")
URL = "https://asiafilm.org/4/24edad31287f25fa4cbdc8fb4aab51a7"
SHOT_DIR = "screenshots"

os.makedirs(SHOT_DIR, exist_ok=True)


def parse_proxy(raw_proxy: str, scheme: str = "http") -> str:
    """Convert host:port:user:pass (or a ready URL) into a proxy URL."""
    raw = raw_proxy.strip()

    if "://" in raw:
        return raw

    parts = raw.split(":")

    if len(parts) == 4:
        host, port, user, password = parts
        return f"{scheme}://{user}:{password}@{host}:{port}"

    raise ValueError(
        f"Expected host:port:user:pass format, got: {raw_proxy}"
    )


def get_dynamic_proxies() -> list[dict[str, str]]:
    raw_map: dict[str, str] = {}

    all_secrets_raw = os.getenv("ALL_SECRETS", "").strip()
    if all_secrets_raw:
        parsed = json.loads(all_secrets_raw)
        if isinstance(parsed, dict):
            for key, val in parsed.items():
                if val is not None and str(val).strip():
                    raw_map[str(key)] = str(val).strip()

    for key, val in os.environ.items():
        if PROXY_KEY_RE.match(key) and val and val.strip():
            raw_map.setdefault(key, val.strip())

    numbered: list[tuple[int, str, str]] = []
    for key, raw_val in raw_map.items():
        match = PROXY_KEY_RE.match(key)
        if match:
            numbered.append((int(match.group(1)), key, raw_val))

    numbered.sort(key=lambda item: item[0])

    return [
        {
            "label": key,
            "url": parse_proxy(raw_val),
        }
        for _, key, raw_val in numbered
    ]


PROXIES = get_dynamic_proxies()


async def run_all_sessions():
    results = []

    print(f"\nTotal proxies: {len(PROXIES)}", flush=True)
    print(f"Operating system: {os.name}", flush=True)

    for idx, p in enumerate(PROXIES, start=1):

        host_port = p["url"].split("@")[-1]
        safe_host = host_port.replace(":", "_")

        shot_path = os.path.join(
            SHOT_DIR,
            f"session_{idx:02d}_{safe_host}.png"
        )

        session_start = time.monotonic()

        print(
            f"\n--- Session {idx}/{len(PROXIES)}: "
            f"{host_port} ({p['label']}) ---",
            flush=True
        )

        async def hold_and_scroll(
            page,
            start_time=session_start,
            out_path=shot_path
        ):

            print(
                "Platform:",
                await page.evaluate(
                    "navigator.platform",
                    isolated_context=False
                ),
                flush=True
            )

            info = await page.evaluate("""
            () => ({
                userAgent: navigator.userAgent,
                platform: navigator.platform,
                language: navigator.language,
                languages: navigator.languages,
                timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                screen: `${screen.width}x${screen.height}`,
                viewport: `${innerWidth}x${innerHeight}`,
                devicePixelRatio: devicePixelRatio
            })
            """, isolated_context=False)

            print("Browser Environment:", info, flush=True)

            fingerprint = await page.evaluate("""
            async () => {
                const gl = document.createElement('canvas').getContext('webgl');
                const debug = gl?.getExtension('WEBGL_debug_renderer_info');

                let uaData = null;

                if (navigator.userAgentData) {
                    uaData = await navigator.userAgentData.getHighEntropyValues([
                        'platform',
                        'platformVersion',
                        'architecture',
                        'bitness',
                        'model',
                        'fullVersionList'
                    ]);
                }

                return {
                    userAgent: navigator.userAgent,
                    platform: navigator.platform,
                    userAgentData: uaData,
                    language: navigator.language,
                    languages: navigator.languages,
                    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                    hardwareConcurrency: navigator.hardwareConcurrency,
                    deviceMemory: navigator.deviceMemory,
                    maxTouchPoints: navigator.maxTouchPoints,
                    webglVendor: debug ? gl.getParameter(debug.UNMASKED_VENDOR_WEBGL) : null,
                    webglRenderer: debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : null
                };
            }
            """, isolated_context=False)

            print("Browser fingerprint:", fingerprint, flush=True)

            # await page.screenshot(
            #     path=out_path,
            #     full_page=True
            # )

            # print("Screenshot saved:", out_path, flush=True)

        try:
            page = await StealthyFetcher.async_fetch(
                URL,
                proxy=p["url"],
                headless=True,
                network_idle=True,
                timeout=60000,
                page_action=hold_and_scroll,
            )

            duration = round(
                time.monotonic() - session_start, 2
            )

            saved = os.path.exists(shot_path)

            row = {
                "session": idx,
                "proxy": host_port,
                "location": p["label"],
                "status": page.status,
                "final_url": page.url,
                "title": (
                    page.css("title::text").get() or ""
                ).strip(),
                "html_len": len(page.html_content or ""),
                "screenshot": shot_path if saved else None,
                "elapsed_s": duration,
            }

            print(
                f"Done in {duration}s | "
                f"Status: {row['status']} | "
                f"Final URL: {row['final_url']} | "
                f"HTML: {row['html_len']} chars",
                flush=True
            )

        except Exception as exc:

            duration = round(
                time.monotonic() - session_start, 2
            )

            row = {
                "session": idx,
                "proxy": host_port,
                "location": p["label"],
                "status": "ERROR",
                "final_url": None,
                "title": str(exc)[:120],
                "html_len": 0,
                "screenshot": None,
                "elapsed_s": duration,
            }

            print(
                f"Failed in {duration}s | Error: {exc}",
                flush=True
            )

        results.append(row)

    return results


results = asyncio.run(run_all_sessions())

print("\n========== FINAL RESULTS ==========", flush=True)

for result in results:
    print(result, flush=True)
