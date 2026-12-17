// 首次打开时的语言提示：界面默认永远是中文，不按浏览器语言自动切换。
// 用户从没选过语言、而浏览器排在最前的受支持语言是英文 / 俄文时，用那种语言问一句（附一行中文），
// 让用户自己选「切换」或「保持中文」；选了就记在这台设备上（跟设置页「界面语言」同一个存储项），以后不再问。
// 这里的字是写死的，不走词典：词典只有选了英文 / 俄文以后才下载。
import { html, useState } from '../vendor/preact-htm.module.js';
import { getLocale, setLocale, suggestLocale } from './core.js';

const COPY = {
  en: { ask: 'Switch Studio to English?', zh: '要把 Studio 的界面换成英文吗？', yes: 'Switch to English', no: '保持中文 · Keep Chinese' },
  ru: { ask: 'Переключить Studio на русский?', zh: '要把 Studio 的界面换成俄文吗？', yes: 'Переключить на русский', no: '保持中文 · Оставить китайский' },
};

function suggestion() {
  if (getLocale() !== 'zh-CN') return null;
  let storage = null;
  try { storage = globalThis.localStorage; } catch { /* blocked storage */ }
  const nav = globalThis.navigator || {};
  const languages = nav.languages?.length ? [...nav.languages] : nav.language ? [nav.language] : [];
  return suggestLocale(storage, languages, globalThis.location?.search || '');
}

export function LanguagePrompt() {
  const [code, setCode] = useState(suggestion);
  if (!code) return null;
  const copy = COPY[code];
  const keep = () => { setLocale('zh-CN'); setCode(null); };
  const change = () => {
    setLocale(code);
    // 跟设置页一样整页重新打开：模块里预先算好的文字要按新语言重算；不发任何动作指令。
    const url = new URL(location.href);
    url.searchParams.set('lang', code);
    location.replace(url.href);
  };
  return html`<div class="lang-prompt" role="dialog" aria-label=${copy.ask} data-lang-prompt=${code}>
    <p><strong lang=${code}>${copy.ask}</strong><span lang="zh-CN">${copy.zh}</span></p>
    <div class="lang-prompt-acts">
      <button type="button" class="lang-prompt-no" onClick=${keep}>${copy.no}</button>
      <button type="button" class="lang-prompt-yes" lang=${code} onClick=${change}>${copy.yes}</button>
    </div>
  </div>`;
}
