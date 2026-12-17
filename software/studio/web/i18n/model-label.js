import { getLocale, t } from './core.js';

// Only recognize the stock Chinese titles. Custom model names are user data.
const stockTitles = new Set(['行走＋倒地联合', '低头捡取', '左脚踢球', '右脚踢球', '前滚翻']);

export function modelLabel(name, rounds) {
  // 中文界面跟原来一字不差：名字原样，带轮数时照旧写「名字 · N 轮」。
  if (getLocale() === 'zh-CN') return rounds ? `${name} · ${rounds} 轮` : name;
  const match = /^(.+?)(?: (\d+) 轮)?( · 无缩放滤波)?$/u.exec(name || '');
  const stock = match && stockTitles.has(match[1]);
  const title = stock ? t(match[1]) : name;
  const count = rounds || (stock && match[2]);
  const suffix = stock && match[3] ? ' · ' + t('无缩放滤波') : '';
  return (title || '') + (count ? t` · ${count} 轮` : '') + suffix;
}
