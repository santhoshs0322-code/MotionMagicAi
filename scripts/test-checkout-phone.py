"""Offline checkout popup checks. All payment requests are fixtures."""
import asyncio,importlib.util,json
from pathlib import Path
from urllib.parse import urlsplit
from playwright.async_api import async_playwright
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('fixtures',ROOT/'scripts/test-mini-locales.py');f=importlib.util.module_from_spec(spec);spec.loader.exec_module(f)
ORIGIN='http://127.0.0.1:8877'
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch(channel='chrome',headless=True)
  for width in [390,1440]:
   page=await browser.new_page(viewport={'width':width,'height':900});orders=[];errors=[];mode=['failure'];identity=[dict(f.USER)]
   page.on('pageerror',lambda e:errors.append(str(e)))
   async def route(r):
    path=urlsplit(r.request.url).path
    async def reply(data,status=200):await r.fulfill(content_type='application/json',body=json.dumps(data),status=status)
    if not r.request.url.startswith(ORIGIN):return await r.abort()
    if path=='/app/session/':return await reply(dict(ok=True,user=identity[0],csrf='fixture',google_client_id=''))
    if path=='/api/v1/wallet':return await reply(dict(ok=True,available_credits=300))
    if path=='/api/v1/capabilities':return await reply(dict(ok=True,cloud=[]))
    if path=='/api/v1/templates':return await reply(dict(ok=True,templates=[],banners=[]))
    if path=='/api/v1/jobs':return await reply(dict(ok=True,jobs=[]))
    if path=='/app/logout/':return await reply(dict(ok=True))
    if path=='/app/packs/':return await reply(dict(ok=True,enabled=True,test=False,packs=f.PACKS))
    if path=='/app/payments/':
     if r.request.method=='GET':return await reply(dict(ok=True,orders=[]))
     order=r.request.post_data_json;orders.append(order);assert set(order)=={'pack','phone','request_key'}
     assert r.request.headers['x-motion-account']==identity[0]['id']
     if mode[0]=='failure':return await reply(dict(ok=False,message='Please retry checkout.'),503)
     if mode[0]=='delay':
      await asyncio.sleep(1)
      try:return await reply(dict(ok=True,order=dict(checkout_url='/offline-checkout/')))
      except Exception:return
     return await reply(dict(ok=True,order=dict(checkout_url='/offline-checkout/')))
    if path=='/offline-checkout/':return await r.fulfill(content_type='text/html',body='<h1>Offline PayU checkout</h1>')
    await r.continue_()
   await page.route('**/*',route)
   await page.goto(ORIGIN,wait_until='networkidle');await page.locator('.balance:visible').click();await page.wait_for_selector('#packs button')
   assert not await page.locator('.phone-panel').is_visible()
   await page.locator('#packs button').first.click();await page.wait_for_selector('#checkout-phone-dialog[open]');assert not orders
   assert '2,500' in await page.locator('#checkout-phone-summary').text_content()
   await page.locator('#checkout-phone-continue').click();assert await page.locator('#checkout-phone').get_attribute('aria-invalid')=='true';assert not orders
   await page.locator('#checkout-phone-cancel').click();assert not await page.locator('#checkout-phone-dialog').is_visible()
   await page.locator('#packs button').nth(1).click();assert '5,000' in await page.locator('#checkout-phone-summary').text_content()
   await page.locator('#checkout-phone').fill('9876543210');await page.locator('#checkout-phone-continue').click();await page.wait_for_selector('#checkout-phone-error:not(:empty)')
   assert orders[-1]['pack']=='web-5000';assert await page.locator('#checkout-phone-continue').is_enabled()
   mode[0]='delay';await page.locator('#checkout-phone-continue').click();await page.wait_for_timeout(100);await page.locator('#checkout-phone-cancel').click();await page.wait_for_timeout(1100)
   assert page.url==ORIGIN+'/';assert orders[0]['request_key']==orders[1]['request_key']
   # An account change clears the number and cannot redirect the next account.
   mode[0]='delay';await page.locator('#packs button').first.click();await page.locator('#checkout-phone').fill('9876543210');await page.locator('#checkout-phone-continue').click();await page.wait_for_timeout(100)
   identity[0]={**f.USER,'id':'phone-user-b','name':'Second user'}
   await page.evaluate('document.getElementById("signout").click()');await page.wait_for_timeout(1200)
   assert not await page.locator('#checkout-phone-dialog').is_visible()
   assert await page.locator('#checkout-phone').input_value()==''
   await page.locator('.balance:visible').click();await page.wait_for_selector('#packs button')
   await page.locator('[data-explore-mini]').first.click();await page.locator('#mini-pack-grid button').nth(1).click();await page.wait_for_selector('#checkout-phone-dialog[open]')
   assert '200' in await page.locator('#checkout-phone-summary').text_content()
   await page.locator('#checkout-phone').fill('+919876543210');mode[0]='success'
   for theme in ['dark','light']:
    await page.evaluate('(t)=>document.documentElement.dataset.theme=t',theme)
    bounds=await page.locator('#checkout-phone-dialog').bounding_box();assert bounds['x']>=0 and bounds['x']+bounds['width']<=width+1
    output=ROOT/f'artifacts/checkout-phone-{width}-{theme}.png';await page.screenshot(path=str(output))
   await page.locator('#checkout-phone-continue').click();await page.wait_for_url('**/offline-checkout/')
   assert orders[-1]['pack']=='web-200' and orders[-1]['phone']=='+919876543210'
   assert not errors,errors
   print('PASS phone popup validation, retry key, cancellation, mini flow and checkout',width,flush=True)
   await page.close()
  await browser.close()
if __name__=='__main__':asyncio.run(main())
