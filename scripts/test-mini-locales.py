"""Offline browser checks; no Google, PayU, storage or generation calls are made."""
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

ROOT=Path(__file__).resolve().parents[1]
ORIGIN='http://127.0.0.1:8877'
USER={'id':'mini-browser-user','email':'mini@example.test','name':'Home','picture':''}
PACKS=[dict(id=f'web-{n}',title=name,credits=n,amount_paise=price,currency='INR',available=True,mini=n<2500)
       for n,name,price in [(2500,'Creator',149900),(5000,'Pro',279900),(10000,'Studio',549900),
                            (20000,'Ultimate',1099900),(80,'Image Mini',4900),(200,'Image Plus',9900)]]


async def main():
    async with async_playwright() as p:
        browser=await p.chromium.launch(channel='chrome',headless=True)
        for width in (390,1440):
            context=await browser.new_context(viewport={'width':width,'height':1000},locale='en-IN',reduced_motion='reduce')
            page=await context.new_page();errors=[];orders=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            async def intercept(route):
                request=route.request;path=urlsplit(request.url).path
                async def reply(data,status=200):await route.fulfill(content_type='application/json',body=json.dumps(data),status=status)
                if not request.url.startswith(ORIGIN):return await route.abort()
                if path=='/app/session/':return await reply(dict(ok=True,user=USER,csrf='offline-csrf',google_client_id='',nonce='offline'))
                if path=='/api/v1/wallet':return await reply(dict(ok=True,available_credits=300))
                if path=='/api/v1/capabilities':return await reply(dict(ok=True,cloud=[]))
                if path=='/api/v1/templates':return await reply(dict(ok=True,templates=[],banners=[]))
                if path=='/api/v1/jobs':return await reply(dict(ok=True,jobs=[],next=None))
                if path=='/app/packs/':return await reply(dict(ok=True,enabled=True,test=False,packs=PACKS,sandbox_pack=None))
                if path=='/app/payments/':
                    if request.method=='GET':return await reply(dict(ok=True,orders=[]))
                    order=request.post_data_json
                    assert set(order)=={'pack','phone','request_key'}
                    assert request.headers['x-motion-account']==USER['id']
                    orders.append(order)
                    return await reply(dict(ok=True,order=dict(id='offline-order',checkout_url='/offline-checkout/')),201)
                if path=='/offline-checkout/':return await route.fulfill(content_type='text/html',body='<h1>Offline checkout fixture</h1>')
                return await route.continue_()
            await page.route('**/*',intercept)
            await page.goto(ORIGIN+'/app/?page=credits',wait_until='networkidle')
            await page.wait_for_selector('#packs .pack-card')
            assert await page.locator('#packs .pack-card').count()==4
            assert not await page.locator('#mini-packs-dialog').is_visible()
            await page.locator('[data-explore-mini]').first.click()
            assert await page.locator('#mini-pack-grid .mini-pack-card').count()==2
            assert await page.locator('#mini-pack-grid strong').all_text_contents()==['80','200']
            assert '₹99' in await page.locator('#mini-pack-grid button').nth(1).text_content()
            await page.locator('#close-mini-packs').click()
            await page.locator('[data-page="create"]:visible').first.click()
            await page.locator('#prompt').fill('Home')
            if await page.locator('#page-settings').count():
                await page.locator('.mobile-account summary').click()
                await page.locator('#open-settings').click()
                settings='#page-settings'
            else:
                await page.locator('#studio .top-actions button[data-i18n="Settings"]').click()
                settings='#language-settings'
            await page.locator(settings+' .language-picker select').select_option('ta')
            await page.wait_for_function('()=>document.documentElement.lang==="ta"')
            assert await page.locator('#account-name').text_content()=='Home'
            assert await page.locator('#prompt').input_value()=='Home'
            assert await page.locator(settings).get_by_text('மொழி',exact=True).count()>0
            if settings=='#language-settings':await page.locator('#language-settings > button').click()
            await page.reload(wait_until='networkidle')
            assert await page.locator('html').get_attribute('lang')=='ta'
            await page.wait_for_selector('#packs .pack-card')
            await page.locator('[data-explore-mini]').first.click()
            await page.screenshot(path=str(ROOT/f'artifacts/login-intro-review/mini-packs-web-{width}.png'),full_page=True)
            assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth'), await page.evaluate('()=>[...document.querySelectorAll("body *")].filter(n=>n.getBoundingClientRect().right>innerWidth+1).map(n=>({tag:n.tagName,id:n.id,cls:n.className,right:n.getBoundingClientRect().right})).slice(0,16)')
            await page.locator('#mini-pack-grid button').nth(1).click()
            await page.locator('#mini-phone').fill('9876543210')
            await page.locator('#mini-pack-grid button').nth(1).click()
            await page.wait_for_url('**/offline-checkout/')
            assert len(orders)==1 and orders[0]['pack']=='web-200'
            assert not errors,errors
            print('PASS',width,'four main packs, hidden mini packs, 80/200 grants, server-priced checkout, Tamil persistence, unmodified prompt/account')
            await context.close()
        await browser.close()


if __name__=='__main__':asyncio.run(main())
