// Real Studio + simulated robot only. Never connects to the user's board.
import assert from 'node:assert/strict';
import { chromium } from '../tools/node_modules/playwright/index.mjs';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import net from 'node:net';
import { fileURLToPath } from 'node:url';
const root = fileURLToPath(new URL('../', import.meta.url));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'microduck-i18n-'));
const freePort = () => new Promise(resolve => {const server=net.createServer();server.listen(0,'127.0.0.1',()=>{const port=server.address().port;server.close(()=>resolve(port));});});
const [robotPort, configPort, webPort] = await Promise.all([freePort(),freePort(),freePort()]);
const processes = [];
let browser;
const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));
const start = (script,args) => {
  const fd=fs.openSync(path.join(dir,path.basename(script)+'.log'),'a');
  const child=spawn(process.env.PYTHON || 'python3',['-I',script,...args],{cwd:root,stdio:['ignore',fd,fd]});
  fs.closeSync(fd);processes.push(child);return child;
};
try {
  start('dev/fake_robotd.py',['--fixture','tests/fixtures/now-20261018.jsonl','--robotd-port',String(robotPort),'--configd-port',String(configPort),'--posture','policy']);
  start('run.py',['--listen',`127.0.0.1:${webPort}`,'--robotd',`tcp:127.0.0.1:${robotPort}`,'--configd',`tcp:127.0.0.1:${configPort}`,'--dev-autologin','--servo-sim','--duck-label','设置','--state-dir',path.join(dir,'state'),'--log-dir',path.join(dir,'logs')]);
  const base=`http://127.0.0.1:${webPort}`;
  let ready=false;
  for(let i=0;i<80;i++){try{ready=(await fetch(base+'/healthz')).ok;}catch{}if(ready)break;await pause(100);}
  assert.ok(ready,`Studio failed to start; logs: ${dir}`);
  browser=await chromium.launch({headless:true,...(process.env.CHROME ? {executablePath:process.env.CHROME}:{}),args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
  const context=await browser.newContext({locale:'ru-RU',viewport:{width:1440,height:1000}});
  const page=await context.newPage();
  const errors=[], commands=[];
  page.on('pageerror',error=>errors.push(String(error)));
  page.on('websocket',socket=>socket.on('framesent',({payload})=>{try{const message=JSON.parse(payload);if(message.t==='cmd')commands.push(message);}catch{}}));
  await page.goto(base+'/');
  await page.waitForFunction(()=>document.querySelector('.topbar .meta')?.textContent.includes('Режим движения'),{timeout:20000});
  assert.equal(await page.locator('html').getAttribute('lang'),'ru');
  assert.equal(await page.locator('.duckid .name').innerText(),'设置','user-chosen device names must not be translated');
  assert.ok((await page.locator('body').innerText()).includes('Первоначальная настройка'));
  assert.equal(await page.locator('.language-picker').count(),0);
  await page.waitForSelector('.pd-pose b');
  const checkLabels = async (selector) => {
    const untranslated = await page.locator(selector).evaluateAll(nodes => nodes.flatMap(node =>
      [node.textContent, node.getAttribute('aria-label'), node.getAttribute('title')]
        .filter(value => value && /\p{Script=Han}/u.test(value))));
    assert.deepEqual(untranslated, [], selector);
  };
  await checkLabels('.onb-text, .pd-pose b, .pd-key-note, .pd-why, .pd-svgbox [data-role]');
  const before=commands.length;
  await page.locator('.topbar button.estop').click();
  await page.waitForTimeout(300);
  assert.ok(commands.slice(before).some(command=>command.name==='relax'&&JSON.stringify(command.args)==='{}'));
  await page.locator('.nav a[href="#/settings"]').click();
  await page.getByRole('combobox',{name:'Язык интерфейса'}).selectOption('zh-CN');
  await page.waitForURL(/lang=zh-CN/);
  assert.equal(new URL(page.url()).hash,'#/settings');
  await page.waitForFunction(()=>document.documentElement.lang==='zh-CN'&&document.querySelector('.topbar button.estop:not(:disabled)'));
  assert.equal(await page.evaluate(()=>localStorage.getItem('microduck.locale')),'zh-CN');
  assert.ok((await page.locator('.topbar').innerText()).includes('卸力'));
  const zhBefore=commands.length;
  await page.locator('.topbar button.estop').click();await page.waitForTimeout(300);
  assert.ok(commands.slice(zhBefore).some(command=>command.name==='relax'&&JSON.stringify(command.args)==='{}'));
  await page.getByRole('combobox',{name:'界面语言'}).selectOption('en');
  await page.waitForURL(/lang=en/);
  await page.waitForFunction(()=>document.documentElement.lang==='en'&&document.querySelector('.topbar button.estop:not(:disabled)'));
  assert.equal(await page.evaluate(()=>localStorage.getItem('microduck.locale')),'en');
  assert.equal(await page.locator('.duckid .name').innerText(),'设置');
  assert.match(await page.locator('.topbar button.estop').innerText(),/Release torque|Torque released/);
  const enBefore=commands.length;
  await page.locator('.topbar button.estop').click();await page.waitForTimeout(300);
  assert.ok(commands.slice(enBefore).some(command=>command.name==='relax'&&JSON.stringify(command.args)==='{}'));
  await page.getByRole('combobox',{name:'Interface language'}).selectOption('ru');
  await page.waitForURL(/lang=ru/);
  await page.waitForFunction(()=>document.documentElement.lang==='ru');
  for(const route of ['settings','actions','imu','servos','camera','tof','microphone','logs']) {
    await page.goto(`${base}/?lang=ru#/${route}`);
    await page.waitForFunction(()=>document.querySelector('.topbar .meta')?.textContent.includes('Режим движения'),{timeout:20000});
    assert.equal(await page.locator('html').getAttribute('lang'),'ru');
    if(route==='servos') {
      await page.waitForSelector('.sv-slider', {state:'attached'});
      await checkLabels('.sv-slider, .sv-nudge');
    }
  }
  await page.setViewportSize({width:390,height:844});
  for(const route of ['/','/more','/voice','/pad']) {
    await page.goto(`${base}/m.html#${route}`); // no query: persisted preference
    await page.waitForSelector('.m-tabs');
    assert.equal(await page.locator('html').getAttribute('lang'),'ru');
    assert.equal(await page.locator('.language-picker').count(),0);
    assert.ok((await page.locator('.m-tabs').innerText()).includes('Обзор'));
    assert.ok(await page.locator('.m-estop').isVisible());
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`mobile overflow on ${route}`);
    assert.deepEqual(await page.locator('.m-key').evaluateAll(buttons=>buttons.filter(button=>button.scrollHeight>button.clientHeight+1).map(button=>button.textContent.trim())),[],`mobile button text overflow on ${route}`);
  }
  if(process.env.I18N_SHOTS){fs.mkdirSync(process.env.I18N_SHOTS,{recursive:true});await page.screenshot({path:path.join(process.env.I18N_SHOTS,'mobile-ru.png')});await page.setViewportSize({width:1440,height:1000});await page.goto(base+'/?lang=ru');await page.waitForTimeout(3000);await page.screenshot({path:path.join(process.env.I18N_SHOTS,'desktop-ru.png')});}
  // Release the previous page's WebGL scene and connections before testing a
  // fresh browser locale. No storage is shared with the English context.
  await context.close();
  const english=await browser.newContext({locale:'en-GB',viewport:{width:1440,height:1000}});
  const enPage=await english.newPage();
  enPage.on('pageerror',error=>errors.push(String(error)));
  for(const route of ['/','/#/settings','/#/actions','/#/servos']) {
    await enPage.goto(base+route);
    await enPage.waitForSelector('.topbar');
    assert.equal(await enPage.locator('html').getAttribute('lang'),'en','English browser detection');
    assert.ok((await enPage.locator('body').innerText()).includes('Settings'));
  }
  // Persist English explicitly and verify it survives navigation without ?lang.
  await enPage.goto(base+'/#/settings');
  await enPage.locator('.language-picker select').selectOption('ru');
  await enPage.waitForURL(/lang=ru/);
  await enPage.locator('.language-picker select').selectOption('en');
  await enPage.waitForURL(/lang=en/);
  assert.equal(await enPage.evaluate(()=>localStorage.getItem('microduck.locale')),'en');
  if(process.env.I18N_SHOTS){await enPage.goto(base+'/');await enPage.waitForTimeout(3000);await enPage.screenshot({path:path.join(process.env.I18N_SHOTS,'desktop-en.png')});}
  await enPage.setViewportSize({width:390,height:844});
  for(const route of ['/','/more','/voice','/pad']) {
    await enPage.goto(`${base}/m.html#${route}`);
    await enPage.waitForSelector('.m-tabs');
    assert.equal(await enPage.locator('html').getAttribute('lang'),'en');
    assert.ok((await enPage.locator('.m-tabs').innerText()).includes('Overview'));
    assert.ok(await enPage.locator('.m-estop').isVisible());
    assert.ok(await enPage.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`English mobile overflow on ${route}`);
    assert.deepEqual(await enPage.locator('.m-key').evaluateAll(buttons=>buttons.filter(button=>button.scrollHeight>button.clientHeight+1).map(button=>button.textContent.trim())),[],`English button text overflow on ${route}`);
  }
  if(process.env.I18N_SHOTS)await enPage.screenshot({path:path.join(process.env.I18N_SHOTS,'mobile-en.png')});
  await enPage.goto(base+'/m.html#/more');
  await enPage.locator('a[href="/#/settings"]').click();
  await enPage.waitForSelector('.language-settings select');
  assert.equal(await enPage.locator('.language-picker').count(),1);
  await enPage.waitForFunction(()=>document.querySelector('.topbar .meta')?.textContent.includes('Motion'));
  const dimensions = await enPage.evaluate(()=>({
    viewport: innerWidth, content: document.documentElement.scrollWidth,
    cropped: [...document.querySelectorAll('.tabbar a, .language-picker select')].filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>el.textContent),
  }));
  assert.ok(dimensions.content<=dimensions.viewport+1, JSON.stringify(dimensions));
  assert.deepEqual(dimensions.cropped,[]);
  // Language choice must also be available before authentication.
  await enPage.route('**/api/session',route=>route.fulfill({status:401,json:{ok:false}}));
  for(const path of ['/m.html','/']) {
    await enPage.goto(base+path);
    await enPage.waitForSelector('form .language-picker select');
    assert.equal(await enPage.locator('.language-picker').count(),1);
  }
  await english.close();
  assert.deepEqual(errors,[]);
  console.log('Passed: RU/EN/ZH switching, English detection, persistence, real rendering, mobile layout, user names and unchanged emergency-stop commands.');
} finally {
  await browser?.close();
  for(const child of processes.reverse()){child.kill('SIGTERM');await Promise.race([new Promise(resolve=>child.once('exit',resolve)),pause(1500)]);if(child.exitCode===null)child.kill('SIGKILL');}
  console.log(`Test logs: ${dir}`);
}
