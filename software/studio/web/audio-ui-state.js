import { t as tr } from './i18n/core.js';
export function audioLabel(status) {
  if (!status?.available) return tr('语音服务未连接');
  if (!status.listening) return tr('监听已关闭');
  return status.music ? tr('正在听音乐和提问') : tr('正在听你说话');
}

export function rhythmLabel(rhythm) {
  if (!rhythm || rhythm.confidence < .55 || !Number.isFinite(rhythm.bpm)
      || !Number.isFinite(rhythm.age) || rhythm.age > .5) return tr('等待清晰节拍');
  const feel = { lively: tr('轻快'), mellow: tr('低沉'), sway: tr('摇摆') }[rhythm.feel];
  return feel ? `${feel} · ${Math.round(rhythm.bpm)} BPM` : tr('等待清晰节拍');
}

export function musicMotionLabel(motion) {
  if (motion?.state !== 'idle_motion' || motion.idle_kind !== 'music') return null;
  return motion.idle_phase === 'moving' ? tr('随乐律动中') : tr('等待稳定节拍');
}
