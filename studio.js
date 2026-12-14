// This module runs in Motion Lab's document. Keep the source time and every
// track independent of the game menu location; zero denotes a library take.
const $ = id => document.getElementById(id);

export function refreshSlots(actions, current) {
  current.body ??= current.capture?.mode==='upper'?'upper':'full';
  $('bodyMode').value=current.body;
  const select = $('binding');
  const slots = new Map(actions.filter(a => a.slot).map(a => [a.slot, a]));
  const missing = [];
  select.replaceChildren(new Option('备选动作', 0));
  for (let n = 1; n <= slotCount; n++) {
    const assigned = slots.get(n);
    if (!assigned) missing.push(n);
    select.add(new Option(n + ' · ' + (assigned?.name || '空槽'), n));
  }
  select.value = current.slot || 0;
  $('workspaceLabel').textContent = '表情槽位 ' + slots.size + ' / ' + slotCount;
  $('bindingNote').textContent = (missing.length
    ? '导出前请补齐 ' + missing.join('、') + ' 号槽。'
    : '仅导出携带的九个动作。') +
    (Array.from(current.name).length>10?'游戏菜单显示前十个字。':'') +
    (current.body==='full'?'全身模式包含躯干、髋、膝、脚踝和脚趾。':'仅上身模式保留游戏步态。');
  $('duration').disabled = false;
}

export function assignSlot(actions, current, slot, remember, changed, refresh) {
  const previous = current.slot || 0;
  if (slot === previous) return;
  const displaced = slot && actions.find(a => a.slot === slot);
  if (displaced) {
    const target = previous ? '移至 ' + previous + ' 号槽' : '保留为备选动作';
    if (!confirm('将「' + current.name + '」放入 ' + slot + ' 号槽，原动作「' +
                 displaced.name + '」' + target + '？')) {
      $('binding').value = previous;
      return;
    }
  }
  remember();
  if (displaced) displaced.slot = previous;
  current.slot = slot;
  changed();
  refresh();
}
