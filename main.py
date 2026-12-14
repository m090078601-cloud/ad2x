
import asyncio
import os
import time

from scrapling.fetchers import StealthyFetcher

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


RAW_PROXIES = [
    {
        "label": "New Proxy 1",
        "raw": os.getenv("PROXY_1", "")
    },
    {
        "label": "UK - London",
        "raw": os.getenv("PROXY_2", "")
    },
]

RAW_PROXIES = [
    item for item in RAW_PROXIES if item["raw"].strip()
]

PROXIES = [
    {
        "label": item["label"],
        "url": parse_proxy(item["raw"])
    }
    for item in RAW_PROXIES
]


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

            await page.screenshot(
                path=out_path,
                full_page=True
            )

            print("Screenshot saved:", out_path, flush=True)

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
