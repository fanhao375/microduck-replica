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
  const errors=[], commands=[], catalogs=[];
  page.on('pageerror',error=>errors.push(String(error)));
  page.on('request',request=>{if(/\/i18n\/(ru|en)\.js/.test(request.url()))catalogs.push(request.url());});
  page.on('websocket',socket=>socket.on('framesent',({payload})=>{try{const message=JSON.parse(payload);if(message.t==='cmd')commands.push(message);}catch{}}));
  // The simulator normally starts successfully. Also exercise the live
  // startup diagnostics and unavailable skills shown while waiting for the bus.
  await page.addInitScript(() => {
    // The local simulator may block battery.op while the update guard is active.
    // Supply the same preset labels and IDs that battery_svc returns on the board.
    const mapping = {available:true, output_blocked:true, device:{name:'设置'},
      message:'映射会话已结束；所有按键松开、摇杆回中后恢复控制'};
    const send = WebSocket.prototype.send;
    WebSocket.prototype.send = function (payload) {
      const request = typeof payload === 'string' && payload.startsWith('{') && JSON.parse(payload);
      if (location.hash === '#/pad' && request?.name === 'pad.op' && request.args?.op === 'mapping') {
        const data = JSON.stringify({t:'result', id:request.id, ok:true, data:mapping});
        queueMicrotask(() => this.dispatchEvent(new MessageEvent('message', {data})));
        return;
      }
      // Keep servo commands inside this browser fixture, including when the
      // host cannot start a simulated bus during an update.
      if (location.hash === '#/servos' && request?.name === 'servo.op') {
        const {op, name, file} = request.args;
        const poses = JSON.parse(sessionStorage.getItem('testPoses') || '[]');
        if (op === 'save_pose') {
          poses.push({name, file:'pose-' + poses.length + '.json'});
          sessionStorage.setItem('testPoses', JSON.stringify(poses));
        }
        if (op === 'go_pose') window.lastPoseFile = file;
        const data = JSON.stringify({t:'result', id:request.id, ok:true, data:{poses}});
        queueMicrotask(() => this.dispatchEvent(new MessageEvent('message', {data})));
        return;
      }
      if (request?.name !== 'battery.op' || request.args?.op !== 'get') return send.call(this, payload);
      const defaults = { preset: '2s_liion', warn_pct: 30, red_pct: 15, load_floor_v: 6.9, cal_offset_v: 0 };
      const data = { settings: defaults, defaults, presets: { '2s_liion': '2S 锂电（NP-F550 等）', bench: '台架电源（不算电量）' } };
      const result = JSON.stringify({ t: 'result', id: request.id, ok: true, data });
      queueMicrotask(() => this.dispatchEvent(new MessageEvent('message', { data: result })));
    };
    function withStartupDiagnostics(event) {
      const msg = JSON.parse(event.data);
      if (location.hash === '#/pad' && msg.t === 'pad') {
        msg.mapping = mapping;
      } else if (location.hash === '#/servos') {
        if (msg.t !== 'servo') return;
        msg.state = 'open';
        msg.gains = {kp:5, kd:0, limit:1000, source:'主程序默认',
          detail:'读不到走路模型（没找到 robotd.toml）：P 按主程序的默认 5，D0、限力 1000'};
      } else if (location.hash || location.search) return;
      else if (msg.t === 'state' && window.simulateBusWait) {
        Object.assign(msg, {
          mode: 'commissioning', posture: 'starting', start_wait: { text: '等待总线设备响应' },
          estop: { state: 'unavailable', why: '主程序还在启动，只能关电源' },
          control_features: {}, battery: {},
        });
      } else if (msg.t !== 'tune' && msg.t !== 'pad') return;
      if (msg.t === 'tune') {
        msg.ready = true;
        msg.run = {
          phase: { kind: 'warn', word: '等待总线设备响应' },
          net: { walk_model: '行走＋倒地联合 9600 轮' },
          infer_note: '推理耗时：主程序不报，看超时拍数',
          startup: { known: true, rows: [
            { name: '配置和控制线程', at_s: 32.3, detail: '配置读取、实例锁、IPC socket、控制线程已启动' },
            { name: '舵机总线和 IMU' }, { name: '加载模型' }, { name: '第一个控制周期' },
          ] },
        };
        msg.models = { slots: [{ label: '左脚踢', name: '左脚踢球 10000 轮 · 无缩放滤波', rounds: 10000, buttons: ['十字下'] }] };
      }
      if (msg.t === 'pad' && msg.motion) {
        msg.motion.skills = [];
        msg.motion.skills_why = '读不到这只鸭子有哪些技能（robot.policies 只在运动模式下问）';
      }
      Object.defineProperty(event, 'data', { value: JSON.stringify(msg) });
    }
    window.WebSocket = class extends WebSocket {
      constructor(...args) {
        super(...args);
        this.addEventListener('message', withStartupDiagnostics);
      }
    };
  });
  // Default is always Chinese: a Russian browser only gets a prompt, and no catalog is downloaded until the user agrees.
  await page.goto(base+'/');
  await page.waitForFunction(()=>document.querySelector('.topbar .meta')?.textContent.includes('运动模式'),{timeout:20000});
  assert.equal(await page.locator('html').getAttribute('lang'),'zh-CN');
  const ruPrompt=page.locator('[data-lang-prompt="ru"]');
  await ruPrompt.waitFor();
  assert.match(await ruPrompt.innerText(),/Переключить Studio на русский\?/);
  assert.match(await ruPrompt.innerText(),/保持中文/);
  assert.deepEqual(catalogs,[],'Chinese mode must not download RU/EN catalogs');
  if(process.env.I18N_SHOTS){fs.mkdirSync(process.env.I18N_SHOTS,{recursive:true});await page.screenshot({path:path.join(process.env.I18N_SHOTS,'desktop-ru-browser-prompt.png')});}
  await ruPrompt.getByRole('button',{name:'Переключить на русский'}).click();
  await page.waitForURL(/lang=ru/);
  assert.equal(await page.evaluate(()=>localStorage.getItem('microduck.locale')),'ru');
  // Reopen without the query: the saved choice applies (and the startup diagnostics hook runs again).
  await page.goto(base+'/');
  await page.waitForFunction(()=>document.querySelector('.topbar .meta')?.textContent.includes('Режим движения'),{timeout:20000});
  assert.ok(catalogs.some(url=>url.endsWith('/i18n/ru.js'))&&!catalogs.some(url=>url.endsWith('/i18n/en.js')),'only the chosen catalog is loaded');
  assert.equal(await page.locator('[data-lang-prompt]').count(),0);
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
  await page.locator('.pd-small-p').filter({ hasText: 'robot.policies' }).first().waitFor({ state: 'attached' });
  await page.waitForSelector('.tn-run .steps');
  await checkLabels('.tn-run, .tune .tbl, .pd-acts .pd-small-p');
  assert.match(await page.locator('.tn-run').innerText(), /32[.,]3 с после включения/);
  assert.equal((await page.locator('#tune-block').innerText()).match(/10000/g)?.length, 1);
  const before=commands.length;
  await page.locator('.topbar button.estop').click();
  await page.waitForTimeout(300);
  assert.ok(commands.slice(before).some(command=>command.name==='relax'&&JSON.stringify(command.args)==='{}'));
  // Long calibration messages used to push the torque button past the viewport.
  await page.evaluate(() => { window.simulateBusWait = true; });
  await page.waitForSelector('.topbar .estop.unavailable');
  assert.match(await page.locator('.topbar .why').getAttribute('title'), /только отключить питание/);
  assert.match(await page.locator('.topbar .meta').getAttribute('title'), /Ожидание ответа устройств на шине/);
  for (const width of [1280, 1024, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    const dimensions = await page.locator('.topbar').evaluate(bar => {
      const stop = bar.querySelector('button.estop').getBoundingClientRect();
      return { overflow: bar.scrollWidth - bar.clientWidth, right: stop.right, height: bar.offsetHeight };
    });
    assert.ok(dimensions.overflow <= 1 && dimensions.right <= width, JSON.stringify(dimensions));
    assert.equal(dimensions.height, 56, 'keep the sticky toolbar at its original height');
  }
  await page.evaluate(() => { window.simulateBusWait = false; });
  await page.locator('.nav a[href="#/settings"]').click();
  const maintenanceError = '维护操作失败，请检查备份格式或服务日志';
  await page.route('**/api/maintenance', route => route.fulfill({
    status: 500, json: { ok: false, error: maintenanceError },
  }));
  async function checkPowerSettings(battery, bench, error) {
    const choices = page.locator('.bset .radio label');
    await choices.first().waitFor();
    assert.deepEqual((await choices.allTextContents()).map(s => s.trim()), [battery, bench]);
    assert.deepEqual(await choices.locator('input').evaluateAll(nodes => nodes.map(n => n.value)), ['2s_liion', 'bench']);
    assert.ok((await page.locator('.bset .now').innerText()).includes(battery));
    const maintenance = page.locator('[data-maintenance]');
    await maintenance.getByRole('button', { name: /^(Скачать резервную копию|导出备份|Export backup)$/ }).click();
    assert.equal(await maintenance.getByRole('alert').innerText(), error);
  }
  await checkPowerSettings('Литий-ионный аккумулятор 2S (NP-F550 и аналоги)', 'Лабораторный блок питания (без оценки заряда)',
    'Не удалось выполнить обслуживание. Проверьте формат резервной копии или журнал службы.');
  await page.getByRole('combobox',{name:'Язык интерфейса'}).selectOption('zh-CN');
  await page.waitForURL(/lang=zh-CN/);
  assert.equal(new URL(page.url()).hash,'#/settings');
  await page.waitForFunction(()=>document.documentElement.lang==='zh-CN'&&document.querySelector('.topbar button.estop:not(:disabled)'));
  assert.equal(await page.evaluate(()=>localStorage.getItem('microduck.locale')),'zh-CN');
  await checkPowerSettings('2S 锂电（NP-F550 等）', '台架电源（不算电量）', maintenanceError);
  assert.ok((await page.locator('.topbar').innerText()).includes('卸力'));
  const zhBefore=commands.length;
  await page.locator('.topbar button.estop').click();await page.waitForTimeout(300);
  assert.ok(commands.slice(zhBefore).some(command=>command.name==='relax'&&JSON.stringify(command.args)==='{}'));
  await page.getByRole('combobox',{name:'界面语言'}).selectOption('en');
  await page.waitForURL(/lang=en/);
  await page.waitForFunction(()=>document.documentElement.lang==='en'&&document.querySelector('.topbar button.estop:not(:disabled)'));
  assert.equal(await page.evaluate(()=>localStorage.getItem('microduck.locale')),'en');
  await checkPowerSettings('2S Li-ion battery (NP-F550 or similar)', 'Bench power supply (no charge estimate)',
    'Maintenance failed. Check the backup format or the service log.');
  await page.unroute('**/api/maintenance');
  assert.equal(await page.locator('.duckid .name').innerText(),'设置');
  assert.match(await page.locator('.topbar button.estop').innerText(),/Release torque|Torque released/);
  const enBefore=commands.length;
  await page.locator('.topbar button.estop').click();await page.waitForTimeout(300);
  assert.ok(commands.slice(enBefore).some(command=>command.name==='relax'&&JSON.stringify(command.args)==='{}'));
  await page.getByRole('combobox',{name:'Interface language'}).selectOption('ru');
  await page.waitForURL(/lang=ru/);
  await page.waitForFunction(()=>document.documentElement.lang==='ru');
  for(const route of ['settings','actions','imu','pad','servos','camera','tof','microphone','logs']) {
    await page.goto(`${base}/?lang=ru#/${route}`);
    await page.waitForFunction(()=>document.querySelector('.topbar .meta')?.textContent.includes('Режим движения'),{timeout:20000});
    assert.equal(await page.locator('html').getAttribute('lang'),'ru');
    if(route==='pad') {
      await page.locator('[data-map-open]').click();
      await page.waitForSelector('[data-map-message]');
      assert.equal(await page.locator('[data-map-message]').innerText(),
        'Настройка геймпада завершена. Чтобы вернуть управление, отпустите все кнопки и верните стики в центр.');
      await checkLabels('[data-map-blocked], [data-map-message]');
      assert.equal(await page.locator('[data-map-profile] b').innerText(), '设置');
      assert.ok(await page.locator('[data-map-begin]').isDisabled());
    }
    if(route==='servos') {
      await page.waitForSelector('.sv-slider', {state:'attached'});
      await page.waitForSelector('.sv-gains');
      await checkLabels('.sv-slider, .sv-nudge, .sv-toolbar button, .sv-gains');
      assert.match(await page.locator('.sv-gains').innerText(), /Ограничение усилия 1000 \(как в основной программе · Настройки по умолчанию\)/);
      const shortcut = name => page.locator('.sv-toolbar').getByRole('button', { name, exact: true });
      const more = page.locator('.sv-more-area');
      const curl = shortcut('Свернуться');
      await curl.click();
      await page.getByText('Поза «Свернуться» не найдена. Придайте утке нужную позу и сохраните её в разделе «Ещё» под именем «Свернуться».', {exact:true}).waitFor();
      await more.locator('summary').first().click();
      const save = async name => {
        await more.getByPlaceholder('Название, например «Свернуться»').fill(name);
        await more.getByRole('button', {name:'Сохранить текущие положения'}).click();
        await more.getByRole('button', {name, exact:true}).waitFor();
      };
      const expectPose = async (label, file) => {
        await page.evaluate(() => { window.lastPoseFile = null; });
        await shortcut(label).click();
        await page.waitForFunction(expected => window.lastPoseFile === expected, file, {timeout:3000});
      };
      await save('Моя 缩起来');
      await expectPose('Свернуться', 'pose-0.json');
      await save('Свернуться');
      await expectPose('Свернуться', 'pose-1.json');
      await save('Стойка');
      await expectPose('Стойка', 'pose-2.json');
      await page.goto(base+'/?lang=en#/servos');
      await page.locator('.sv-more-area .sv-chip button').filter({hasText:'Свернуться'}).waitFor({state:'attached'});
      await checkLabels('.sv-toolbar button, .sv-gains');
      await expectPose('Curl up', 'pose-1.json');
      // Leave via a hash navigation first. A full language reload would bypass
      // the servo page's cleanup and keep the simulator bus open until idle.
      await page.goto(base+'/?lang=en#/settings');
      await page.waitForSelector('.language-settings select');
      await page.waitForFunction(()=>document.querySelector('.topbar .meta')?.textContent.includes('Motion'));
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
  const enCatalogs=[];
  enPage.on('request',request=>{if(/\/i18n\/(ru|en)\.js/.test(request.url()))enCatalogs.push(request.url());});
  // An English browser stays Chinese and is asked once.
  await enPage.goto(base+'/');
  await enPage.waitForSelector('.topbar');
  assert.equal(await enPage.locator('html').getAttribute('lang'),'zh-CN','no automatic switch for an English browser');
  const enPrompt=enPage.locator('[data-lang-prompt="en"]');
  await enPrompt.waitFor();
  assert.match(await enPrompt.innerText(),/Switch Studio to English\?/);
  assert.ok((await enPage.locator('.nav').innerText()).includes('设置'));
  if(process.env.I18N_SHOTS){await enPage.waitForTimeout(1500);await enPage.screenshot({path:path.join(process.env.I18N_SHOTS,'desktop-en-browser-prompt.png')});}
  await enPrompt.getByRole('button',{name:/保持中文/}).click();
  await enPrompt.waitFor({state:'detached'});
  assert.equal(await enPage.evaluate(()=>localStorage.getItem('microduck.locale')),'zh-CN');
  for(const route of ['/','/#/settings','/m.html#/']) {
    await enPage.goto(base+route);
    await enPage.waitForSelector(route.startsWith('/m.html') ? '.m-tabs' : '.topbar');
    assert.equal(await enPage.locator('html').getAttribute('lang'),'zh-CN');
    await enPage.waitForTimeout(300);
    assert.equal(await enPage.locator('[data-lang-prompt]').count(),0,'the choice is remembered');
  }
  assert.deepEqual(enCatalogs,[],'keeping Chinese never downloads a catalog');
  // The Settings page always offers the language choice.
  await enPage.goto(base+'/#/settings');
  await enPage.getByRole('combobox',{name:'界面语言'}).selectOption('en');
  await enPage.waitForURL(/lang=en/);
  for(const route of ['/','/#/settings','/#/actions','/#/servos']) {
    await enPage.goto(base+route);
    await enPage.waitForSelector('.topbar');
    assert.equal(await enPage.locator('html').getAttribute('lang'),'en','saved English choice');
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
  const chinese=await browser.newContext({locale:'zh-CN',viewport:{width:1440,height:1000}});
  const zhPage=await chinese.newPage();
  const zhCatalogs=[];
  zhPage.on('pageerror',error=>errors.push(String(error)));
  zhPage.on('request',request=>{if(/\/i18n\/(ru|en)\.js/.test(request.url()))zhCatalogs.push(request.url());});
  for(const route of ['/','/#/pad','/#/settings','/m.html#/']) {
    await zhPage.goto(base+route);
    await zhPage.waitForSelector(route.startsWith('/m.html') ? '.m-tabs' : '.topbar');
    await zhPage.waitForTimeout(300);
    assert.equal(await zhPage.locator('html').getAttribute('lang'),'zh-CN');
    assert.equal(await zhPage.locator('[data-lang-prompt]').count(),0);
  }
  assert.equal(await zhPage.locator('.language-picker').count(),0,'mobile home has no language picker');
  assert.deepEqual(zhCatalogs,[]);
  await chinese.close();
  assert.deepEqual(errors,[]);
  console.log('Passed: Chinese default, RU/EN prompts, on-demand catalogs, RU/EN/ZH switching, persistence, real rendering, mobile layout, user names and unchanged emergency-stop commands.');
} finally {
  await browser?.close();
  for(const child of processes.reverse()){child.kill('SIGTERM');await Promise.race([new Promise(resolve=>child.once('exit',resolve)),pause(1500)]);if(child.exitCode===null)child.kill('SIGKILL');}
  console.log(`Test logs: ${dir}`);
}
