import asyncio, shutil, glob, os
from playwright.async_api import async_playwright
HLS = open("/home/claude/tools/node_modules/hls.js/dist/hls.min.js").read()
async def gui(p):
    br = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--autoplay-policy=no-user-gesture-required"])
    ctx = await br.new_context(viewport={"width": 1280, "height": 720}, record_video_dir="rec_gui", record_video_size={"width": 1280, "height": 720})
    page = await ctx.new_page()
    await page.route("https://cdn.jsdelivr.net/npm/hls.js@1", lambda r: r.fulfill(body=HLS, content_type="application/javascript"))
    await page.goto("http://localhost:8000/")
    await page.wait_for_selector("#library option", state="attached")
    await page.wait_for_timeout(1500)
    await page.fill("#duration", "10"); await page.wait_for_timeout(600)
    await page.select_option("#codec", "av1"); await page.wait_for_timeout(800)
    await page.fill("#bitrate", "1M"); await page.wait_for_timeout(800)
    await page.click("#go")
    await page.wait_for_selector("#result video", timeout=180000)
    await page.wait_for_timeout(7000)
    await page.click("#modeTabs button[data-mode=hls]"); await page.wait_for_timeout(1000)
    await page.click("#go")
    await page.wait_for_selector("#result .levels button:nth-child(5)", timeout=240000)
    await page.wait_for_timeout(3000)
    for label in ["360p", "1080p", "Auto"]:
        await page.click(f"#result .levels button:has-text('{label}')"); await page.wait_for_timeout(3500)
    await ctx.close(); await br.close()
async def main():
    async with async_playwright() as p:
        await gui(p)
asyncio.run(main())
f = glob.glob("rec_gui/*.webm")[0]; shutil.move(f, "gui.webm"); print("ok")
