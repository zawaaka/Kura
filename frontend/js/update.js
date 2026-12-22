// Плашка «Доступна новая версия» в верхней панели
window.addEventListener('pywebviewready', async () => {
  const badge = document.getElementById('updateBadge');
  const info = await pywebview.api.check_update();
  if (!info || !info.ok || !info.new) return;
  const label = `Доступна версия v${info.version} — Обновить`;
  badge.textContent = label;  // textContent: HTML из ответа не исполняется
  badge.classList.remove('hidden');
  badge.onclick = async () => {
    if (!info.auto) return pywebview.api.open_release(info.page);
    badge.disabled = true;
    badge.textContent = 'Скачиваю обновление…';
    let res;
    try { res = await pywebview.api.install_update(info.url); }
    catch (e) { res = { ok: false, msg: 'Не вышло обновиться' }; }
    if (res.ok) { badge.textContent = 'Перезапускаю…'; return; }
    badge.disabled = false;
    badge.textContent = label;
    toast(res.msg);
  };
});
