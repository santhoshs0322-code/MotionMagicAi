"""Offline browser integration check. Start a local TESTING Django server on port 8877.

All identities, quotes, job submission, S3 uploads and PayU orders are fixtures;
no payment or AI provider request is made. Requires playwright and Chrome/Chromium.
"""
import asyncio,json,re,os,shutil
from pathlib import Path
from playwright.async_api import async_playwright

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'artifacts/web-review';OUT.mkdir(parents=True,exist_ok=True);ORIGIN='http://127.0.0.1:8877'
USER={'id':'browser-user-a','email':'creator@example.test','name':'Anjali Sharma','picture':''}
OTHER={'id':'browser-user-b','email':'other@example.test','name':'Other Creator','picture':''}
RATES=[]
for size,price in [('720p',250),('1080p',450)]:
 for audio in [False,True]:
  RATES.append(dict(id=f'pv-{size}-{audio}',title='PixVerse V6',kind='video',max_units=15,
   config=dict(app_model_id='pixverse-v6',resolution=size,aspect_ratios=['9:16','16:9','1:1'],durations=[5,10,15],generated_audio=audio,input_modes=['text','image_and_text']),
   credit_prices={str(n):price*n//10+(40 if audio else 0) for n in [5,10,15]}))
RATES += [dict(id='qwen',title='Qwen Image',kind='image',max_units=1,config=dict(app_model_id='qwen-image',image_size='720p',aspect_ratios=['9:16','1:1','16:9'],input_modes=['text','image_and_text']),credit_prices={'1':20}),
 dict(id='story',title='Kling Story Reference',kind='video',max_units=15,config=dict(app_model_id='kling-o3-reference',resolution='1080p',reference_video=True,max_reference_images=4,workflow='new_scene',generated_audio=False,input_modes=['video_and_text'],durations=[5,10,15],aspect_ratios=['9:16','16:9']),credit_prices={'5':300,'10':600,'15':900}),
 dict(id='long-story',title='Long Story',kind='video',max_units=300,config=dict(app_model_id='long-story',workflow='long_story',resolution='1080p',reference_video=True,optional_reference_video=True,max_reference_images=2,generated_audio=True,input_modes=['text','video_and_text'],durations=list(range(60,301,30)),aspect_ratios=['9:16','16:9','1:1']),credit_prices={str(n):n*50 for n in range(60,301,30)})]
rows=json.loads((ROOT/'backend-django/template-assets/image_templates/catalog.json').read_text(encoding='utf-8'))[:14]
TEMPLATES=[dict(id=r['id'],title=r['title'],category=r['category'],prompt=r['prompt'],mode=r['mode'],requires_reference=True,model_id='qwen-image',resolution='720p',generated_audio=False,aspect_ratio='9:16',poster_url='/api/v1/templates/artwork/'+r['file'],video_url=None) for r in rows]
# Include a genuine landscape poster to verify uncropped mixed-orientation templates.
TEMPLATES[2]['poster_url']='/api/v1/templates/artwork/01_create_ai_videos_images.jpg'
PACKS=[dict(id=f'web-{c}',title=t+' Pack',credits=c,amount_paise=p,currency='INR') for c,t,p in [(2500,'Creator',149900),(5000,'Pro',279900),(10000,'Studio',549900),(20000,'Ultimate',1099900)]]
GOOGLE="""window.google={accounts:{id:{initialize(o){window.testGoogleOptions=o},renderButton(target){let b=document.createElement('button');b.textContent='Continue with Google';b.onclick=()=>window.testGoogleOptions.callback({credential:'offline-google-test-token'});target.append(b)},disableAutoSelect(){}}}};"""

async def run():
 async with async_playwright() as p:
  chrome=os.environ.get('MOTION_AI_WEB_TEST_BROWSER') or shutil.which('google-chrome') or (r'C:\Program Files\Google\Chrome\Application\chrome.exe' if Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe').is_file() else None)
  browser=await p.chromium.launch(executable_path=chrome,headless=True,args=['--disable-background-networking'])
  context=await browser.new_context(viewport={'width':1440,'height':1000},device_scale_factor=1)
  banner_ready=asyncio.Event()
  current={'user':USER,'created':False,'timeout':True,'hold':False,'job':'queued','payu_test':True};submissions=[];quotes=[];orders=[];errors=[]
  page=await context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
  async def reply(route,data,status=200):await route.fulfill(status=status,content_type='application/json',body=json.dumps(data))
  async def intercept(route):
   request=route.request;path=request.url.removeprefix(ORIGIN).split('?')[0]
   if 'accounts.google.com/gsi/client' in request.url:return await route.fulfill(content_type='text/javascript',body=GOOGLE)
   if '.amazonaws.com' in request.url:
    if request.method=='OPTIONS':return await route.fulfill(status=204,headers={'Access-Control-Allow-Origin':ORIGIN,'Access-Control-Allow-Methods':'POST,GET,HEAD','Access-Control-Allow-Headers':'content-type'})
    if current['hold']:await asyncio.sleep(2)
    try:return await route.fulfill(status=204,headers={'Access-Control-Allow-Origin':ORIGIN})
    except Exception:return
   if not request.url.startswith(ORIGIN):return await route.abort()
   if path=='/banner-delayed.jpg':
    await banner_ready.wait()
    return await route.fulfill(content_type='image/jpeg',body=(ROOT/'backend-django/template-assets/image_templates/03_luxury_car.jpg').read_bytes())
   if path.startswith('/api/v1/templates/artwork/'):return await route.continue_()
   if path=='/app/session/':return await reply(route,dict(ok=True,user=current['user'],csrf='offline-csrf',google_client_id='google-client',nonce='offline-nonce',welcome_credits=300))
   if path=='/app/login/':
    assert request.post_data_json['credential']=='offline-google-test-token'
    if current.get('deleted'):
     if current.get('recovery_expired'):return await reply(route,dict(ok=False,code='account_deleted',message='Your recovery period ended. Use a different Google account or contact support.'),403)
     return await reply(route,dict(ok=False,code='account_restore_required',message='Restore this account to continue.',restore_token='offline-restore-challenge-token',late_restore_allowed=False),409)
    current['user']=USER
    return await reply(route,dict(ok=True,user=USER,csrf='after-login-csrf'))
   if path=='/api/v1/account/delete':
    assert request.post_data_json=={'confirm':'DELETE'};current['deleted']=True;current['user']=None
    return await reply(route,dict(ok=True))
   if path=='/app/account/restore/':
    assert request.post_data_json=={'restore_token':'offline-restore-challenge-token','confirm':True}
    current['deleted']=False;current['user']=USER
    return await reply(route,dict(ok=True,user=USER,csrf='after-restore-csrf'))
   if path=='/app/logout/':current['user']=OTHER;return await reply(route,dict(ok=True))
   if path=='/api/v1/wallet':return await reply(route,dict(ok=True,available_credits=10000 if current['user']==USER else 420))
   if path=='/api/v1/capabilities':return await reply(route,dict(ok=True,cloud=RATES))
   if path=='/api/v1/templates':return await reply(route,dict(ok=True,templates=[] if current.get('empty_catalog') else TEMPLATES,banners=[dict(id='owner-banner',title='Owner uploaded banner',image_url='/api/v1/templates/artwork/02_royal_queen.jpg',destination='create_image',display_seconds=3),dict(id='delayed-banner',title='Delayed banner',image_url='/banner-delayed.jpg',destination='create_image',display_seconds=3)] if current.get('empty_catalog') else []))
   if path=='/api/v1/quotes':
    body=request.post_data_json;quotes.append(body)
    return await reply(route,dict(ok=True,id='quote-owned-123',title='PixVerse V6',maximum_credits=450,available_credits=10000))
   if path=='/api/v1/assets' and request.method=='POST':
    return await reply(route,dict(ok=True,asset={'id':'asset-owned-123'},upload={'url':'https://web-review.s3.amazonaws.com/','fields':{'key':'accounts/browser-user-a/image/uploaded/fixture','Content-Type':'image/jpeg'}}))
   if path=='/api/v1/assets/asset-owned-123':return await reply(route,dict(ok=True,asset={'id':'asset-owned-123','ready':True}))
   if path=='/api/v1/jobs' and request.method=='POST':
    submissions.append((request.headers['idempotency-key'],request.post_data_json));current['created']=True
    if current['timeout']:current['timeout']=False;return await route.abort('connectionfailed')
    return await reply(route,dict(ok=True,id='new-owned-job',title='Cinematic portrait',kind='video',state='queued',created_at='2026-11-12T12:00:00Z'))
   if path=='/api/v1/jobs':
    jobs=[]
    if current['user']==OTHER:jobs=[dict(id='other-job',title='Other account creation',kind='image',state='succeeded',output_asset_id='other-output',created_at='2026-11-12T13:00:00Z')]
    elif current['created']:jobs=[dict(id='new-owned-job',title='Cinematic portrait',kind='video',state=current['job'],created_at='2026-11-12T12:00:00Z',output_asset_id='my-output' if current['job']=='succeeded' else None)]
    return await reply(route,dict(ok=True,results=jobs,next=None,tracked_supported=True))
   if path=='/api/v1/assets/my-output':return await reply(route,dict(ok=True,url=ORIGIN+'/test-result.mp4'))
   if path=='/app/packs/':return await reply(route,dict(ok=True,enabled=current.get('checkout_enabled',True),test=current['payu_test'],packs=PACKS,sandbox_pack={'id':'web-sandbox-test','title':'PayU sandbox test','credits':1,'amount_paise':100,'currency':'INR'}))
   if path=='/app/payments/' and request.method=='GET':
    if current.get('history_error'):return await reply(route,dict(ok=False,message='History temporarily unavailable.'),503)
    return await reply(route,dict(ok=True,orders=[]))
   if path=='/app/payments/' and request.method=='POST':
    orders.append(request.post_data_json)
    return await reply(route,dict(ok=True,order={'id':'payment-id','state':'pending','checkout_url':'/app/payments/11111111-1111-1111-1111-111111111111/checkout/'}))
   if path.endswith('/checkout/'):
    return await route.fulfill(content_type='text/html',body='<html><h1>MotionMagic AI ? PayU checkout</h1><form action="https://test.payu.in/_payment" method="post"><button>Continue to PayU</button></form></html>')
   return await route.continue_()
  await context.route('**/*',intercept)
  await page.goto(ORIGIN+'/app/');await page.wait_for_selector('#studio:not(.hidden)');await page.wait_for_selector('#home-templates img');await page.wait_for_timeout(500)
  assert await page.locator('.creation-card img').count()==4
  assert await page.locator('#home-templates').evaluate("n=>getComputedStyle(n).gridAutoFlow==='row' && n.scrollWidth<=n.clientWidth"),'Desktop templates must fit a full-width grid'
  for nav in ['home','templates','projects']:
   assert await page.locator('.sidebar [data-page='+nav+'] svg use').get_attribute('href')=='#icon-'+nav
  assert await page.locator('.home-recent-panel,#home-recent').count()==0
  assert await page.evaluate("() => {const nav=document.querySelector('.sidebar').getBoundingClientRect(),balance=document.querySelector('#balance').getBoundingClientRect();return Math.abs((nav.top+nav.bottom)/2-(balance.top+balance.bottom)/2)<8}"),'Desktop navigation and credits must share one header row'
  assert await page.locator('.home-story-callout').evaluate("n=>Math.abs(n.getBoundingClientRect().width-document.querySelector('.home-creation-grid').getBoundingClientRect().width)<2"),'Long Story must span the creation grid'
  await page.locator('.creation-card').first.scroll_into_view_if_needed()
  await page.wait_for_function('() => [...document.querySelectorAll(".creation-card img")].every(image => image.complete && image.naturalWidth > 0)')
  # Original artwork is uncropped; labels overlay safely without changing image composition.
  assert await page.locator('#page-home .home-creation-card img').evaluate_all('(images) => images.every(i => getComputedStyle(i).objectFit === "contain" && Math.abs(i.width / i.height - 1.5) < .02)')
  await page.wait_for_function("document.getElementById('home-banner-video').readyState>=2")
  assert await page.locator('#home-banner-video').evaluate('(v)=>getComputedStyle(v).objectFit==="contain" && v.muted && v.loop')
  await page.locator('#home-templates img').nth(0).evaluate('(n)=>n.decode()')
  await page.locator('#home-templates img').nth(2).evaluate('(n)=>n.decode()')
  for index in [0,2]:
   assert await page.locator('#home-templates img').nth(index).evaluate('(n)=>Math.abs(n.getBoundingClientRect().width/n.getBoundingClientRect().height-n.naturalWidth/n.naturalHeight)<.02'),'Template orientation must remain natural'
  await page.evaluate("window.originalTemplateCard=document.querySelector('#home-templates .template-card')")
  assert not await page.locator('#delete-account').is_visible()
  assert await page.locator('#mobile-delete-account').count()==0
  await page.locator('#home-templates .template-card').nth(2).click()
  await page.wait_for_selector('#preview-dialog[open]')
  assert await page.locator('#preview-dialog').evaluate('(n)=>Math.abs(n.getBoundingClientRect().width-innerWidth)<2&&Math.abs(n.getBoundingClientRect().height-innerHeight)<2')
  assert await page.locator('#preview-media img').evaluate('(n)=>getComputedStyle(n).objectFit==="contain"')
  await page.click('#close-preview')
  await page.locator('.sidebar [data-page=templates]').click()
  for index in [0,2]:
   await page.locator('#templates img').nth(index).evaluate('(n)=>n.decode()')
   assert await page.locator('#templates img').nth(index).evaluate('(n)=>Math.abs(n.width/n.height-n.naturalWidth/n.naturalHeight)<.02')
  await page.locator('.sidebar [data-page=home]').click()
  selected_category=TEMPLATES[0]['category']
  await page.get_by_role('button',name=selected_category,exact=True).click()
  expected=min(10,sum(t['category']==selected_category for t in TEMPLATES))
  assert await page.locator('#home-templates .template-card').count()==expected
  await page.locator('#home-category-filters').get_by_role('button',name='All',exact=True).click()
  assert await page.locator('#home-templates .template-card').count()==min(10,len(TEMPLATES))
  assert await page.evaluate("window.originalTemplateCard===document.querySelector('#home-templates .template-card')"),'Filtering must reuse decoded template cards'
  assert await page.locator('#balance .credit-bolt use').get_attribute('href')=='#icon-bolt'
  await page.evaluate('() => scrollTo(0,0)')
  await page.locator('.home-studio-hero > img, .home-creation-card > img').evaluate_all('(images) => Promise.all(images.map(i => i.decode()))')
  await page.evaluate('() => scrollTo(0,0)')
  await page.wait_for_timeout(150)
  await page.screenshot(path=str(OUT/'web-home-desktop-dark.png'),full_page=True)
  current['empty_catalog']=True
  await page.reload();await page.wait_for_selector('#home-featured:not(.hidden)')
  assert await page.locator('.home-template-panel').is_visible()
  assert await page.locator('#home-templates').evaluate("n=>n.classList.contains('empty-catalogue')")
  assert await page.locator('.home-recent-panel,#home-recent').count()==0
  assert await page.locator('.home-library-actions [data-page=projects]').is_visible()
  assert await page.locator('#home-featured').evaluate("n=>n.getBoundingClientRect().width>500&&n.getBoundingClientRect().right<=innerWidth")
  await page.wait_for_selector('#home-featured .banner-frame.is-visible')
  await page.evaluate("() => {window.bannerCard=document.querySelector('#home-featured button');window.bannerHeight=window.bannerCard.getBoundingClientRect().height;window.galleryTop=document.querySelector('.home-gallery-row').getBoundingClientRect().top+scrollY}")
  assert await page.evaluate("() => document.querySelector('#home-featured').compareDocumentPosition(document.querySelector('.home-gallery-row')) & Node.DOCUMENT_POSITION_FOLLOWING"),'Banner must be above the galleries'
  await page.clock.install();await page.clock.fast_forward(3500)
  assert await page.locator('#home-featured button').get_attribute('aria-label')=='Owner uploaded banner','Slow next frame must leave the current artwork visible'
  assert await page.locator('#home-featured .is-visible').evaluate('(n)=>n.complete&&n.naturalWidth>0')
  banner_ready.set()
  await page.wait_for_function("() => document.querySelector('#home-featured button').getAttribute('aria-label')==='Delayed banner'")
  assert await page.evaluate("() => window.bannerCard===document.querySelector('#home-featured button')&&Math.abs(window.bannerCard.getBoundingClientRect().height-window.bannerHeight)<1&&Math.abs(document.querySelector('.home-gallery-row').getBoundingClientRect().top+scrollY-window.galleryTop)<1"),'Banner rotation must preserve DOM, height and gallery position'
  await page.locator('.sidebar [data-page="templates"]').click()
  await page.get_by_role('button',name='Refresh templates',exact=True).click()
  current['empty_catalog']=False
  await page.get_by_role('button',name='Refresh templates',exact=True).click()
  await page.wait_for_selector('#templates .template-card')
  await page.locator('.sidebar [data-page="home"]').click()
  for mode,title in [('image','Create Image'),('text','Text to Video'),('story','Continue Story')]:
   await page.click(f'.creation-card[data-open-mode="{mode}"]')
   assert await page.locator('#create-title').inner_text()==title
   assert await page.locator('#create-cover').get_attribute('src')==await page.locator('#create-cover').get_attribute('data-'+mode)
   await page.click('.sidebar [data-page="home"]')
  await page.click('[data-open-mode="photo"]');await page.set_input_files('#photos',str(ROOT/'backend-django/template-assets/image_templates/02_royal_queen.jpg'))
  await page.fill('#prompt','Cinematic portrait with a slow camera move and warm light.');await page.select_option('#quality','1080p');await page.select_option('#duration','10')
  assert await page.locator('#estimate').inner_text()=='450 credits'
  # The full-screen editor uses the same textarea and retains text and cursor.
  prompt=page.locator('#prompt');original_prompt=await prompt.input_value()
  await prompt.evaluate('(node) => node.setSelectionRange(8,8)')
  await page.click('#expand-prompt');await page.wait_for_selector('#prompt-editor[open]')
  assert await prompt.evaluate('(node) => node.selectionStart')==8
  await page.keyboard.insert_text('beautiful ')
  await page.click('#prompt-done');await page.wait_for_selector('#prompt-slot #prompt')
  assert await prompt.input_value()==original_prompt[:8]+'beautiful '+original_prompt[8:]
  assert await prompt.evaluate('(node) => node.selectionStart')==18
  await prompt.fill(original_prompt)

  await page.screenshot(path=str(OUT/'web-create-desktop.png'),full_page=True)
  await page.click('#create');await page.wait_for_selector('#quote-dialog[open]')
  assert await page.locator('#quote-heading').inner_text()=='Ready to create your video?'
  assert '1080P' in await page.locator('#quote-details').inner_text()
  await page.screenshot(path=str(OUT/'web-review-creation.png'))
  await page.set_viewport_size({'width':390,'height':844});await page.evaluate("window.MotionWebTheme.set('light')")
  await page.screenshot(path=str(OUT/'web-review-creation-mobile.png'))
  assert await page.locator('#quote-dialog').evaluate('(n)=>n.getBoundingClientRect().right<=innerWidth&&n.getBoundingClientRect().bottom<=innerHeight')
  await page.set_viewport_size({'width':1440,'height':1000});await page.evaluate("window.MotionWebTheme.set('dark')")
  await page.click('#quote-confirm')
  await page.wait_for_selector('#recover-create:not(.hidden)');assert len(submissions)==1
  assert not await page.locator('#generation-started-dialog').is_visible(),'A network timeout is not proof of acceptance'
  await page.click('#recover-create');await page.wait_for_function('() => document.querySelector("#recover-create").classList.contains("hidden")')
  assert len(submissions)==2 and submissions[0]==submissions[1],'Submission recovery must reuse its exact quote/assets/key'
  await page.wait_for_selector('#generation-started-dialog[open]')
  assert await page.locator('#generation-started-title').inner_text()=='Your video is generating'
  await page.screenshot(path=str(OUT/'web-generation-started.png'))
  await page.set_viewport_size({'width':390,'height':844});await page.evaluate("window.MotionWebTheme.set('light')")
  await page.screenshot(path=str(OUT/'web-generation-started-mobile.png'))
  assert await page.locator('#generation-view-project').evaluate('(n)=>n.getBoundingClientRect().bottom<=innerHeight')
  await page.set_viewport_size({'width':1440,'height':1000});await page.evaluate("window.MotionWebTheme.set('dark')")
  await page.click('#generation-keep-creating')
  assert await page.locator('#page-create').is_visible()
  assert quotes[0]['service']=='pv-1080p-False' and quotes[0]['duration']==10
  # A cancelled upload must immediately allow a fresh request.
  current['hold']=True;await page.click('#create');await page.click('#quote-confirm');await page.wait_for_selector('#generation-progress:not(.hidden)');await page.click('#cancel-upload')
  await page.wait_for_function('() => !document.querySelector("#create").disabled');current['hold']=False;await page.wait_for_timeout(2200)
  assert len(submissions)==2,'Cancelling before queue submission must not create a job'
  await page.click('#create');await page.click('#quote-confirm');await page.wait_for_function('() => !document.querySelector("#create").disabled');assert len(submissions)==3
  await page.wait_for_selector('#generation-started-dialog[open]');await page.click('#generation-view-project')
  await page.wait_for_selector('#projects progress')
  assert 'Waiting to start' in await page.locator('#projects').inner_text()
  current['job']='running';await page.click('#refresh-projects');await page.wait_for_function("() => document.querySelector('#projects').textContent.includes('Generating video')")
  current['job']='succeeded';await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))");await page.wait_for_selector('#projects a')
  await page.wait_for_selector('.generation-ready-notice')
  assert 'Your video is ready' in await page.locator('.generation-ready-notice').inner_text()
  await page.click('#refresh-projects');assert await page.locator('.generation-ready-notice').count()==1,'Completion must notify once, including manual refresh'
  await page.click('.generation-ready-notice button:has-text("View result")');await page.wait_for_selector('#preview-dialog[open]')
  assert await page.locator('.generation-ready-notice').count()==0
  await page.click('#close-preview')
  assert '/app/media/my-output/' in await page.locator('#projects a').get_attribute('href')
  assert await page.locator('#projects .project-card').first.evaluate('(n)=>n.getBoundingClientRect().width<=181'), 'Desktop project cards should stay compact'
  assert await page.locator('#projects .project-art').first.evaluate('(n)=>n.getBoundingClientRect().height<=111')
  await page.screenshot(path=str(OUT/'web-projects-desktop.png'),full_page=True)
  await page.click('.sidebar [data-page="create"]');await page.click('[data-mode="image"]')
  await page.fill('#prompt','A luminous landscape in violet light.');await page.click('#create');await page.wait_for_selector('#quote-dialog[open]')
  assert await page.locator('#quote-heading').inner_text()=='Ready to create your image?'
  assert await page.locator('#quote-confirm').inner_text()=='Create image'
  assert 'Duration' not in await page.locator('#quote-details').inner_text()
  await page.click('#quote-cancel');assert await page.locator('#prompt').input_value()=='A luminous landscape in violet light.'
  await page.click('.sidebar [data-page="create"]');await page.click('[data-mode="long"]');await page.select_option('#duration','150');assert await page.locator('#estimate').inner_text()=='7500 credits'
  assert await page.locator('#sound').is_checked() and await page.locator('#sound').is_disabled()
  await page.screenshot(path=str(OUT/'web-long-story-desktop.png'),full_page=True)
  await page.fill('#prompt','Two explorers discover a city. They speak English.');await page.click('#create');await page.wait_for_selector('#quote-dialog[open]')
  assert 'Generate audio' in await page.locator('#quote-details').inner_text()
  assert not await page.locator('#quote-warning').is_visible(),'Long Story generates new audio; it does not only keep reference sound'
  await page.click('#quote-cancel')
  await page.click('#balance');await page.wait_for_selector('.pack-card');assert '1,499' in await page.locator('.pack-card').first.inner_text()
  current['history_error']=True;await page.click('#refresh-packs')
  await page.wait_for_function('() => document.querySelector("#orders-error").textContent.includes("History temporarily unavailable")')
  assert await page.locator('#packs .pack-card').count()==4,'History failure must not hide prices'
  current['history_error']=False;await page.click('#refresh-packs')
  await page.wait_for_function('() => document.querySelector("#orders-error").textContent === ""')
  await page.screenshot(path=str(OUT/'web-credits-desktop.png'),full_page=True)
  current['checkout_enabled']=False
  await page.click('#refresh-packs')
  await page.wait_for_function('() => document.querySelector("#payment-mode").textContent.includes("temporarily unavailable")')
  assert await page.locator('#packs .pack-card').count()==4
  assert await page.locator('#packs .pack-price').count()==4
  assert await page.locator('#packs button:disabled').count()==4
  assert not await page.locator('.phone-panel').is_visible()
  current['checkout_enabled']=True
  await page.click('#refresh-packs')
  await page.wait_for_function('() => !document.querySelector("#packs button").disabled')

  await page.click('.sidebar [data-page="create"]');await page.fill('#prompt','This private draft must not leak to another Google account.')
  await page.locator('.mobile-account summary').click();await page.click('#mobile-signout');await page.wait_for_function('() => document.querySelector("#credit-count").textContent==="420"')
  await page.click('.sidebar [data-page="create"]');assert await page.input_value('#prompt')=='';assert await page.locator('#media-previews').inner_text()==''
  # Desktop and narrow mobile layouts use the same flows and preserve light-mode readability.
  await page.set_viewport_size({'width':390,'height':844});await page.click('.mobile-nav [data-page="home"]');await page.click('#theme');await page.wait_for_timeout(200)
  assert await page.locator('meta[name="theme-color"]').get_attribute('content')=='#f8f6ff'
  assert await page.evaluate('() => document.documentElement.scrollWidth<=innerWidth'), await page.evaluate('() => [...document.querySelectorAll("body *")].filter(n=>{const r=n.getBoundingClientRect();return r.width>0&&r.right>innerWidth+1}).slice(0,15).map(n=>({tag:n.tagName,id:n.id,cls:n.className,right:n.getBoundingClientRect().right,width:n.getBoundingClientRect().width}))')
  await page.screenshot(path=str(OUT/'web-home-mobile-light.png'),full_page=True)
  original_balance=await page.locator('#credit-count').inner_text()
  await page.locator('#credit-count').evaluate('(n) => n.textContent="1,234,567,890"')
  for width in [320,360,768,1024]:
   await page.set_viewport_size({'width':width,'height':900})
   assert await page.evaluate('() => document.documentElement.scrollWidth<=innerWidth'), f'Home overflow at {width}px with long balance'
   if width<=960:
    logo=page.locator('.studio-shell-header .mobile-brand img');assert await logo.is_visible(),f'Mobile logo hidden at {width}px'
    assert await logo.evaluate('(n)=>n.getBoundingClientRect().width>=32'),f'Mobile logo too small at {width}px'
    for nav in ['home','templates','projects']:
     assert await page.locator('.mobile-nav [data-page='+nav+'] svg use').get_attribute('href')=='#icon-'+nav
  await page.locator('#credit-count').evaluate('(n, value) => n.textContent=value',original_balance)
  await page.set_viewport_size({'width':390,'height':844})

  await page.click('.mobile-nav [data-page="create"]');await page.click('[data-mode="long"]');await page.select_option('#duration','210');assert await page.locator('#estimate').inner_text()=='10500 credits'
  await page.screenshot(path=str(OUT/'web-create-mobile-light.png'),full_page=True)
  await page.click('#expand-prompt');await page.wait_for_selector('#prompt-editor[open]')
  await page.fill('#prompt','A long story. '*60)
  assert await page.locator('#prompt').input_value()=='A long story. '*60
  assert await page.evaluate('() => document.documentElement.scrollWidth<=innerWidth')
  await page.screenshot(path=str(OUT/'web-prompt-mobile-fullscreen.png'))
  await page.keyboard.press('Escape');await page.wait_for_selector('#prompt-slot #prompt')
  assert await page.locator('#prompt').input_value()=='A long story. '*60

  await page.click('.mobile-nav [data-page="credits"]');await page.wait_for_selector('.pack-card');await page.locator('.pack-card button').first.click();await page.fill('#checkout-phone','9876543210');await page.click('#checkout-phone-continue');await page.wait_for_url('**/checkout/')
  assert orders[-1]['pack']=='web-2500' and set(orders[-1])=={'pack','phone','request_key'}
  # A fresh browser gets the real Google-button integration, not an unlocked studio.
  current['user']=None;await page.goto(ORIGIN+'/app/pricing/')
  assert await page.locator('html').get_attribute('data-theme')=='light','Pricing must retain the selected theme'
  assert await page.locator('.public-pack-grid .pack-card').count()==4
  assert await page.evaluate('() => document.documentElement.scrollWidth<=innerWidth')
  await page.screenshot(path=str(OUT/'web-pricing-mobile.png'),full_page=True)
  await page.set_viewport_size({'width':1440,'height':1000})
  await page.screenshot(path=str(OUT/'web-pricing-desktop.png'),full_page=True)
  await page.set_viewport_size({'width':390,'height':844})
  await page.click('.public-header .public-signin');await page.wait_for_selector('#login:not(.hidden)');await page.wait_for_selector('#google-button button')
  assert await page.locator('#public-header').is_visible()
  assert await page.locator('.site-footer').is_visible()
  assert await page.evaluate('() => document.documentElement.scrollWidth<=innerWidth')
  await page.screenshot(path=str(OUT/'web-login-mobile.png'),full_page=True)
  await page.set_viewport_size({'width':1440,'height':1000})
  await page.screenshot(path=str(OUT/'web-login-desktop.png'),full_page=True)
  await page.click('#google-button button');await page.wait_for_selector('#studio:not(.hidden)')
  await page.wait_for_selector('#page-credits:not(.hidden)')
  assert not await page.locator('#public-header').is_visible()
  # Normal login has no testing surveys; sandbox checkout is explicit and test-only.
  assert await page.locator('#feedback-dialog,#visitor-welcome,#trial-credit-info').count()==0
  await page.wait_for_selector('#sandbox-checkout:not(.hidden)')
  await page.screenshot(path=str(OUT/'web-sandbox-payment.png'),full_page=True)
  await page.click('#sandbox-pay');await page.fill('#checkout-phone','9876543210');await page.click('#checkout-phone-continue');await page.wait_for_url('**/checkout/')
  assert orders[-1]['pack']=='web-sandbox-test'
  current['payu_test']=False;await page.goto(ORIGIN+'/app/?page=credits');await page.wait_for_selector('#packs .pack-card')
  assert not await page.locator('#sandbox-checkout').is_visible(),'Sandbox actions must never be offered in live mode'
  # Account deletion is explicit; a returning deleted identity must choose Restore.
  await page.set_viewport_size({'width':390,'height':844})
  await page.goto(ORIGIN+'/app/');await page.wait_for_selector('#studio:not(.hidden)')
  await page.locator('.mobile-account summary').click();await page.click('#open-settings')
  await page.wait_for_selector('#page-settings:not(.hidden)')
  assert await page.locator('#settings-email').inner_text()==USER['email']
  await page.click('#delete-account')
  await page.wait_for_selector('#delete-account-dialog[open]')
  assert await page.locator('#confirm-delete-account').is_disabled()
  await page.fill('#delete-account-confirmation','DELETE');await page.click('#keep-account')
  assert not current.get('deleted')
  await page.click('#delete-account');await page.fill('#delete-account-confirmation','DELETE')
  await page.click('#confirm-delete-account');await page.wait_for_selector('#login:not(.hidden)')
  assert await page.locator('#projects').inner_text()==''
  await page.locator('#google-button button').click();await page.wait_for_selector('#restore-account-dialog[open]')
  assert not await page.locator('#studio').is_visible()
  await page.click('#cancel-restore-account');assert current['deleted']
  await page.locator('#google-button button').click();await page.click('#confirm-restore-account')
  await page.wait_for_selector('#studio:not(.hidden)');assert not current['deleted']
  assert await page.locator('#credit-count').inner_text()=='10,000'
  current.update(deleted=True,recovery_expired=True,user=None)
  await page.goto(ORIGIN+'/app/');await page.wait_for_selector('#google-button button')
  await page.locator('#google-button button').click();await page.wait_for_selector('#deleted-account-support:not(.hidden)')
  assert not await page.locator('#studio').is_visible()
  assert not await page.locator('#restore-account-dialog').is_visible()
  assert not errors,errors
  print('PASS: desktop/mobile, themes, server-rate choices, half-minute stories, quote/upload/submit/recovery, cancel/retry, projects, separate PayU prices, account-switch isolation, Google callback, regular login, no trial cap or surveys, sandbox payment and live-mode isolation, explicit deletion, restore/cancel and expired-account support.')
  await browser.close()
if __name__ == '__main__':
 asyncio.run(run())
