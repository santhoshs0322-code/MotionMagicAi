"""Offline responsive checks. Run the local testing server on 8877 first."""
import asyncio,importlib.util,json
from pathlib import Path
from playwright.async_api import async_playwright
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('fixtures',ROOT/'scripts/test-web-ui.py');fixtures=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixtures)
ORIGIN='http://127.0.0.1:8877'
OUT=ROOT/'artifacts/responsive-review';OUT.mkdir(parents=True,exist_ok=True)
async def main(widths=(320,390,768,1024,1366,1920,2560)):
 async with async_playwright() as p:
  browser=await p.chromium.launch(channel='chrome',headless=True)
  for width in widths:
   page=await browser.new_page(viewport={'width':width,'height':960},reduced_motion='reduce')
   errors=[];identity=[fixtures.USER];page.on('pageerror',lambda e:errors.append(str(e)))
   async def route(r):
    path=r.request.url.removeprefix(ORIGIN).split('?')[0];data=None
    if not r.request.url.startswith(ORIGIN):return await r.abort()
    if path=='/app/session/':data=dict(ok=True,user=identity[0],csrf='offline',google_client_id='')
    elif path=='/api/v1/wallet':data=dict(ok=True,available_credits=28975)
    elif path=='/api/v1/capabilities':data=dict(ok=True,cloud=fixtures.RATES)
    elif path=='/api/v1/templates':data=dict(ok=True,templates=fixtures.TEMPLATES,banners=[])
    elif path=='/api/v1/jobs':data=dict(ok=True,jobs=[])
    elif path=='/app/packs/':data=dict(ok=True,packs=fixtures.PACKS,enabled=True,test=True)
    elif path=='/app/payments/':data=dict(ok=True,orders=[])
    if data is not None:return await r.fulfill(content_type='application/json',body=json.dumps(data))
    await r.continue_()
   await page.route('**/*',route)
   await page.goto(ORIGIN,wait_until='networkidle')
   await page.wait_for_selector('#studio:not(.hidden)')
   for language in (['en','hi','ta','te'] if width in [390,1366] else ['en']):
    await page.evaluate('(lang)=>window.MotionI18n.set(lang)',language)
    for theme in ['dark','light']:
     await page.evaluate('(t)=>document.documentElement.dataset.theme=t',theme)
     for destination in ['home','create','templates','projects','credits']:
      await (page.locator(".balance:visible").first if destination=="credits" else page.locator(f'[data-page="{destination}"]:visible').first).click()
      await page.wait_for_timeout(60)
      overflow=await page.evaluate('document.documentElement.scrollWidth>innerWidth+1')
      if overflow:
       details=await page.evaluate('()=>[...document.querySelectorAll("body *")].filter(n=>n.getBoundingClientRect().right>innerWidth+1&&getComputedStyle(n).position!=="fixed").map(n=>[n.tagName,n.id,n.className,n.getBoundingClientRect().right]).slice(0,12)')
       raise AssertionError((width,language,theme,destination,details))
      if destination=='credits':
       assert await page.locator('#page-credits video').count()==0
       for card in await page.locator('#packs .pack-card').all():
        bounds=await card.bounding_box();button=await card.locator('button').bounding_box()
        assert button['y']+button['height']<=bounds['y']+bounds['height']+1,(width,language,'clipped purchase',bounds,button)
        if language=='en' and width>=390:assert abs(bounds['width']-bounds['height'])<2,(width,bounds)
       if width==1366 and language=='en' and theme=='dark':
        await page.emulate_media(reduced_motion='no-preference')
        assert await page.locator('#packs .featured-pack').evaluate('(n)=>getComputedStyle(n,"::before").animationName')=='pricing-glow'
        await page.emulate_media(reduced_motion='reduce')
        assert await page.locator('#packs .featured-pack').evaluate('(n)=>getComputedStyle(n,"::before").animationName')=='none'
       assert await page.locator('#packs').evaluate('(n)=>!!(n.compareDocumentPosition(document.querySelector(".phone-panel"))&Node.DOCUMENT_POSITION_FOLLOWING)')
       if language=='en' and theme=='dark':await page.screenshot(path=str(OUT/f'pricing-{width}.png'))
      if destination=='home':
       h=await page.locator('.home-motion-banner').bounding_box();button=await page.locator('.home-motion-copy button').bounding_box()
       assert h['height']<=422 and button['y']>h['y']+h['height']/2,(h,button)
       if language=='en' and theme=='dark':await page.screenshot(path=str(OUT/f'home-{width}.png'))
   identity[0]=None
   for path in ['/', '/app/pricing/']:
    await page.goto(ORIGIN+path,wait_until='networkidle')
    assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(width,path)
    if path=='/app/pricing/':assert await page.locator('.public-pricing-main video').count()==0
   assert not errors,errors
   print('PASS responsive pages',width,flush=True)
   await page.close()
  await browser.close()
if __name__=='__main__':asyncio.run(main())
