import { html, useState } from '../vendor/preact-htm.module.js';
import { getLocale, setLocale, locales, t as tr } from './core.js';
export function LanguagePicker() {
  const [locale, update] = useState(getLocale());
  const choose = (event) => {
    setLocale(event.currentTarget.value);
    update(getLocale());
    // Module-level labels must be recreated too. Page exit uses the existing
    // control-release path; switching language never sends a motion command.
    const url = new URL(location.href);
    url.searchParams.set('lang', getLocale());
    location.replace(url.href);
  };
  return html`<label class="language-picker"><span><span aria-hidden="true">🌐</span> ${tr('界面语言')}</span>
    <select value=${locale} onChange=${choose}>
      ${Object.entries(locales).map(([code, label]) => html`<option value=${code}>${label}</option>`)}
    </select></label>`;
}
