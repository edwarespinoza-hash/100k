import './style.css'

// ── Catálogo completo ─────────────────────────────────────────────────
const ALL_BOOKIES = [
  '1xbet', '888sport', 'bet365', 'betway', 'betfair', 'bwin',
  'betano', 'betcris', 'codere', 'coolbet', 'ecuabet', 'lsbet',
  'meridianbet', 'mozzart', 'novibet', 'pinnacle', 'pokerstars',
  'retabet', 'rivalo', 'stake', 'sportium', 'winamax',
  'william hill', 'yajuego', 'golden palace', 'apuestatotal',
  'doradobet', 'fortunejack', 'betfury', 'tonybet', '20bet',
  'ivibet', 'duelbits', 'unibet', 'olimpo.bet', 'rushbet',
  'betplay', 'betwarrior', 'vbet', 'pentagol', 'betsson',
  'betsafe', 'inkabet', 'totogaming', 'ganaexpress', 'tinbet',
]

// ── Nomenclatura ──────────────────────────────────────────────────────
interface NomEntry {
  category: string   // e.g. "3.TOTAL OVER / TOTAL UNDER"
  short: string   // short label shown in the tag
  cssClass: string   // color class
  description: string // full description on tooltip
}

// prefix → css color class mapping
const CAT_CLASS: Record<string, string> = {
  '1.resultado': 'nom-result',
  '2.doble': 'nom-double',
  '3.total': 'nom-total',
  '3.1': 'nom-total',
  '3.2': 'nom-total',
  '3.3': 'nom-total',
  '4.': 'nom-handicap',
  '5.both': 'nom-both',
  '6.par': 'nom-other',
  '7.juegos': 'nom-set',
  '8.set': 'nom-set',
  '9.en tiempos': 'nom-time',
  '10.marcador': 'nom-anomaly',
}

function catClass(category: string): string {
  const c = category.toLowerCase()
  for (const prefix of Object.keys(CAT_CLASS))
    if (c.startsWith(prefix)) return CAT_CLASS[prefix]
  return 'nom-other'
}

function shortCat(category: string): string {
  // Strip the numeric prefix "3.TOTAL OVER / TOTAL UNDER" → "TOTAL O/U"
  const clean = category.replace(/^\d+\.\d*\s*/, '').replace(/^\d+\.\s*/, '')
  // Abbreviate
  return clean
    .replace('TOTAL OVER / TOTAL UNDER', 'TOTAL O/U')
    .replace('RESULTADO FINAL', 'RESULTADO')
    .replace('DOBLE OPORTUNIDAD', 'DOBLE OP.')
    .replace('BOTH THE SCORE / AMBOS EQUIPOS MARCAN', 'BTTS')
    .replace('EN TIEMPOS DEL EVENTO', 'PERIODO')
    .replace('JUEGOS POR SET Y SET T', 'JUEGO/SET')
    .replace('SET TOTAL', 'SET')
    .replace('PAR/IMPAR', 'PAR/IMPAR')
    .replace('MARCADOR EXACTO EN SETS (ANOMAL\u00CDAS DEL ESC\u00C1NER)', 'SETS ANOMAL\u00CDA')
    .substring(0, 18)
}

// Flat index built from the JSON
const nomenclatureIndex: Map<string, NomEntry> = new Map()

async function loadNomenclature() {
  try {
    const res = await fetch('/nomenclatura.json')
    const data = await res.json()
    flattenNomenclature(data, '')
  } catch (e) {
    console.warn('[Nom] No se pudo cargar nomenclatura.json', e)
  }
}

function flattenNomenclature(obj: Record<string, unknown>, catPath: string) {
  for (const [key, value] of Object.entries(obj)) {
    if (typeof value === 'string') {
      // Terminal entry: key → description
      const entry: NomEntry = {
        category: catPath,
        short: shortCat(catPath),
        cssClass: catClass(catPath),
        description: value,
      }
      nomenclatureIndex.set(key.trim().toLowerCase(), entry)
    } else if (typeof value === 'object' && value !== null) {
      flattenNomenclature(
        value as Record<string, unknown>,
        catPath ? `${catPath} › ${key}` : key
      )
    }
  }
}

// Normaliza para comparación tolerante:
// "team1 win" → "team 1 win",  colapsa espacios, lowercase
function normKey(s: string): string {
  return s.trim().toLowerCase()
    .replace(/team\s*(\d)/g, 'team $1')
    .replace(/\s+/g, ' ')
}

// Fuzzy market lookup: match by prefix before '('
function lookupMarket(market: string): NomEntry | null {
  if (!market) return null
  const m = normKey(market)

  // 1. Exact normalized match
  for (const [key, entry] of nomenclatureIndex) {
    if (normKey(key) === m) return entry
  }

  // 2. Prefix match: "TO(147.5)" → prefix "to"
  const parenIdx = m.indexOf('(')
  const prefix = parenIdx >= 0 ? m.slice(0, parenIdx) : m
  const hasForTeam = m.includes('for team')

  // First pass: same prefix + same forTeam flag
  for (const [key, entry] of nomenclatureIndex) {
    const nk = normKey(key)
    const kp = nk.indexOf('(') >= 0 ? nk.slice(0, nk.indexOf('(')) : nk
    if (kp === prefix && nk.includes('for team') === hasForTeam) return entry
  }

  // Second pass: same prefix, ignore forTeam
  for (const [key, entry] of nomenclatureIndex) {
    const nk = normKey(key)
    const kp = nk.indexOf('(') >= 0 ? nk.slice(0, nk.indexOf('(')) : nk
    if (kp === prefix) return entry
  }

  return null
}

const DEFAULT_ACTIVE = new Set(['pinnacle', 'tinbet', 'bet365', 'betano'])
let activeBookies: Set<string> = new Set(DEFAULT_ACTIVE)

let reservedItems: Item[] = []
try {
  const stored = localStorage.getItem('tmoney_reserved')
  if (stored) {
    reservedItems = JSON.parse(stored)
  }
} catch (e) {
  console.warn("Error leyendo reservedItems de localStorage", e)
}
function renderReserved() {
  const grid = document.getElementById('grid-reserved')!
  const badge = document.getElementById('reserved-badge')!
  grid.innerHTML = ''

  for (let i = 0; i < 6; i++) {
    const slot = document.createElement('div')
    slot.className = 'slot'
    if (i < reservedItems.length) {
      slot.appendChild(buildCard(reservedItems[i], true))
    } else {
      slot.classList.add('empty')
    }
    grid.appendChild(slot)
  }
  badge.textContent = `${reservedItems.length} / 6`
}

let highlightRules: Array<{ casas: string[], deporte: string }> = []
let analyzedIds: Set<string> = new Set()
async function loadHighlightRules() {
  try {
    const res = await fetch('/highlight_rules.json')
    if (res.ok) highlightRules = await res.json()
  } catch (e) {
    console.warn('[Rules] No se pudieron cargar las reglas de resaltado', e)
  }
}

// ── Tipos reales del JSON de T-Money ─────────────────────────────────
interface Section {
  book_name: string; event_name: string; league_name: string
  market: string; odds: string; arrowClass: string; score: string
}
interface Header {
  percent: string; percent_color: string; sportName: string
  middle_value: string; time: string
}
interface Item { header: Header; sections: Section[]; id_oportunidad?: string }
interface Payload { ts: number; channel: string; items: Item[] }

// ── Estado de cada sección ────────────────────────────────────────────
type SectionId = 'live' | 'prematch'

interface SectionState {
  snapItems: Item[]                      // último snapshot completo
  slotKeys: (string | null)[]           // key ocupa slot i, o null
  itemMap: Map<string, Item>           // key → Item
  gridEl: HTMLElement
  badgeEl: HTMLElement
  maxSlots: number
}

const sections: Record<SectionId, SectionState> = {
  live: {
    snapItems: [], slotKeys: [],
    itemMap: new Map(), gridEl: null!, badgeEl: null!, maxSlots: Infinity
  },
}

// ── DOM ───────────────────────────────────────────────────────────────
const wsDot = document.getElementById('ws-dot')!
const cntLiveEl = document.getElementById('cnt-live')!
const activeBadge = document.getElementById('active-count-badge')!
const checklistEl = document.getElementById('bookie-checklist')!

// ── Init grids ────────────────────────────────────────────────────────
function initSection(id: SectionId) {
  if (id === 'prematch') return
  const st = sections[id]
  st.gridEl = document.getElementById('grid-live')!
  st.badgeEl = document.getElementById('live-badge')!
  st.gridEl.innerHTML = ''

  const initialSlots = 60
  st.slotKeys = new Array(initialSlots).fill(null)

  for (let i = 0; i < initialSlots; i++) {
    const slot = document.createElement('div')
    slot.className = 'slot empty'
    slot.id = `${id}-slot-${i}`
    st.gridEl.appendChild(slot)
  }
}

function ensureSlotExists(id: SectionId, idx: number) {
  const st = sections[id]
  for (let i = 0; i <= idx; i++) {
    const elId = `${id}-slot-${i}`
    if (!document.getElementById(elId)) {
      const slot = document.createElement('div')
      slot.className = 'slot empty'
      slot.id = elId
      st.gridEl.appendChild(slot)
      if (st.slotKeys[i] === undefined) st.slotKeys[i] = null
    }
  }
}

function setSlotCard(id: SectionId, i: number, item: Item) {
  ensureSlotExists(id, i)
  const el = document.getElementById(`${id}-slot-${i}`)!
  el.className = 'slot'
  el.innerHTML = ''
  el.appendChild(buildCard(item))
}

function clearSlot(id: SectionId, i: number) {
  const el = document.getElementById(`${id}-slot-${i}`)
  if (el) {
    el.className = 'slot empty'
    el.innerHTML = ''
  }
}

// ── Reconciler por sección ────────────────────────────────────────────
function reconcileSection(id: SectionId) {
  const st = sections[id]

  // Construir mapa de surebets visibles (filtradas)
  const visible = new Map<string, Item>()
  for (const item of st.snapItems) {
    if (!passesFilter(item)) continue
    const k = itemKey(id, item)
    visible.set(k, item)
  }

  // 1. Expirar slots cuya surebet ya no existe
  for (let i = 0; i < st.slotKeys.length; i++) {
    const k = st.slotKeys[i]
    if (k !== null && !visible.has(k)) {
      st.slotKeys[i] = null
      st.itemMap.delete(k)
      clearSlot(id, i)
    }
  }

  // 2. Actualizar slots existentes si la data cambió (cuotas, etc)
  for (let i = 0; i < st.slotKeys.length; i++) {
    const k = st.slotKeys[i]
    if (k !== null && visible.has(k)) {
      const newItem = visible.get(k)!
      const oldItem = st.itemMap.get(k)
      
      if (!oldItem || JSON.stringify(oldItem) !== JSON.stringify(newItem)) {
        st.itemMap.set(k, newItem)
        const el = document.getElementById(`${id}-slot-${i}`)
        if (el && el.querySelector('.sb-card')) {
          updateCard(el.querySelector('.sb-card') as HTMLElement, newItem)
        } else {
          setSlotCard(id, i, newItem)
        }
      }
    }
  }

  // 3. Agregar nuevas al primer hueco libre o expandir si no hay límites
  for (const [key, item] of visible) {
    if (st.itemMap.has(key)) continue     // ya en un slot, no mover
    let emptyIdx = st.slotKeys.indexOf(null)

    if (emptyIdx === -1) {
      if (st.slotKeys.length < st.maxSlots) {
        emptyIdx = st.slotKeys.length // Agregar nuevo slot al final
      } else {
        break // Se alcanzó el límite máximo (e.g. 60 en live)
      }
    }

    st.slotKeys[emptyIdx] = key
    st.itemMap.set(key, item)
    setSlotCard(id, emptyIdx, item)
  }

  // Badge
  const occupied = st.slotKeys.filter(k => k !== null).length
  const limitStr = st.maxSlots === Infinity ? '∞' : st.maxSlots.toString()
  st.badgeEl.textContent = `${occupied} / ${limitStr}`
}

// ── Filter ────────────────────────────────────────────────────────────
function passesFilter(item: Item): boolean {
  const b1 = item.sections[0]?.book_name?.trim().toLowerCase() ?? ''
  const b2 = item.sections[1]?.book_name?.trim().toLowerCase() ?? ''
  return activeBookies.has(b1) && activeBookies.has(b2)
}

function applyFilterAll() {
  reconcileSection('live')
}

// ── Stable item key (usa id_oportunidad si está disponible) ──────────
function itemKey(ch: SectionId, item: Item): string {
  if (item.id_oportunidad) return `${ch}|${item.id_oportunidad}`
  const s = item.sections
  return `${ch}|${s[0]?.book_name}|${s[0]?.event_name}|${s[0]?.market}|${s[1]?.book_name}|${s[1]?.market}`
}

// ── Bookie color ──────────────────────────────────────────────────────
const BOOKIE_CLS: Record<string, string> = {
  betano: 'b-betano', bet365: 'b-bet365', pinnacle: 'b-pinnacle',
  '1xbet': 'b-1xbet', coolbet: 'b-coolbet', betway: 'b-betway',
  'william hill': 'b-william', unibet: 'b-unibet',
  '888sport': 'b-888sport', betcris: 'b-betcris', bwin: 'b-bwin',
  codere: 'b-codere',
}
function bookieCls(name: string): string {
  const k = name.toLowerCase()
  for (const key of Object.keys(BOOKIE_CLS))
    if (k.includes(key)) return BOOKIE_CLS[key]
  return 'b-default'
}

// ── Build card ────────────────────────────────────────────────────────
function buildCard(item: Item, isReserved: boolean = false): HTMLElement {
  const h = item.header
  const card = document.createElement('div')
  card.className = 'sb-card'

  const b1 = item.sections[0]?.book_name?.toLowerCase() || ''
  const b2 = item.sections[1]?.book_name?.toLowerCase() || ''
  const sport = item.header.sportName?.toLowerCase() || ''

  let isHighlighted = false
  for (const rule of highlightRules) {
    const rCasas = rule.casas.map((c: string) => c.toLowerCase())
    if (rCasas.includes(b1) && rCasas.includes(b2) && rule.deporte.toLowerCase() === sport) {
      isHighlighted = true
      break
    }
  }

  if (isHighlighted) {
    if (item.id_oportunidad && analyzedIds.has(item.id_oportunidad)) {
      card.classList.add('analyzed-card')
    } else {
      card.classList.add('highlighted-card')
    }
  }

  const head = document.createElement('div')
  head.className = 'sb-head'

  if (isReserved) {
    head.innerHTML = `
      <span class="sb-profit ${h.percent_color === 'grey' ? 'grey' : ''}">${h.percent}</span>
      <span class="sb-sport">${h.sportName}</span>
      ${h.middle_value ? `<span class="sb-mid">${h.middle_value}</span>` : ''}
      <span class="sb-code" style="font-size:0.7rem; color:#a855f7; margin-left:4px; font-weight:600; font-family:monospace;" title="Código Único de Oportunidad">${item.id_oportunidad || ''}</span>
      <span class="sb-time">⏱ ${h.time || '—'}</span>
      <button class="btn-start" title="Iniciar análisis en Pinnacle" style="margin-left: auto; background: #059669; color: white; border: none; border-radius: 4px; padding: 2px 8px; font-size: 0.7rem; font-weight: 600; cursor: pointer;">Iniciar</button>
      <button class="btn-remove" title="Quitar de análisis">Eliminar</button>
    `
    const btnStart = head.querySelector('.btn-start') as HTMLButtonElement
    btnStart.onclick = () => {
      if (!item.id_oportunidad) {
        alert('Error: id_oportunidad no encontrado.')
        return
      }
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        alert('Error: WebSocket desconectado.')
        return
      }
      ws.send(JSON.stringify({ action: 'analyze', id_oportunidad: item.id_oportunidad, payload: item, click_ts: Date.now() }))
      btnStart.textContent = 'Iniciado ✓'
      btnStart.disabled = true
      setTimeout(() => { btnStart.textContent = 'Iniciar'; btnStart.disabled = false }, 2000)
    }

    const btnRemove = head.querySelector('.btn-remove') as HTMLButtonElement
    btnRemove.onclick = () => {
      reservedItems = reservedItems.filter(i => i.id_oportunidad !== item.id_oportunidad)
      localStorage.setItem('tmoney_reserved', JSON.stringify(reservedItems))
      renderReserved()
    }
  } else {
    head.innerHTML = `
      <span class="sb-profit ${h.percent_color === 'grey' ? 'grey' : ''}">${h.percent}</span>
      <span class="sb-sport">${h.sportName}</span>
      ${h.middle_value ? `<span class="sb-mid">${h.middle_value}</span>` : ''}
      <span class="sb-code" style="font-size:0.7rem; color:#a855f7; margin-left:4px; font-weight:600; font-family:monospace;" title="Código Único de Oportunidad">${item.id_oportunidad || ''}</span>
      <span class="sb-time">⏱ ${h.time || '—'}</span>
      <button class="btn-analyze" title="Fijar en sección de análisis">Analizar</button>
    `
    const btnAnalyze = head.querySelector('.btn-analyze') as HTMLButtonElement
    btnAnalyze.onclick = () => {
      if (!item.id_oportunidad) {
        alert('Error: id_oportunidad no encontrado. Por favor recarga la página.')
        return
      }

      if (!reservedItems.some(i => i.id_oportunidad === item.id_oportunidad)) {
        if (reservedItems.length >= 6) reservedItems.pop() // Mantener max 6 eliminando la más vieja
        reservedItems.unshift(item)
        localStorage.setItem('tmoney_reserved', JSON.stringify(reservedItems))
        renderReserved()
      }

      btnAnalyze.textContent = 'Fijado ✓'
      btnAnalyze.style.background = '#059669'
      setTimeout(() => { btnAnalyze.textContent = 'Analizar'; btnAnalyze.style.background = '' }, 1500)
    }
  }
  card.appendChild(head)

  for (const sec of item.sections) {
    const up = sec.arrowClass?.includes('up')
    const down = sec.arrowClass?.includes('down')
    const nom = lookupMarket(sec.market)
    const row = document.createElement('div')
    row.className = 'sb-section'
    row.innerHTML = `
      <span class="bookie-name ${bookieCls(sec.book_name)}">${sec.book_name}</span>
      <div class="ev-info">
        <span class="ev-name" title="${sec.event_name}">${sec.event_name}</span>
        <span class="ev-league">${sec.league_name}</span>
      </div>
      <div class="sb-market-wrap">
        <span class="sb-market">${sec.market}</span>
        ${nom
        ? `<span class="nom-tag ${nom.cssClass}" title="${nom.description}">${nom.short}</span>`
        : `<span class="nom-tag nom-unknown" title="Mercado no identificado en Nomenclatura.json">&#x26A0; SIN TIPO</span>`
      }
      </div>
      <div class="odds-box">
        <span class="odds-val">${sec.odds}</span>
        ${up ? '<span class="arr up">&#x25B2;</span>' : down ? '<span class="arr down">&#x25BC;</span>' : ''}
      </div>
    `
    card.appendChild(row)
  }
  return card
}

function updateCard(card: HTMLElement, item: Item) {
  const h = item.header;
  const profitEl = card.querySelector('.sb-profit');
  if (profitEl && profitEl.textContent !== h.percent) {
    profitEl.textContent = h.percent;
    profitEl.className = `sb-profit ${h.percent_color === 'grey' ? 'grey' : ''}`;
  }
  const midEl = card.querySelector('.sb-mid');
  if (midEl && h.middle_value) {
    if (midEl.textContent !== h.middle_value) midEl.textContent = h.middle_value;
  }
  const timeEl = card.querySelector('.sb-time');
  if (timeEl && timeEl.textContent !== `⏱ ${h.time || '—'}`) {
    timeEl.textContent = `⏱ ${h.time || '—'}`;
  }

  const sections = card.querySelectorAll('.sb-section');
  for (let i = 0; i < sections.length; i++) {
    const sec = item.sections[i];
    if (!sec) continue;
    const row = sections[i];
    
    const oddsEl = row.querySelector('.odds-val');
    if (oddsEl && oddsEl.textContent !== String(sec.odds)) {
      oddsEl.textContent = String(sec.odds);
    }
    
    const up = sec.arrowClass?.includes('up');
    const down = sec.arrowClass?.includes('down');
    let arrHtml = up ? '<span class="arr up">&#x25B2;</span>' : down ? '<span class="arr down">&#x25BC;</span>' : '';
    const oddsBox = row.querySelector('.odds-box');
    if (oddsBox) {
        const existingArr = oddsBox.querySelector('.arr');
        if (!existingArr && arrHtml) {
            oddsBox.insertAdjacentHTML('beforeend', arrHtml);
        } else if (existingArr && !arrHtml) {
            existingArr.remove();
        } else if (existingArr && arrHtml && existingArr.outerHTML !== arrHtml) {
            existingArr.outerHTML = arrHtml;
        }
    }
  }
}

// ── Ingest snapshot ───────────────────────────────────────────────────
function ingestSnapshot(p: Payload) {
  if (p.channel !== 'live') return;
  sections.live.snapItems = p.items ?? []

  // Actualizar contadores del header
  cntLiveEl.textContent = String(sections.live.snapItems.length)

  reconcileSection('live')
}

// ── Checklist ─────────────────────────────────────────────────────────
function buildChecklist() {
  checklistEl.innerHTML = ''

  const allRow = document.createElement('div')
  allRow.style.cssText = 'display:flex;gap:6px;padding:4px 8px 6px;border-bottom:1px solid #334155;margin-bottom:4px'
  const btnAll = mkBtn('Todas')
  const btnNone = mkBtn('Ninguna')
  const btnClearStudy = mkBtn('Reiniciar Estudio')

  btnAll.onclick = () => { activeBookies = new Set(ALL_BOOKIES); syncChecks(); applyFilterAll() }
  btnNone.onclick = () => { activeBookies = new Set(); syncChecks(); applyFilterAll() }

  btnClearStudy.style.background = '#7f1d1d'
  btnClearStudy.style.color = '#fecaca'
  btnClearStudy.onclick = () => {
    if (confirm('¿Seguro que deseas borrar TODA la carpeta study_data y reiniciar la recolección desde cero?')) {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ action: 'clear_study' }))
      } else {
        alert('Error: WebSocket desconectado.')
      }
    }
  }

  allRow.appendChild(btnAll)
  allRow.appendChild(btnNone)
  allRow.appendChild(btnClearStudy)
  checklistEl.appendChild(allRow)

  for (const name of ALL_BOOKIES) {
    const label = document.createElement('label')
    label.className = 'ck-row'
    const cb = document.createElement('input')
    cb.type = 'checkbox'; cb.dataset.bookie = name; cb.checked = activeBookies.has(name)
    cb.addEventListener('change', () => {
      if (cb.checked) activeBookies.add(name); else activeBookies.delete(name)
      updateBadge(); applyFilterAll()
    })
    label.appendChild(cb)
    label.appendChild(document.createTextNode(name))
    checklistEl.appendChild(label)
  }
  updateBadge()
}

function mkBtn(txt: string): HTMLButtonElement {
  const b = document.createElement('button')
  b.textContent = txt
  b.style.cssText = 'flex:1;background:#334155;border:none;color:#93c5fd;border-radius:4px;padding:3px 0;font-size:0.72rem;cursor:pointer;font-weight:600'
  return b
}

function syncChecks() {
  checklistEl.querySelectorAll<HTMLInputElement>('input[data-bookie]').forEach(
    cb => { cb.checked = activeBookies.has(cb.dataset.bookie!) }
  )
  updateBadge()
}

function updateBadge() {
  activeBadge.textContent = `${activeBookies.size} activas`
}

const btnPauseStudy = document.getElementById('btn-pause-study') as HTMLButtonElement;
const btnAutoMode = document.getElementById('btn-auto-mode') as HTMLButtonElement;
const btnResetStats = document.getElementById('btn-reset-stats') as HTMLButtonElement;
const btnResults = document.getElementById('btn-results') as HTMLButtonElement;
const resultsModal = document.getElementById('results-modal') as HTMLDialogElement;
const btnCloseModal = document.getElementById('btn-close-modal') as HTMLButtonElement;
const btnExportPdf = document.getElementById('btn-export-pdf') as HTMLButtonElement;
const tabBtns = document.querySelectorAll('.tab-btn');
const modalBody = document.getElementById('modal-body-content') as HTMLDivElement;

let cachedResults: any = null;
let currentTab: 'live' | 'prematch' = 'live';

btnExportPdf.onclick = () => {
  if (!cachedResults) return;
  const originalText = btnExportPdf.textContent;
  btnExportPdf.textContent = '⏳ Preparando...';
  btnExportPdf.disabled = true;

  // Cleanup si hubiera alguno anterior
  const existing = document.getElementById('print-container');
  if (existing) existing.remove();
  const existingOverlay = document.getElementById('pdf-overlay');
  if (existingOverlay) existingOverlay.remove();

  const overlay = document.createElement('div');
  overlay.id = 'pdf-overlay';
  overlay.style.position = 'fixed';
  overlay.style.top = '0';
  overlay.style.left = '0';
  overlay.style.width = '100vw';
  overlay.style.height = '100vh';
  overlay.style.background = 'white';
  overlay.style.zIndex = '999999';
  overlay.style.display = 'flex';
  overlay.style.alignItems = 'center';
  overlay.style.justifyContent = 'center';
  overlay.innerHTML = `<h2 style="color:#2563eb; font-family: 'Inter', sans-serif;">⏳ Preparando documento. La ventana de impresión se abrirá en breve...</h2>`;
  document.body.appendChild(overlay);

  const pdfContainer = document.createElement('div');
  pdfContainer.id = 'print-container';
  pdfContainer.style.width = '1000px';
  pdfContainer.style.margin = '0 auto';
  pdfContainer.style.background = '#ffffff';
  pdfContainer.style.padding = '40px';
  pdfContainer.style.color = '#1e293b';
  pdfContainer.style.fontFamily = "'Inter', sans-serif";
  pdfContainer.style.position = 'absolute';
  pdfContainer.style.top = '0';
  pdfContainer.style.left = '0';
  pdfContainer.style.zIndex = '999998';

  pdfContainer.innerHTML = `
    <h1 style="text-align:center;margin-bottom:30px;color:#0f172a;font-size:2rem;border-bottom:2px solid #e2e8f0;padding-bottom:10px;">📊 Reporte Completo: Estudio T-Money</h1>
  `;

  document.body.appendChild(pdfContainer);

  let canvasCountPdf = 0;

  for (const channel of ['live', 'prematch']) {
    const channelData = cachedResults[channel];
    if (!channelData || Object.keys(channelData).length === 0) continue;

    const sectionTitle = document.createElement('h2');
    sectionTitle.style.borderBottom = '2px solid #e2e8f0';
    sectionTitle.style.paddingBottom = '10px';
    sectionTitle.style.marginTop = '40px';
    sectionTitle.style.marginBottom = '20px';
    sectionTitle.style.color = channel === 'live' ? '#ef4444' : '#3b82f6';
    sectionTitle.style.fontSize = '1.8rem';
    sectionTitle.textContent = channel.toUpperCase();
    pdfContainer.appendChild(sectionTitle);

    for (const [pair, stats] of Object.entries(channelData)) {
      const s = stats as any;
      const pairDiv = document.createElement('div');
      pairDiv.className = 'results-pair';
      pairDiv.style.marginBottom = '25px';
      pairDiv.style.pageBreakInside = 'avoid';
      pairDiv.style.background = '#f8fafc';
      pairDiv.style.border = '1px solid #e2e8f0';
      pairDiv.style.borderRadius = '8px';
      pairDiv.style.padding = '20px';

      let sportsHtml = '';
      for (const [sport, info] of Object.entries(s.sport_avg)) {
        const spData = info as { avg: number, count: number, durations: number[] };
        const canvasId = `pdf-chart-${canvasCountPdf++}`;
        sportsHtml += `
          <div style="margin-top: 15px;">
            <div style="background:white; border:1px solid #e2e8f0; border-radius:4px; padding:6px 10px; display:flex; justify-content:space-between; align-items:center; font-size:0.85rem; margin-bottom:10px;">
              <span style="font-weight:600; color:#334155; text-transform:capitalize;">${sport} <span style="color:#64748b;font-weight:400;font-size:0.75rem">(${spData.count} ev.)</span></span>
              <span style="font-weight:800; color:#0ea5e9;">${Number(spData.avg).toFixed(1)}s</span>
            </div>
            <div class="chart-container" style="background:white; border:1px solid #e2e8f0; border-radius:6px; padding:15px; height:220px; position:relative;">
              <canvas id="${canvasId}"></canvas>
            </div>
          </div>
        `;

        setTimeout(() => {
          const ctx = document.getElementById(canvasId) as HTMLCanvasElement;
          if (ctx) {
            const bins = new Array(11).fill(0);
            const labels = ['0-4s', '4-8s', '8-12s', '12-16s', '16-20s', '20-24s', '24-28s', '28-32s', '32-36s', '36-40s', '>40s'];
            for (const d of spData.durations) {
              const idx = Math.floor(d / 4);
              if (idx >= 10) bins[10]++;
              else bins[idx]++;
            }
            new Chart(ctx, {
              type: 'bar',
              data: {
                labels: labels,
                datasets: [{
                  label: 'Frecuencia', data: bins,
                  backgroundColor: channel === 'live' ? 'rgba(239, 68, 68, 0.8)' : 'rgba(59, 130, 246, 0.8)',
                  borderColor: channel === 'live' ? 'rgba(239, 68, 68, 1)' : 'rgba(59, 130, 246, 1)',
                  borderWidth: 1, borderRadius: 4
                }]
              },
              options: {
                responsive: true, maintainAspectRatio: false, animation: false,
                scales: { y: { beginAtZero: true, ticks: { precision: 0 } }, x: { grid: { display: false } } },
                plugins: { legend: { display: false } }
              }
            });
          }
        }, 50);
      }

      pairDiv.innerHTML = `
        <h3 style="margin-top:0;margin-bottom:15px;font-size:1.3rem;color:#1e293b;display:flex;align-items:center;gap:8px;"><span style="font-size:1.5rem">⚔️</span> ${pair}</h3>
        <div style="display:flex; gap:15px; margin-bottom:15px;">
          <div style="background:white; padding:12px 20px; border-radius:6px; border:1px solid #e2e8f0; flex:1; box-shadow:0 1px 3px rgba(0,0,0,0.05);">
            <span style="font-size:0.75rem; color:#64748b; text-transform:uppercase; font-weight:700; display:block; margin-bottom:4px;">Tiempo Activo Promedio</span>
            <span style="font-size:1.4rem; font-weight:800; color:#0f172a;">${Number(s.avg_all).toFixed(1)}s</span>
          </div>
          <div style="background:white; padding:12px 20px; border-radius:6px; border:1px solid #e2e8f0; flex:1; box-shadow:0 1px 3px rgba(0,0,0,0.05);">
            <span style="font-size:0.75rem; color:#64748b; text-transform:uppercase; font-weight:700; display:block; margin-bottom:4px;">Oportunidades Registradas</span>
            <span style="font-size:1.4rem; font-weight:800; color:#0f172a;">${s.durations.length}</span>
          </div>
        </div>
        <div style="font-size:0.9rem; font-weight:700; color:#64748b; margin-bottom: 8px;">DETALLE POR DEPORTE</div>
        <div>${sportsHtml}</div>
      `;
      pdfContainer.appendChild(pairDiv);
    }
  }

  // Esperar a que se dibujen los canvas, luego convertirlos a imágenes estáticas
  setTimeout(() => {
    const canvases = pdfContainer.querySelectorAll('canvas');
    canvases.forEach(canvas => {
      const img = document.createElement('img');
      img.src = canvas.toDataURL('image/png');
      img.style.width = canvas.style.width || canvas.width + 'px';
      img.style.height = canvas.style.height || canvas.height + 'px';
      img.style.maxWidth = '100%';
      canvas.parentNode?.replaceChild(img, canvas);
    });

    // Abrir ventana de impresión nativa y limpiar
    setTimeout(() => {
      window.print();

      document.body.removeChild(pdfContainer);
      document.body.removeChild(overlay);

      if (btnExportPdf) {
        btnExportPdf.textContent = originalText || '📥 Descargar PDF';
        btnExportPdf.disabled = false;
      }
    }, 200);
  }, 1200);
};

const btnTestEvent = document.getElementById('btn-test-event') as HTMLButtonElement;
if (btnTestEvent) {
  btnTestEvent.onclick = () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: 'load_test_event' }));
    } else {
      alert("WebSocket no conectado.");
    }
  };
}

btnPauseStudy.onclick = () => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ action: 'toggle_pause_study' }));
  }
};

btnAutoMode.onclick = () => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ action: 'toggle_auto_mode' }));
  }
};

if (btnResetStats) {
  btnResetStats.onclick = () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: 'reset_stats' }));
    }
  };
}

btnResults.onclick = () => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ action: 'get_results' }));
    resultsModal.showModal();
    modalBody.innerHTML = '<div style="text-align:center;padding:2rem;">Cargando resultados...</div>';
  }
};

btnCloseModal.onclick = () => resultsModal.close();

tabBtns.forEach(btn => {
  btn.addEventListener('click', (e) => {
    tabBtns.forEach(b => b.classList.remove('active'));
    const target = e.target as HTMLButtonElement;
    target.classList.add('active');
    currentTab = target.dataset.tab as 'live' | 'prematch';
    if (cachedResults) renderResults(cachedResults);
  });
});

function renderResults(data: any) {
  cachedResults = data;
  const channelData = data[currentTab];
  if (!channelData || Object.keys(channelData).length === 0) {
    modalBody.innerHTML = `<div style="text-align:center;padding:2rem;color:var(--muted)">No hay datos para ${currentTab.toUpperCase()}</div>`;
    return;
  }

  modalBody.innerHTML = '';
  let canvasCount = 0;

  for (const [pair, stats] of Object.entries(channelData)) {
    const s = stats as any;
    const pairDiv = document.createElement('div');
    pairDiv.className = 'results-pair';

    let sportsHtml = '';
    for (const [sport, info] of Object.entries(s.sport_avg)) {
      const spData = info as { avg: number, count: number, durations: number[] };
      const canvasId = `chart-${currentTab}-${canvasCount++}`;
      sportsHtml += `
        <div style="margin-top: 15px;">
          <div class="sport-tag" style="margin-bottom:10px;">
            <span class="s-name">${sport} <span style="color:var(--muted);font-weight:400;font-size:0.65rem">(${spData.count} ev.)</span></span>
            <span class="s-time">${Number(spData.avg).toFixed(1)}s</span>
          </div>
          <div class="chart-container" style="height:200px;">
            <canvas id="${canvasId}"></canvas>
          </div>
        </div>
      `;

      setTimeout(() => {
        const ctx = document.getElementById(canvasId) as HTMLCanvasElement;
        if (ctx) {
          const bins = new Array(11).fill(0);
          const labels = ['0-4s', '4-8s', '8-12s', '12-16s', '16-20s', '20-24s', '24-28s', '28-32s', '32-36s', '36-40s', '>40s'];
          for (const d of spData.durations) {
            const idx = Math.floor(d / 4);
            if (idx >= 10) bins[10]++;
            else bins[idx]++;
          }
          new Chart(ctx, {
            type: 'bar',
            data: {
              labels: labels,
              datasets: [{
                label: 'Frecuencia', data: bins,
                backgroundColor: currentTab === 'live' ? 'rgba(239, 68, 68, 0.7)' : 'rgba(59, 130, 246, 0.7)',
                borderColor: currentTab === 'live' ? 'rgba(239, 68, 68, 1)' : 'rgba(59, 130, 246, 1)',
                borderWidth: 1, borderRadius: 4
              }]
            },
            options: {
              responsive: true, maintainAspectRatio: false,
              scales: { y: { beginAtZero: true, ticks: { precision: 0 } }, x: { grid: { display: false } } },
              plugins: { legend: { display: false } }
            }
          });
        }
      }, 50);
    }

    pairDiv.innerHTML = `
      <h3><span class="pair-icon">⚔️</span> ${pair}</h3>
      <div class="results-stats">
        <div class="stat-box">
          <span class="lbl">Tiempo Activo Promedio</span>
          <span class="val">${Number(s.avg_all).toFixed(1)}s</span>
        </div>
        <div class="stat-box">
          <span class="lbl">Oportunidades Registradas</span>
          <span class="val">${s.durations.length}</span>
        </div>
      </div>
      <div style="font-size:0.8rem; font-weight:700; color:var(--muted); margin-bottom: 0.3rem;">DETALLE POR DEPORTE</div>
      <div>${sportsHtml}</div>
    `;
    modalBody.appendChild(pairDiv);
  }
}

let ws: WebSocket;
function connect() {
  const logDebug = (msg: string) => {
    let el = document.getElementById('debug-log');
    if (!el) {
      el = document.createElement('div');
      el.id = 'debug-log';
      el.style.cssText = 'position:fixed;bottom:0;left:0;right:0;height:100px;background:rgba(0,0,0,0.8);color:lime;overflow-y:auto;z-index:9999;font-family:monospace;padding:10px;font-size:12px;';
      document.body.appendChild(el);
    }
    el.innerHTML += `<div>${new Date().toLocaleTimeString()} - ${msg}</div>`;
    el.scrollTop = el.scrollHeight;
  };

  logDebug('Connecting to ws://localhost:8765');
  ws = new WebSocket('ws://localhost:8765')
  ws.onopen = () => { wsDot.className = 'ws-dot on'; logDebug('WS OPEN'); }
  ws.onmessage = (ev) => {
    try {
      const p: any = JSON.parse(ev.data)
      if (p.type === 'study_status') {
        if (p.is_paused) {
          btnPauseStudy.textContent = 'Reanudar Estudio';
          btnPauseStudy.style.background = '#059669'; // green
        } else {
          btnPauseStudy.textContent = 'Pausar Estudio';
          btnPauseStudy.style.background = '#b91c1c'; // red
        }
      } else if (p.type === 'auto_mode_status') {
        if (p.auto_mode) {
          btnAutoMode.textContent = '🤖 Auto ON';
          btnAutoMode.style.background = '#059669'; // green
        } else {
          btnAutoMode.textContent = '🖐️ Manual';
          btnAutoMode.style.background = '#6b7280'; // gray
        }
      } else if (p.type === 'study_results') {
        renderResults(p.data);
      } else if (p.type === 'study_error') {
        alert(p.message);
        if (resultsModal.open) resultsModal.close();
      } else if (p.type === 'force_reserve') {
        if (!reservedItems.some(i => i.id_oportunidad === p.item.id_oportunidad)) {
          if (reservedItems.length >= 6) reservedItems.pop();
          reservedItems.unshift(p.item);
          localStorage.setItem('tmoney_reserved', JSON.stringify(reservedItems));
          renderReserved();
        }
      } else if (p.type === 'remove_reserve') {
        const removeId = p.id_oportunidad;
        if (removeId) {
          analyzedIds.add(removeId);
          reservedItems = reservedItems.filter(i => i.id_oportunidad !== removeId);
          localStorage.setItem('tmoney_reserved', JSON.stringify(reservedItems));
          renderReserved();
          // Re-renderizar live para actualizar el color del card analizado
          reconcileSection('live');
          logDebug(`Removed from reserved (analyzed): ${removeId}`);
        }
      } else if (p.type === 'analysis_result') {
        // Modo MANUAL: el análisis terminó pero la tarjeta se mantiene visible.
        // Solo actualizamos el badge de status en la tarjeta.
        const resId = p.id_oportunidad;
        const resStatus: string = p.status || 'UNKNOWN';
        const resError: string | null = p.error || null;
        if (resId) {
          analyzedIds.add(resId);
          // Buscar la tarjeta en el grid de reservadas y añadir badge de resultado
          const grid = document.getElementById('grid-reserved')!;
          const allCards = grid.querySelectorAll('.sb-card');
          allCards.forEach(card => {
            // Identificar la tarjeta por el id_oportunidad almacenado en el item
            const slot = card.closest('.slot') as HTMLElement;
            if (!slot) return;
            const idx = Array.from(grid.children).indexOf(slot);
            const item = reservedItems[idx];
            if (item && item.id_oportunidad === resId) {
              // Quitar badges anteriores
              slot.querySelectorAll('.result-badge').forEach(b => b.remove());
              // Crear badge de resultado
              const badge = document.createElement('div');
              badge.className = 'result-badge';
              const colorMap: Record<string, string> = {
                COINCIDIO: '#059669',
                NO_COINCIDIO: '#d97706',
                ERROR: '#dc2626',
              };
              const labelMap: Record<string, string> = {
                COINCIDIO: '✓ COINCIDIÓ',
                NO_COINCIDIO: '✗ NO COINCIDIÓ',
                ERROR: '⚠ ERROR',
              };
              const bg = colorMap[resStatus] ?? '#6b7280';
              const label = labelMap[resStatus] ?? resStatus;
              badge.style.cssText = `background:${bg};color:white;font-size:0.7rem;font-weight:700;padding:3px 8px;border-radius:4px;margin:4px 0 0 0;display:inline-block;`;
              badge.textContent = label;
              if (resError) badge.title = resError;
              card.insertBefore(badge, card.firstChild);
              // Borde de color en la tarjeta
              (card as HTMLElement).style.border = `2px solid ${bg}`;
            }
          });
          // Re-habilitar el botón Iniciar si estaba desactivado
          reconcileSection('live');
          logDebug(`analysis_result (manual): ${resId} → ${resStatus}`);
        }
      } else if (p.type === 'analysis_stats') {
        const s = p.stats;
        const elTotal = document.getElementById('stat-total');
        const elCoinc = document.getElementById('stat-coincidieron');
        const elNoCoinc = document.getElementById('stat-no-coincidieron');
        const elErr = document.getElementById('stat-errores');
        if (elTotal) elTotal.textContent = String(s.total || 0);
        if (elCoinc) elCoinc.textContent = String(s.coincidieron || 0);
        if (elNoCoinc) elNoCoinc.textContent = String(s.no_coincidieron || 0);
        if (elErr) elErr.textContent = String(s.errores || 0);
        // Si es un reset (total=0), limpiar IDs analizados
        if (s.total === 0 && s.coincidieron === 0) {
          analyzedIds.clear();
          reconcileSection('live');
        }
        // Si viene con lista de IDs analizados, actualizar el set
        if (s.analyzed_ids) {
          for (const id of s.analyzed_ids) analyzedIds.add(id);
          reconcileSection('live');
        }
      } else if (p.type === 'analyzed_ids') {
        // Recibir lista completa de IDs ya analizados (al conectar)
        if (p.ids && Array.isArray(p.ids)) {
          for (const id of p.ids) analyzedIds.add(id);
          reconcileSection('live');
        }
      } else if (p.items !== undefined) {
        if (p.channel === 'live') {
          logDebug(`Received items payload: ${p.items.length} items`);
          ingestSnapshot(p as Payload);
        }
      }
    } catch (e: any) {
      logDebug(`PARSE ERROR: ${e.message}`);
    }
  }
  ws.onclose = (ev) => { wsDot.className = 'ws-dot off'; logDebug(`WS CLOSE. code=${ev.code} reason=${ev.reason}`); setTimeout(connect, 2000) }
  ws.onerror = (ev) => { logDebug(`WS ERROR fired`); ws.close(); }
}

// ── Boot (async IIFE para soportar await) ────────────────────────────
; (async () => {
  renderReserved()
  initSection('live')
  buildChecklist()
  await Promise.all([
    loadNomenclature(),
    loadHighlightRules()
  ])
  connect()
})()

