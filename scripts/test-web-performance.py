"""Local browser checks with delayed Google/session fixtures; no real login or payments."""
import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome",headless=True)
        for width in (390,1440):
            context = await browser.new_context(viewport={"width":width,"height":900},device_scale_factor=1)
            await context.add_init_script("localStorage.setItem('motion-web-theme','light')")
            page = await context.new_page()
            fonts,errors = [],[]
            page.on("request",lambda request:fonts.append(request.url) if request.url.endswith((".ttf",".woff2")) else None)
            page.on("pageerror",lambda error:errors.append(str(error)))
            async def intercept(route):
                if "accounts.google.com/gsi/client" in route.request.url:
                    await asyncio.sleep(1.5)
                    return await route.fulfill(content_type="application/javascript",body="window.google={accounts:{id:{initialize(){},renderButton(n){const b=document.createElement('button');b.textContent='Continue with Google';b.style.height='40px';n.append(b);}}}};")
                if "/app/session/" in route.request.url:
                    await asyncio.sleep(1)
                    return await route.fulfill(content_type="application/json",body=json.dumps({"ok":True,"user":None,"csrf":"test","nonce":"test","google_client_id":"test.apps.googleusercontent.com"}))
                await route.continue_()
            await page.route("**/*",intercept)
            await page.goto("http://127.0.0.1:8877/",wait_until="domcontentloaded")
            assert await page.locator("main#login").is_visible()
            assert await page.locator("#startup").is_hidden()
            assert await page.evaluate("document.documentElement.dataset.theme")=="light","CSP must permit saved-theme bootstrap"
            before = await page.locator("#google-button").bounding_box()
            await page.wait_for_selector("#google-button button")
            await page.evaluate("document.fonts.ready")
            after = await page.locator("#google-button").bounding_box()
            assert before["height"]==after["height"]==48
            assert not any(url.endswith(".ttf") for url in fonts),fonts
            assert len(set(url for url in fonts if url.endswith(".woff2")))==2,fonts
            await page.wait_for_function("() => document.querySelector('#login-intro').readyState >= 2")
            assert await page.locator('#login-intro').evaluate('(video)=>video.muted && video.loop')
            assert await page.locator('#login-intro').evaluate('(video)=>Math.abs(video.getBoundingClientRect().width/video.getBoundingClientRect().height-16/9)<.02')
            output = ROOT/"artifacts/web-review"
            output.mkdir(parents=True,exist_ok=True)
            await page.screenshot(path=str(output/f"performance-login-{width}.png"),full_page=True)
            assert not errors,errors
            print("PASS",width,"visible main, responsive intro video, WOFF2 only, stable Google slot, saved theme + CSP")
            await context.close()
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
