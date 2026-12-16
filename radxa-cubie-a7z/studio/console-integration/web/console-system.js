// Layout composition only: each mounted section retains its original API and safety gates.
import { html } from './vendor/preact-htm.module.js';
import { ModelsPage } from './models.js';
import { ModelSettings } from './tune.js';
import { AiSettings } from './settings-ai.js';
import { BatterySettings } from './settings-battery.js';
import { UpdateSettings } from './settings-updates.js';
import { WifiSettings, DuckAddresses } from './wifi.js';
import { AccountSettings } from './console-account.js';
import { DisplaySettings } from './console-preferences.js';

if (!document.getElementById('console-system-css')) {
  const sheet = document.createElement('link');
  sheet.id = 'console-system-css'; sheet.rel = 'stylesheet';
  sheet.href = new URL('./console-system.css', import.meta.url).href;
  document.head.appendChild(sheet);
}
export function ConsoleModels({ section = 'library', api, csrf, link, live, tune }) {
  return html`<div class="console-system console-system-models">
    <div class="console-system-content">${section === 'profile'
      ? html`<${ModelSettings} tune=${tune} link=${link} />`
      : html`<${ModelsPage} section=${section} api=${api} csrf=${csrf} link=${link} live=${live} tune=${tune} />`}</div>
  </div>`;
}
function NetworkSettings({ st, link }) {
  if (!st?.net?.known) return html`<section class="board console-unavailable"><h2>网络与连接</h2>
    <p>当前设备未提供配网服务。已有的中控连接仍可使用。</p></section>`;
  return html`<div class="console-settings-stack"><${DuckAddresses} net=${st.net} /><${WifiSettings} net=${st.net} link=${link} /></div>`;
}
export function ConsoleSettings({ section = 'network', api, csrf, link, st, tune }) {
  // Conditional VNodes ensure visiting one category does not request every service.
  const body = section === 'network' ? html`<${NetworkSettings} st=${st} link=${link} />`
    : section === 'account' ? html`<${AccountSettings} api=${api} st=${st} />`
    : section === 'ai' ? st?.auth?.has_password === false ? html`<section class="board console-unavailable"><h2>AI 文字连接</h2><p>设置网页登录密码后，可以管理连接和文字试聊。</p><a class="btn primary" href="#/settings/account">设置登录密码</a></section>` : html`<${AiSettings} api=${api} />`
    : section === 'battery' ? html`<${BatterySettings} link=${link} st=${st} />`
    : section === 'updates' ? html`<${UpdateSettings} api=${api} csrf=${csrf} />`
    : html`<div class="console-settings-stack"><${DisplaySettings} /><section class="board console-about"><h2>关于中控</h2><p>Microduck Studio · 设备网页控制台</p></section></div>`;
  return html`<div class="console-system console-system-settings">
    <div class="console-system-content">${body}</div></div>`;
}
