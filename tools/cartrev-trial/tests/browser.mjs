import assert from 'node:assert/strict';import fs from 'node:fs';import path from 'node:path';import http from 'node:http';import {fileURLToPath} from 'node:url';import {chromium} from 'playwright';
import {newGame,buildTower} from '../src/game/engine.ts';
const root=fileURLToPath(new URL('../../../',import.meta.url)),out=fileURLToPath(new URL('../test-results/',import.meta.url));fs.mkdirSync(out,{recursive:true});const map=JSON.parse(fs.readFileSync(path.join(root,'play/cartrev-towers/content/pocket-catalog.json'))).maps[0];
const server=http.createServer((req,res)=>{const url=new URL(req.url,'http://localhost');let f=path.resolve(root,'.'+decodeURIComponent(url.pathname));if(!f.startsWith(path.resolve(root)+path.sep)){res.writeHead(403);res.end();return;}if(fs.existsSync(f)&&fs.statSync(f).isDirectory())f=path.join(f,'index.html');if(!fs.existsSync(f)){res.writeHead(404);res.end();return;}const types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.png':'image/png','.ogg':'audio/ogg','.mp3':'audio/mpeg','.wav':'audio/wav'};res.setHeader('Content-Type',types[path.extname(f)]||'application/octet-stream');fs.createReadStream(f).pipe(res);});await new Promise(r=>server.listen(0,'127.0.0.1',r));const base=process.env.TRIAL_TEST_URL||`http://127.0.0.1:${server.address().port}/play/cartrev-towers/`;const browser=await chromium.launch({channel:'msedge',headless:true});const key='cartrev-pocket-save-v1-switchback',checks=[];
try{for(const mobile of [false,true]){const context=await browser.newContext({viewport:mobile?{width:915,height:412}:{width:1920,height:1080},hasTouch:mobile,isMobile:mobile});const page=await context.newPage(),errors=[],missing=[];page.on('pageerror',e=>errors.push(e.message));page.on('response',r=>{if(r.status()>=400)missing.push(r.url());});await page.route('**/js/site-analytics.js',r=>r.fulfill({contentType:'text/javascript',body:"window.__trialEvents=[];window.ForgedAnalytics={trackProductAction:x=>window.__trialEvents.push(x)}"}));
await page.goto(base);await page.getByRole('button',{name:'Skip opening',exact:true}).click();await page.locator('canvas[data-artwork=loaded][data-enemy-artwork=loaded]').waitFor();
const field=page.locator('canvas.battlefield');async function at(x,y){const b=await field.boundingBox();return {x:b.x+x/(map.width||960)*b.width,y:b.y+y/map.height*b.height};}async function click(x,y){const p=await at(x,y);if(mobile)await page.touchscreen.tap(p.x,p.y);else await page.mouse.click(p.x,p.y);}async function saved(){return page.evaluate(key=>JSON.parse(localStorage.getItem(key)),key);}async function waitTowers(n){await page.waitForFunction(({key,n})=>JSON.parse(localStorage.getItem(key)||'null')?.towers.length===n,{key,n});}
assert.equal(await page.locator('.tower-tray button').count(),6);await page.getByRole('button',{name:/Bolt.*75 coins/}).click();await click(296,59);await page.waitForTimeout(200);assert.equal((await saved()).towers.length,0);assert.equal((await saved()).cash,220);assert(await page.locator('.message').innerText());
if(!mobile){const p=await at(305,160);await page.mouse.move(p.x,p.y);await page.waitForFunction(()=>document.querySelector('canvas').dataset.placementAllowed==='true');await page.screenshot({path:path.join(out,'desktop-placement-preview.png')});await page.mouse.click(p.x,p.y,{button:'right'});assert.equal(await page.locator('.tower-tray button[aria-pressed=true]').count(),0);await page.getByRole('button',{name:/Bolt.*75 coins/}).click();await page.keyboard.press('Escape');assert.equal(await page.locator('.tower-tray button[aria-pressed=true]').count(),0);await page.getByRole('button',{name:/Bolt.*75 coins/}).click();}
await click(305,160);await waitTowers(1);assert.deepEqual([(await saved()).towers[0].x,(await saved()).towers[0].y],[305,160]);await click(305,160);await page.getByRole('button',{name:'Upgrade 60',exact:true}).click();await page.waitForFunction(key=>JSON.parse(localStorage.getItem(key)).towers[0].level===2,key);await page.reload();await page.getByRole('button',{name:'Skip opening',exact:true}).click();await field.waitFor();assert.equal((await saved()).towers[0].level,2);await click(305,160);await page.getByRole('button',{name:'Sell',exact:true}).click();await waitTowers(0);
await page.getByRole('button',{name:/Bolt.*75 coins/}).click();await click(260,330);await waitTowers(1);await page.getByRole('button',{name:/Start wave 1\./}).click();await page.waitForFunction(key=>JSON.parse(localStorage.getItem(key)).wave===1,key);assert.deepEqual(await page.evaluate(()=>window.__trialEvents),['cartrev-towers:browser-trial-started']);await page.waitForTimeout(1500);await page.getByRole('button',{name:'Pause',exact:true}).click();await page.waitForFunction(key=>JSON.parse(localStorage.getItem(key)).paused,key);await page.getByRole('button',{name:'Turn music and sound off',exact:true}).click();await page.getByRole('button',{name:'Turn music and sound on',exact:true}).click();await page.waitForTimeout(800);await page.screenshot({path:path.join(out,mobile?'mobile-trial.png':'desktop-trial.png')});assert.deepEqual(errors,[]);assert.deepEqual(missing,[]);checks.push({mobile,placement:true,blockedGround:true,upgrade:true,reload:true,sell:true,wave:true,analytics:true,assets:true});await context.close();}
// Check first-load geometry before Playwright can scroll any controls into view.
for (const [width, height] of [[3440, 1274], [1920, 600], [1280, 720], [915, 412], [640, 360]]) {
  const page = await browser.newPage({viewport: {width, height}, hasTouch: width < 1000});
  await page.route('**/js/site-analytics.js', r => r.fulfill({body: ''}));
  await page.goto(base);await page.getByRole('button',{name:'Skip opening',exact:true}).click();
  await page.locator('canvas[data-artwork=loaded]').waitFor();
  assert.equal(await page.getByRole('dialog', {name: 'Tower placement reminder'}).count(), 0);
  const layout = await page.evaluate(() => {
    const buttons = [...document.querySelectorAll('.tower-tray button, .wave-controls button')];
    const canvas = document.querySelector('canvas.battlefield').getBoundingClientRect();
    return {
      count: buttons.length,
      visible: buttons.every(button => {
        const box = button.getBoundingClientRect();
        return box.width > 0 && box.height > 0 && box.top >= 0 && box.bottom <= innerHeight && box.left >= 0 && box.right <= innerWidth;
      }),
      pageFits: document.documentElement.scrollHeight <= innerHeight,
      mapFits: canvas.top >= 0 && canvas.bottom <= innerHeight + 1,
      ratio: canvas.width / canvas.height,
    };
  });
  assert.equal(layout.count, 11);
  assert(layout.visible && layout.pageFits && layout.mapFits, `${width}×${height}: ${JSON.stringify(layout)}`);
  assert(Math.abs(layout.ratio - map.width / map.height) < .01);
  await page.close();
}
// A prior fixed-pad save is retained without spending or relocating anything.
const c=await browser.newContext({viewport:{width:1440,height:900}}),p=await c.newPage();const old=newGame(map.id);old.placementHintSeen=true;buildTower(old,'bolt',0);await p.addInitScript(({key,old})=>{if(!localStorage.getItem(key))localStorage.setItem(key,JSON.stringify(old));},{key,old});await p.route('**/js/site-analytics.js',r=>r.fulfill({body:''}));await p.goto(base);await p.locator('canvas[data-artwork=loaded]').waitFor();await p.waitForTimeout(300);const loaded=await p.evaluate(key=>JSON.parse(localStorage.getItem(key)),key);assert.equal(loaded.towers[0].site,0);assert.equal(loaded.cash,old.cash);checks.push({legacySavePreserved:true});await c.close();fs.writeFileSync(path.join(out,'browser-validation.json'),JSON.stringify({passed:true,url:base,checks},null,2));console.log('PASS desktop + touch: off-pad placement, blocked terrain, upgrade, reload, sell, wave, audio assets, tracking, legacy save.');
}finally{await browser.close();await new Promise(r=>server.close(r));}
