import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import {fileURLToPath} from 'node:url';
import {chromium} from 'playwright';
import {newGame} from '../src/game/engine.ts';

const root=fileURLToPath(new URL('../../../',import.meta.url));
const out=fileURLToPath(new URL('../test-results/',import.meta.url));
fs.mkdirSync(out,{recursive:true});
const server=http.createServer((req,res)=>{
  let file=path.resolve(root,'.'+decodeURIComponent(new URL(req.url,'http://localhost').pathname));
  if(!file.startsWith(root)){res.writeHead(403).end();return;}
  if(fs.existsSync(file)&&fs.statSync(file).isDirectory())file=path.join(file,'index.html');
  if(!fs.existsSync(file)){res.writeHead(404).end();return;}
  const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.png':'image/png','.ogg':'audio/ogg','.mp3':'audio/mpeg'};
  res.setHeader('Content-Type',types[path.extname(file)]||'application/octet-stream');
  fs.createReadStream(file).pipe(res);
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const base=process.env.TRIAL_TEST_URL||`http://127.0.0.1:${server.address().port}/play/cartrev-towers/`;
const browser=await chromium.launch({channel:'msedge',headless:true});
const key='cartrev-pocket-save-v1-switchback';
try{
  for(const [width,height] of [[1440,900],[390,844],[320,568],[915,412]]){
    const context=await browser.newContext({viewport:{width,height},hasTouch:width<1000});
    const page=await context.newPage(),errors=[],missing=[];
    page.on('pageerror',error=>errors.push(error.message));
    page.on('response',response=>{if(response.status()>=400)missing.push(response.url());});
    await page.route('**/js/site-analytics.js',route=>route.fulfill({contentType:'text/javascript',body:'window.__trialEvents=[];window.ForgedAnalytics={trackProductAction:x=>window.__trialEvents.push(x)}'}));
    await page.addInitScript(()=>{
      window.__music=[];
      window.Audio=new Proxy(window.Audio,{construct(Target,args){const audio=new Target(...args);window.__music.push(audio);return audio;}});
    });
    await page.goto(base);
    await page.getByRole('heading',{name:'Before the portals opened'}).waitFor();
    // Reading the intro never counts as starting the trial.
    assert.deepEqual(await page.evaluate(()=>window.__trialEvents),[]);
    for(let panel=0;panel<7;panel++){
      await page.waitForFunction(()=>[...document.querySelectorAll('.story-opening img')].every(img=>img.complete&&img.naturalWidth>0));
      const layout=await page.evaluate(()=>{
        const dialog=document.querySelector('.story-opening').getBoundingClientRect();
        const copy=document.querySelector('.story-copy').getBoundingClientRect();
        const footer=document.querySelector('.story-opening footer').getBoundingClientRect();
        const buttons=[...document.querySelectorAll('.story-opening button')].map(button=>button.getBoundingClientRect());
        return {fits:dialog.top>=0&&dialog.bottom<=innerHeight&&dialog.left>=0&&dialog.right<=innerWidth,
          copyFits:copy.bottom<=footer.top+1,
          buttonsFit:buttons.every(box=>box.left>=0&&box.right<=innerWidth&&box.top>=0&&box.bottom<=innerHeight)};
      });
      assert(layout.fits&&layout.copyFits&&layout.buttonsFit,`${width} panel ${panel}: ${JSON.stringify(layout)}`);
      if(panel===2)await page.screenshot({path:path.join(out,`story-${width}.png`)});
      if(panel<6){
        if(panel===0&&width===1440){
          await page.getByRole('button',{name:'Continue',exact:true}).focus();
          await page.keyboard.press('Enter');
        }else await page.getByRole('button',{name:'Continue',exact:true}).click();
        await page.waitForFunction(()=>window.__music.some(audio=>audio.src.endsWith('brothers-adventure-intro.ogg')&&!audio.paused&&audio.currentTime>0));
      }else await page.getByRole('button',{name:'Begin defense',exact:true}).click();
    }
    assert.equal(await page.locator('.story-opening').count(),0);
    // The existing battle view asks phone users to rotate; the story supports portrait.
    if(height>width)await page.setViewportSize({width:height,height:width});
    await page.waitForFunction(()=>window.__music.some(audio=>audio.src.endsWith('foundry-battle.ogg')&&!audio.paused&&audio.currentTime>0));
    assert.deepEqual(await page.evaluate(()=>window.__trialEvents),[]);
    await page.getByRole('button',{name:'Turn music and sound off',exact:true}).click();
    assert(await page.evaluate(()=>window.__music.every(audio=>audio.paused)));
    await page.reload();
    await page.getByRole('heading',{name:'Before the portals opened'}).waitFor();
    assert.equal(await page.getByRole('button',{name:'Enable music and sound',exact:true}).count(),1);
    await page.getByRole('button',{name:'Continue',exact:true}).click();
    assert(await page.evaluate(()=>window.__music.every(audio=>audio.paused)));
    await page.getByRole('button',{name:'Enable music and sound',exact:true}).click();
    await page.waitForFunction(()=>window.__music.some(audio=>audio.src.endsWith('brothers-adventure-intro.ogg')&&!audio.paused));
    // Keyboard focus cannot tab behind the story to start a battle.
    await page.getByRole('button',{name:'Continue',exact:true}).focus();
    for(let i=0;i<10;i++){
      await page.keyboard.press('Tab');
      assert(await page.evaluate(()=>!!document.activeElement.closest('.story-opening')));
    }
    await page.getByRole('button',{name:'Skip opening',exact:true}).click();
    await page.waitForFunction(()=>window.__music.some(audio=>audio.src.endsWith('foundry-battle.ogg')&&!audio.paused));
    // Coming back from the browser's page cache must also reopen the story.
    await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true})));
    await page.getByRole('heading',{name:'Before the portals opened'}).waitFor();
    assert.deepEqual(errors,[]);assert.deepEqual(missing,[]);
    await context.close();
    console.log(`PASS ${width}x${height}: all story panels and assets, real audio playback, mute, revisit, keyboard focus, analytics.`);
  }
  // The intro pauses a saved running battle without erasing its progress.
  const page=await browser.newPage();
  const saved={...newGame('switchback'),status:'running',wave:4,cash:777,health:17,paused:false};
  await page.route('**/js/site-analytics.js',route=>route.fulfill({body:''}));
  await page.addInitScript(({key,saved})=>{localStorage.setItem(key,JSON.stringify(saved));localStorage.setItem('cartrev-pocket-story-opening-v2','true');},{key,saved});
  await page.goto(base);
  await page.getByRole('heading',{name:'Before the portals opened'}).waitFor();
  await page.waitForTimeout(1200);
  const restored=await page.evaluate(key=>JSON.parse(localStorage.getItem(key)),key);
  assert.equal(restored.wave,4);assert.equal(restored.cash,777);assert.equal(restored.health,17);assert.equal(restored.paused,true);
  console.log('PASS existing saved battle preserved and paused during the opening, including previously viewed stories.');
}finally{
  await browser.close();
  await new Promise(resolve=>server.close(resolve));
}
