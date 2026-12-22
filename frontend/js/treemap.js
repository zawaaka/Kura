// Карта на «Комбайне»: вложенные блоки (папка в папке). Данные: api.tree(path).
let menuPath = '', menuSafety = '';

const MAX_DEPTH = 2, MIN_BLOCK = 18;

// Складывает блоки в общий фрагмент: в DOM он попадает за одну вставку
function drawBlocks(frag, node, x, y, w, h, depth) {
  if (w < MIN_BLOCK || h < MIN_BLOCK) return;
  const items = (node.children || []).filter(c => c.size > 0);
  const rest = node.size - items.reduce((s, c) => s + c.size, 0);
  if (rest > node.size * 0.003) items.push({name: 'файлы и мелочь', size: rest});
  items.sort((a, b) => b.size - a.size);
  if (!items.length) return;
  squarify(items, x, y, w, h).forEach((r, i) => {
    if (r.w < MIN_BLOCK || r.h < MIN_BLOCK) return;
    const nested = depth + 1 < MAX_DEPTH && r.children?.length && r.w > 70 && r.h > 56;
    const el = document.createElement(r.path ? 'button' : 'div');
    el.className = `absolute flex flex-col ${nested ? 'justify-start' : 'justify-center'} overflow-hidden rounded text-left text-xs text-white`;
    const color = r.path ? `hsl(240 7% ${17 + depth * 6 + (i % 3) * 2}%)` : '#1c1c21';
    el.style.cssText = `left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px;background:${color};border:1px solid #0e0e11`;
    el.title = `${r.path || r.name} · ${size(r.size)}`;
    if (r.path) {
      el.classList.add('hover:brightness-125');
      el.classList.toggle('sel', r.path === pick?.path);
      Object.assign(el.dataset, {path: r.path, size: r.size, name: r.name, safety: r.safety || ''});
    }
    if (nested) el.innerHTML = `<span class="block truncate px-1.5 leading-5"><b>${esc(r.name)}</b> · ${size(r.size)}</span>`;
    else if (r.w > 54 && r.h > 34) el.innerHTML = `<span class="block truncate px-1.5 font-semibold">${esc(r.name)}</span><span class="block truncate px-1.5 opacity-70">${size(r.size)}</span>`;
    else if (r.w > 54) el.innerHTML = `<span class="block truncate px-1 leading-4">${esc(r.name)}</span>`;
    frag.append(el);
    if (nested) drawBlocks(frag, r, r.x + 3, r.y + 21, r.w - 6, r.h - 24, depth + 1);
  });
}

// Раскладывает элементы (по убыванию size) в прямоугольник, стараясь держать блоки квадратными
function squarify(items, x, y, w, h) {
  const k = w * h / items.reduce((s, i) => s + i.size, 0), out = [];
  let i = 0;
  while (i < items.length) {
    const side = Math.min(w, h), first = items[i].size * k;
    let sum = 0, worst = Infinity, n = i;
    for (; n < items.length; n++) {
      const a = items[n].size * k, s = sum + a;
      const next = Math.max(side * side * first / (s * s), s * s / (side * side * a));
      if (next > worst) break;
      sum = s; worst = next;
    }
    const thick = sum / side;
    let off = 0;
    for (; i < n; i++) {
      const len = items[i].size * k / thick;
      out.push(w >= h ? {...items[i], x, y: y + off, w: thick, h: len}
                      : {...items[i], x: x + off, y, w: len, h: thick});
      off += len;
    }
    if (w >= h) { x += thick; w -= thick } else { y += thick; h -= thick }
  }
  return out;
}

// Деревья, уже полученные от Python. Сбрасываются, когда меняется data (скан, удаление, другой диск)
const treeCache = new Map(), asked = new Set();
let cacheOwner, mapFrame = 0;

const hasNested = n => !!n?.children?.some(c => c.children?.length);

function remembering(n, depth) {
  if (n.path && !hasNested(treeCache.get(n.path))) treeCache.set(n.path, n);
  if (depth < MAX_DEPTH) n.children?.forEach(c => remembering(c, depth + 1));
}

function renderTreemap(node) {
  $('menu').classList.add('hidden');
  cancelAnimationFrame(mapFrame);  // несколько вызовов подряд дают одну отрисовку
  mapFrame = requestAnimationFrame(() => paintMap(node));
}

function paintMap(node) {
  if ($('combine').classList.contains('hidden')) return;
  if (data !== cacheOwner) { treeCache.clear(); asked.clear(); cacheOwner = data; }
  const cached = node && treeCache.get(node.path);
  const tree = hasNested(cached) ? cached : hasNested(node) ? node : cached || node;
  const box = $('mapBox');
  if (!tree) {
    box.innerHTML = '<p class="p-4 text-sm text-mute">Карта появится после сканирования</p>';
    return;
  }
  const frag = document.createDocumentFragment();
  drawBlocks(frag, tree, 0, 0, box.clientWidth, box.clientHeight, 0);
  box.replaceChildren(frag);
  // Первый уровень уже на экране; второй запрашиваем только если его нет в памяти
  if (!scanning && !hasNested(tree) && !asked.has(tree.path)) loadTree(tree.path);
}

async function loadTree(path) {
  const owner = data;
  asked.add(path);
  try {
    await bridge;
    const tree = await pywebview.api.tree(path);
    if (owner !== data) return;
    if (!tree) return void asked.delete(path);
    remembering(tree, 0);
    treeCache.set(path, tree);
    if (stack.at(-1)?.path === path) renderTreemap(stack.at(-1));
  } catch (e) {
    asked.delete(path);
    console.error(e);
  }
}

// Прежнее имя оставлено для вызовов из других модулей
function renderMap() { renderTreemap(stack.at(-1)) }

const blockItem = b => ({path: b.dataset.path, name: b.dataset.name, size: +b.dataset.size, safety: b.dataset.safety});

document.addEventListener('click', e => {
  const menu = e.target.closest('[data-menu]')?.dataset.menu;
  $('menu').classList.add('hidden');
  if (menu === 'reveal') pywebview.api.reveal(menuPath);
  if (menu === 'copy') navigator.clipboard.writeText(menuPath).then(() => toast('Путь скопирован'), () => toast(menuPath));
  if (menu === 'trash') {
    const block = [...document.querySelectorAll('#mapBox [data-path]')].find(b => b.dataset.path === menuPath);
    moveToTrash([{path: menuPath, safety: menuSafety}], block);
  }
  const block = e.target.closest('#mapBox [data-path]');
  // count есть только у папок из списка
  if (block) select(stack.at(-1).children.find(x => x.path === block.dataset.path) || blockItem(block));
});

document.addEventListener('contextmenu', e => {
  const block = e.target.closest('#mapBox [data-path]');
  if (!block) return;
  e.preventDefault();
  menuPath = block.dataset.path;
  menuSafety = block.dataset.safety;
  const m = $('menu');
  let del = m.querySelector('[data-menu="trash"]');
  if (!del) {  // пункт добавляется к готовому меню из index.html
    del = m.querySelector('[data-menu]').cloneNode(false);
    del.dataset.menu = 'trash';
    del.textContent = 'В Корзину';
    m.append(del);
  }
  del.disabled = menuSafety === 'system';
  del.classList.toggle('opacity-40', del.disabled);
  del.title = del.disabled ? 'Системная папка: удаление заблокировано' : '';
  m.classList.remove('hidden');
  m.style.left = Math.min(e.clientX, innerWidth - m.offsetWidth - 8) + 'px';
  m.style.top = Math.min(e.clientY, innerHeight - m.offsetHeight - 8) + 'px';
});
window.addEventListener('resize', renderMap);
