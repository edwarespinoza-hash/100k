import asyncio
import re
import time
import unicodedata
from playwright.async_api import Page
from . import pinnacle_soccer_rules
from . import pinnacle_tennis_rules
from . import pinnacle_baseball_rules

def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

class PinnacleExecutor:
    """
    Clase encargada de ejecutar las apuestas exclusivamente en la casa Pinnacle.
    Contiene todo el flujo: buscar evento, seleccionar cuota y (futuro) apostar.
    """
    
    # Mapeo de deporte → segmento URL en Pinnacle
    _SPORT_URL_MAP = {
        "soccer":   "soccer",
        "tennis":   "tennis",
        "baseball": "baseball",
    }
    
    _PREMATCH_MARKERS = {
        "hoy", "today",
        "mañana", "tomorrow",
        "lunes", "martes", "miércoles", "miercoles", "jueves",
        "viernes", "sábado", "sabado", "domingo",
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    }
    
    def __init__(self, page: Page):
        self.page = page

    @staticmethod
    def _normalize(s: str) -> str:
        """Quita tildes y normaliza ñ→n, á→a, etc. para comparación."""
        return ''.join(
            c for c in unicodedata.normalize('NFD', s)
            if unicodedata.category(c) != 'Mn'
        )

    def _tokenize_text(self, s: str) -> set[str]:
        """Tokens significativos (>= 3 chars) con normalización de acentos."""
        s = self._normalize(re.sub(r"[^\w\s]", " ", s.lower()))
        return {w for w in s.split() if len(w) >= 3}

    def _score_result(self, result_text: str, evento: str, canal: str) -> float:
        """
        Puntúa qué tan bien coincide un resultado del DOM con el evento objetivo.
        """
        r_tokens = self._tokenize_text(result_text)
        e_tokens = self._tokenize_text(evento)

        if not r_tokens or not e_tokens:
            return 0.0

        intersection = r_tokens & e_tokens
        union        = r_tokens | e_tokens
        jaccard      = len(intersection) / len(union)

        # Factor canal
        text_lower      = result_text.lower()
        has_date_marker = any(m in text_lower for m in self._PREMATCH_MARKERS)
        canal_ok = (canal == "live" and not has_date_marker) or \
                   (canal != "live" and has_date_marker)
        canal_factor = 1.3 if canal_ok else 0.6

        return min(jaccard * canal_factor, 1.0)

    async def _wait_for_page_content(self, section_name: str, timeout: float = 8.0) -> bool:
        """
        Espera hasta que el texto exacto de 'section_name' aparezca en el DOM del evento.
        Esto garantiza que los acordeones de mercado estén renderizados antes de buscarlos.
        """
        start = asyncio.get_event_loop().time()
        while asyncio.get_event_loop().time() - start < timeout:
            found = await self.page.evaluate("""
                (target) => {
                    // Buscar el texto objetivo en cualquier span o div pequeño
                    for (const el of document.querySelectorAll('span, div, button')) {
                        try {
                            const t = el.innerText?.trim() || '';
                            if (t === target || t.startsWith(target + '\\n') || t.startsWith(target + '\\r')) {
                                return true;
                            }
                        } catch(e) {}
                    }
                    return false;
                }
            """, section_name)
            elapsed = asyncio.get_event_loop().time() - start
            if found:
                log(f"[PINNACLE] Seccion '{section_name}' lista en {elapsed:.2f}s.")
                return True
            log(f"[PINNACLE][WAIT] {elapsed:.1f}s... '{section_name}' aun no en DOM.")
            await asyncio.sleep(0.4)
        log(f"[PINNACLE] Timeout {timeout}s — '{section_name}' no aparecio en el DOM.")
        return False

    async def execute(self, opp: dict) -> bool:
        """
        Flujo de ejecucion principal para Pinnacle.
        """
        import time

        canal = opp.get("canal", "live").lower()

        # Encontrar la leg de Pinnacle
        pinnacle_leg = None
        for leg_key in ("leg_1", "leg_2"):
            leg = opp.get(leg_key, {})
            if "pinnacle" in leg.get("bookie", "").lower():
                pinnacle_leg = leg
                break

        if not pinnacle_leg:
            log("[PINNACLE] No hay leg de Pinnacle en esta oportunidad.")
            return False

        keyword = pinnacle_leg.get("search_keyword", "")
        evento  = pinnacle_leg.get("evento", "")
        mercado = pinnacle_leg.get("mercado", "")
        sport   = opp.get("deporte", "").lower()
        team1, team2 = self._guess_team_names(evento)
        expected_odds = 0.0
        try:
            expected_odds = float(pinnacle_leg.get("cuota", 0.0))
        except ValueError:
            pass

        # Parsear reglas ANTES de navegar para poder usarlas en el wait
        regla = None
        if sport == "soccer":
            regla = pinnacle_soccer_rules.parse_market_rule(mercado)
            if regla:
                pinnacle_soccer_rules.apply_team_names(regla, team1, team2)
        elif sport == "tennis":
            regla = pinnacle_tennis_rules.parse_market_rule(mercado)
            if regla:
                pinnacle_tennis_rules.apply_team_names(regla, team1, team2)
        elif sport == "baseball":
            regla = pinnacle_baseball_rules.parse_market_rule(mercado)
            if regla:
                pinnacle_baseball_rules.apply_team_names(regla, team1, team2)

        if not regla:
            log(f"[PINNACLE] No hay reglas para deporte='{sport}' mercado='{mercado}'. Solo se abrira el evento.")

        # Navegar al evento
        t0 = time.time()
        nav_success = await self.radar_search(keyword, evento, canal, sport)
        log(f"[PINNACLE] Evento abierto en {time.time() - t0:.2f}s → {self.page.url}")

        if not nav_success:
            return False

        # Limpiar el betslip (Quitar todo)
        await self._clear_betslip()

        # Esperar hasta que el acordeón objetivo esté en el DOM
        if regla:
            section_name = regla["section_name"]
            page_ready = await self._wait_for_page_content(section_name, timeout=8.0)
            if not page_ready:
                log(f"[PINNACLE] La seccion '{section_name}' no aparecio. Abortando.")
                return True
            clicked = await self.execute_market_rules(regla)
            if clicked and expected_odds > 0:
                await self._verify_odds(expected_odds)
        else:
            log(f"[PINNACLE] Sin reglas — evento abierto sin interaccion de mercado.")

        return True

    async def _clear_betslip(self):
        try:
            # Primero chequear si existe
            handle = await self.page.query_selector('[data-test-id="Betslip-RemoveAllButton"]')
            if handle:
                log("[PINNACLE] Limpiando apuestas previas ('Quitar todo')...")
                await handle.click(force=True)
                await asyncio.sleep(0.3)
                
                confirm_handle = await self.page.query_selector('[data-test-id="Betslip-RemoveAllModal-ConfirmButton"]')
                if confirm_handle:
                    await confirm_handle.click(force=True)
                    log("[PINNACLE] Confirmación 'Quitar todo' aceptada.")
                    await asyncio.sleep(0.2)
        except Exception as e:
            log(f"[PINNACLE] Error al limpiar betslip: {e}")

    async def _verify_odds(self, expected_odds: float) -> bool:
        try:
            sel = '[data-test-id="SelectionDetails-Odds"]'
            handle = await self.page.wait_for_selector(sel, state="visible", timeout=3000)
            if handle:
                text = await handle.inner_text()
                text = text.strip()
                try:
                    actual_odds = float(text)
                    diff_percent = abs(actual_odds - expected_odds) / expected_odds
                    if diff_percent <= 0.01:
                        log(f"[PINNACLE] ✓ Cuota en Betslip ({actual_odds}) coincide con la capturada ({expected_odds}).")
                        return True
                    else:
                        log(f"[PINNACLE] ✗ Alerta: Cuota en Betslip ({actual_odds}) difiere >1% de la capturada ({expected_odds}).")
                        return False
                except ValueError:
                    log(f"[PINNACLE] No se pudo leer valor de cuota en betslip: '{text}'")
        except Exception as e:
            log(f"[PINNACLE] No apareció la cuota en el betslip para verificarla.")
        return False

    def _guess_team_names(self, evento: str) -> tuple[str, str]:
        # Heurística simple para adivinar los nombres de los equipos desde el string del evento
        parts = evento.split(" - ")
        if len(parts) == 2:
            return parts[0].strip(), parts[1].strip()
        parts = evento.split(" vs ")
        if len(parts) == 2:
            return parts[0].strip(), parts[1].strip()
        return "Team 1", "Team 2"

    async def _find_accordion_header(self, section_name: str):
        """
        Busca el header del acordeón usando JS puro para evitar problemas de encoding
        con caracteres acentuados en Playwright/Windows.
        Retorna el elemento Locator del div clickeable o None.
        """
        log(f"[PINNACLE][ACC] Buscando acordeón: '{section_name}'")

        handle = await self.page.evaluate_handle("""
            (targetText) => {
                // DUMP DIAGNOSTICO
                const shortSpans = [];
                for (const s of document.querySelectorAll('span')) {
                    const t = s.innerText?.trim() || '';
                    if (t.length >= 4 && t.length <= 80 && !t.includes('\\n')) {
                        shortSpans.push({ cls: (s.className||'').toString().slice(0,60), text: t });
                        if (shortSpans.length >= 40) break;
                    }
                }
                // Adjuntar dump al window para leerlo despues
                window.__pinnacle_dump = shortSpans;

                // BUSQUEDA 1: span cuyo texto sea exactamente el objetivo
                for (const span of document.querySelectorAll('span')) {
                    const t = span.innerText?.trim();
                    if (!t || t !== targetText) continue;
                    // Subir al div con clase 'collapse-title' (clase estable en Pinnacle)
                    let clickable = span.parentElement;
                    while (clickable && clickable !== document.body) {
                        const cls = clickable.className?.toString() || '';
                        if (cls.includes('collapse-title')) break;  // <- clase estable
                        if ((clickable.tagName === 'DIV' || clickable.tagName === 'BUTTON')
                            && clickable.children.length >= 1) break;
                        clickable = clickable.parentElement;
                    }
                    if (clickable) {
                        clickable.__found_via = 'span-exact';
                        return clickable;
                    }
                }

                // BUSQUEDA 2: div/button cuyo innerText empiece con el objetivo
                for (const el of document.querySelectorAll('div, button')) {
                    if (el.children.length > 10) continue;
                    const t = el.innerText?.trim();
                    if (!t) continue;
                    if (t === targetText ||
                        t.startsWith(targetText + '\\n') ||
                        t.startsWith(targetText + '\\r') ||
                        t.startsWith(targetText + ' ')) {
                        el.__found_via = 'div-startsWith';
                        return el;
                    }
                }

                // BUSQUEDA 3: Coincidencia parcial (substring) para mayor flexibilidad
                for (const span of document.querySelectorAll('span')) {
                    const t = span.innerText?.trim();
                    if (t && targetText.includes(t) && t.length > 5) {
                         let clickable = span.parentElement;
                         while (clickable && clickable !== document.body) {
                             const cls = clickable.className?.toString() || '';
                             if (cls.includes('collapse-title')) break;
                             clickable = clickable.parentElement;
                         }
                         if (clickable) {
                             clickable.__found_via = 'span-partial';
                             return clickable;
                         }
                    }
                }

                return null;
            }
        """, section_name)

        # Leer el dump de spans
        dump = await self.page.evaluate("() => window.__pinnacle_dump || []")
        log(f"[PINNACLE][ACC] DOM short-spans encontrados: {len(dump)}")
        for i, s in enumerate(dump[:25]):
            log(f"[PINNACLE][ACC]   [{i:02d}] '{s['text']}' | cls='{s['cls'][:50]}'")

        # Verificar si se encontró el elemento
        is_null = await self.page.evaluate("(el) => el === null || el === undefined", handle)
        if is_null:
            log(f"[PINNACLE][ACC] X No encontrado: '{section_name}'")
            await handle.dispose()
            return None

        via = await self.page.evaluate("(el) => el.__found_via || 'unknown'", handle)
        txt = await self.page.evaluate("(el) => el.innerText?.trim()?.slice(0,80) || ''", handle)
        log(f"[PINNACLE][ACC] OK via={via} | '{txt}'")

        # Convertir JSHandle → ElementHandle y retornar
        try:
            element = handle.as_element()
            if element:
                return element
        except Exception as e:
            log(f"[PINNACLE][ACC] Error convirtiendo handle: {e}")

        return None




    async def _ensure_expanded(self, header) -> None:
        """
        Expande el acordeón si está colapsado.
        En Pinnacle, el div padre (marketGroup) tiene data-collapsed='true/false'.
        El header clickeable tiene clase estable 'collapse-title'.
        """
        await header.scroll_into_view_if_needed()

        # Verificar data-collapsed en el padre del header
        is_collapsed = await self.page.evaluate("""
            (el) => {
                // El padre con data-collapsed indica el estado real
                let parent = el.parentElement;
                while (parent && parent !== document.body) {
                    if (parent.hasAttribute('data-collapsed')) {
                        return parent.getAttribute('data-collapsed') === 'true';
                    }
                    parent = parent.parentElement;
                }
                // Fallback: si el elemento mismo tiene data-collapsed
                if (el.hasAttribute('data-collapsed')) {
                    return el.getAttribute('data-collapsed') === 'true';
                }
                // Fallback adicional: si no tiene icono chevron rotado, asumir colapsado
                return false;  // asumir expandido si no hay data-collapsed
            }
        """, header)

        if is_collapsed:
            log("[PINNACLE] Acordeón colapsado (data-collapsed=true) — dando click...")
            await header.click(force=True)
            await asyncio.sleep(1.2)
        else:
            log("[PINNACLE] Acordeón ya expandido (data-collapsed=false).")

    async def _try_more_info_between(self, target_header, next_header,
                                      top_y: float = None, bottom_y: float = None) -> bool:
        """
        Busca y clica 'Más información' en el espacio vertical del acordeón.
        Si top_y/bottom_y se pasan directamente (ya calculados en JS-scroll coords), se usan.
        """
        try:
            # Calcular top_y si no se pasó
            if top_y is None:
                target_box = await target_header.bounding_box()
                if not target_box:
                    return False
                top_y = target_box["y"] + target_box["height"]

            # bottom_y ya viene calculado como self._next_section_y (nunca float("inf"))
            if bottom_y is None:
                bottom_y = 999999

            log(f"[PINNACLE][MORE_INFO] Buscando 'Más información' entre Y={top_y:.0f} y Y={bottom_y:.0f}")

            # Intentar hasta 2 veces (con espera entre intentos por si tarda en renderizar)
            for attempt in range(1, 3):
                # Buscar sub-desplegable via JS — retorna el elemento directamente
                handle = await self.page.evaluate_handle(
                    """
                    ([topY, bottomY]) => {
                        // 'Ver menos' = ya expandido (no necesita click)
                        // 'Mas informacion' = colapsado (necesita click)
                        const expandLabels   = ['M\u00e1s informaci\u00f3n', 'More information', 'Mostrar todo'];
                        const alreadyLabels  = ['Ver menos', 'Show less'];
                        const all = document.querySelectorAll('button, a, span, div');
                        for (const el of all) {
                            const t = el.innerText?.trim();
                            if (!t) continue;
                            const isExpand  = expandLabels.includes(t);
                            const isAlready = alreadyLabels.includes(t);
                            if (!isExpand && !isAlready) continue;
                            const box = el.getBoundingClientRect();
                            const midY = box.top + window.scrollY + box.height / 2;
                            if (midY >= topY && midY < bottomY) {
                                el.__btn_text   = t;
                                el.__needs_click = isExpand;  // solo click si es Mas informacion
                                return el;
                            }
                        }
                        return null;
                    }
                    """,
                    [top_y, bottom_y],
                )

                is_null = await self.page.evaluate("(el) => el === null || el === undefined", handle)
                if not is_null:
                    btn_text    = await self.page.evaluate("(el) => el.__btn_text || ''", handle)
                    needs_click = await self.page.evaluate("(el) => el.__needs_click === true", handle)

                    if needs_click:
                        log(f"[PINNACLE] Encontrado '{btn_text}' — dando click para expandir...")
                        try:
                            el = handle.as_element()
                            if el:
                                await el.scroll_into_view_if_needed()
                                await el.click(force=True)
                                await asyncio.sleep(0.1)
                        except Exception as e:
                            log(f"[PINNACLE] Error al clicar '{btn_text}': {e}")
                    else:
                        log(f"[PINNACLE] Encontrado '{btn_text}' — seccion ya expandida, sin click.")

                    await handle.dispose()
                    return True

                await handle.dispose()

                # Diagnóstico: buscar TODOS los "Más información" en la página para entender por qué no se encontró
                if attempt == 1:
                    all_more_info = await self.page.evaluate("""
                        () => {
                            const expandLabels = ['M\u00e1s informaci\u00f3n', 'More information', 'Mostrar todo', 'Ver menos', 'Show less'];
                            const results = [];
                            for (const el of document.querySelectorAll('button, a, span, div')) {
                                const t = el.innerText?.trim();
                                if (!t || !expandLabels.includes(t)) continue;
                                const box = el.getBoundingClientRect();
                                const absY = box.top + window.scrollY;
                                results.push({ text: t, y: Math.round(absY), tag: el.tagName });
                            }
                            return results;
                        }
                    """)
                    if all_more_info:
                        for mi in all_more_info:
                            in_range = "✓ EN RANGO" if top_y <= mi["y"] < bottom_y else "✗ FUERA DE RANGO"
                            log(f"[PINNACLE][MORE_INFO][DIAG] '{mi['text']}' en Y={mi['y']} ({mi['tag']}) {in_range}")
                    else:
                        log("[PINNACLE][MORE_INFO][DIAG] No existe NINGÚN 'Más información' en toda la página.")

                    log(f"[PINNACLE][MORE_INFO] Reintento {attempt+1}/2 — esperando 1s...")
                    await asyncio.sleep(1.0)

            log("[PINNACLE] No hay sub-desplegable en esta seccion (2 intentos).")
            return False


        except Exception as e:
            log(f"[PINNACLE] Error en _try_more_info_between: {e}")
            return False

    async def execute_market_rules(self, regla: dict) -> bool:
        log(f"[PINNACLE] ── Iniciando execute_market_rules ──")
        log(f"[PINNACLE]   section_name  : {regla['section_name']}")
        log(f"[PINNACLE]   column_name   : {regla.get('column_name')}")
        log(f"[PINNACLE]   button_text   : {regla.get('button_text')}")
        log(f"[PINNACLE]   more_info req : {regla.get('requires_more_info')}")
        try:
            section_name = regla["section_name"]

            # 1. Localizar y expandir el acordeón objetivo
            target_header = await self._find_accordion_header(section_name)
            if not target_header:
                log("[PINNACLE] ✗ Acordeón no encontrado — abortando.")
                return False

            # Volcar HTML del acordeón encontrado para ver qué texto real tiene
            try:
                acc_html = await target_header.inner_html()
                acc_text = (await target_header.inner_text()).replace('\n', ' ')[:200]
                acc_box  = await target_header.bounding_box()
                log(f"[PINNACLE][ACC] inner_text  : '{acc_text}'")
                log(f"[PINNACLE][ACC] bounding_box: {acc_box}")
                log(f"[PINNACLE][ACC] inner_html  : {acc_html[:400]}")
            except Exception as e:
                log(f"[PINNACLE][ACC] No se pudo volcar el acordeón: {e}")

            await self._ensure_expanded(target_header)

            # 2. Buscar el SIGUIENTE acordeón para acotar el área
            next_header = None
            try:
                # Pasar target_header directamente al JS para que el JS calcule su Y absoluto
                all_titles = await self.page.evaluate("""
                    (headerEl) => {
                        if (!headerEl) return [];
                        const targetBox = headerEl.getBoundingClientRect();
                        const targetAbsY = targetBox.top + window.scrollY;
                        
                        const results = [];
                        for (const el of document.querySelectorAll('div')) {
                            const cls = el.className?.toString() || '';
                            if (!cls.includes('collapse-title')) continue;
                            const box = el.getBoundingClientRect();
                            const absY = box.top + window.scrollY;
                            if (absY > targetAbsY + 30) {
                                results.push({ y: absY, text: (el.innerText||'').trim().slice(0,60) });
                            }
                        }
                        results.sort((a, b) => a.y - b.y);
                        return results.slice(0, 5);
                    }
                """, target_header)

                if all_titles:
                    # Ignorar secciones como TEASERS que no son límites reales
                    skip_labels = ["TEASERS"]
                    valid = [t for t in all_titles if not any(s in t["text"].upper() for s in skip_labels)]
                    if valid:
                        next_y = valid[0]["y"]
                        next_txt = valid[0]["text"]
                        log(f"[PINNACLE][NEXT] Siguiente acordeón en y={next_y:.0f} | '{next_txt}'")
                        self._next_section_y = next_y
                    else:
                        skipped = [t["text"] for t in all_titles]
                        log(f"[PINNACLE][NEXT] Todos los acordeones ignorados ({skipped}) — límite inferior = fin de página")
                        self._next_section_y = 999999
                else:
                    log("[PINNACLE][NEXT] No hay acordeón siguiente — límite inferior = fin de página")
                    self._next_section_y = 999999
            except Exception as e:
                log(f"[PINNACLE][NEXT] Error: {e}")
                self._next_section_y = 999999

            # 3. Buscar 'Más información' acotado entre este acordeón y el siguiente
            if regla.get("requires_more_info"):
                # Necesitamos el Y absoluto del header
                top_y = await self.page.evaluate("(el) => el ? el.getBoundingClientRect().top + window.scrollY : 0", target_header)
                bottom_y = self._next_section_y
                await self._try_more_info_between(target_header, None,
                                                   top_y=top_y, bottom_y=bottom_y)
                await asyncio.sleep(0.3)  # Reducido de 1.5s a 0.3s para mayor velocidad
                
                # RECALCULAR el límite inferior porque al hacer click en "Más información" 
                # la sección crece y empuja el siguiente acordeón hacia abajo!
                all_titles_recalc = await self.page.evaluate("""
                    (headerEl) => {
                        if (!headerEl) return [];
                        const targetBox = headerEl.getBoundingClientRect();
                        const targetAbsY = targetBox.top + window.scrollY;
                        const results = [];
                        for (const el of document.querySelectorAll('div')) {
                            const cls = el.className?.toString() || '';
                            if (!cls.includes('collapse-title')) continue;
                            const box = el.getBoundingClientRect();
                            const absY = box.top + window.scrollY;
                            if (absY > targetAbsY + 30) {
                                results.push({ y: absY, text: (el.innerText||'').trim().slice(0,60) });
                            }
                        }
                        results.sort((a, b) => a.y - b.y);
                        return results.slice(0, 5);
                    }
                """, target_header)
                if all_titles_recalc:
                    skip_labels = ["TEASERS"]
                    valid = [t for t in all_titles_recalc if not any(s in t["text"].upper() for s in skip_labels)]
                    if valid:
                        self._next_section_y = valid[0]["y"]
                    else:
                        self._next_section_y = 999999
                else:
                    self._next_section_y = 999999

            # 4. Localizar y clicar el botón de cuota
            button_text = regla.get("button_text", "")
            button_index = regla.get("button_index")
            top_y = await self.page.evaluate("(el) => el ? el.getBoundingClientRect().top + window.scrollY : 0", target_header)
            bottom_y = self._next_section_y

            # Caso especial: button_text vacío pero button_index definido
            # (ej: Team Win → buscar TODOS los botones de la sección y elegir por posición)
            if not button_text and button_index is not None:
                pos_label = {0: "izq", 1: "der"}.get(button_index, "auto")
                log(f"[PINNACLE] Buscando cuota por posición: [{pos_label}] (sin texto específico)")
                btn_handle = await self.page.evaluate_handle("""
                    ([topY, bottomY, btnIdx]) => {
                        const candidates = [];
                        for (const el of document.querySelectorAll('button')) {
                            const box = el.getBoundingClientRect();
                            const absY = box.top + window.scrollY;
                            if (absY >= topY && absY < bottomY) {
                                candidates.push({ el, x: box.left + box.width / 2 });
                            }
                        }
                        if (candidates.length === 0) return null;
                        candidates.sort((a, b) => a.x - b.x);
                        const idx = (btnIdx != null && btnIdx < candidates.length) ? btnIdx : 0;
                        return candidates[idx].el;
                    }
                """, [top_y, bottom_y, button_index])

            elif not button_text:
                log("[PINNACLE] Sin button_text definido — fin.")
                return True

            else:
                pos_label = {0: "izq", 1: "der"}.get(button_index, "único") if button_index is not None else "auto"
                log(f"[PINNACLE] Buscando botón de cuota: '{button_text}' [posición: {pos_label}]")

                btn_handle = await self.page.evaluate_handle("""
                    ([targetText, topY, bottomY, btnIdx]) => {
                        // ── Estrategia: encontrar TODOS los botones que coincidan ──
                        // Luego decidir cuál clicar según cantidad y posición:
                        //   1 resultado  → ese único
                        //   2+ resultados → btnIdx=0 (izquierda) o btnIdx=1 (derecha)

                        const candidates = [];

                        // PASO 1: Buscar <button> cuyo innerText EMPIECE con targetText
                        for (const el of document.querySelectorAll('button')) {
                            const t = el.innerText?.trim();
                            if (t && t.startsWith(targetText)) {
                                const box = el.getBoundingClientRect();
                                const absY = box.top + window.scrollY;
                                if (absY >= topY && absY < bottomY) {
                                    candidates.push({ el, x: box.left + box.width / 2, y: absY });
                                }
                            }
                        }

                        // PASO 2: Si no hay candidatos, búsqueda exacta por title o innerText
                        // (para mercados TO/TU donde el texto es exacto)
                        if (candidates.length === 0) {
                            for (const el of document.querySelectorAll('button, span, div, a')) {
                                const t = el.innerText?.trim();
                                const title = el.getAttribute('title')?.trim();
                                if (t === targetText || title === targetText) {
                                    const box = el.getBoundingClientRect();
                                    const absY = box.top + window.scrollY;
                                    if (absY >= topY && absY < bottomY) {
                                        const btn = el.closest('button') || el;
                                        return btn;
                                    }
                                }
                            }
                            return null;
                        }

                        // PASO 3: Seleccionar según cantidad de candidatos
                        if (candidates.length === 1) {
                            return candidates[0].el;
                        }

                        // Ordenar por posición X (izquierda → derecha)
                        candidates.sort((a, b) => a.x - b.x);

                        // btnIdx: 0 = izquierda (Team1/Local), 1 = derecha (Team2/Visitante)
                        const idx = (btnIdx != null && btnIdx < candidates.length) ? btnIdx : 0;
                        return candidates[idx].el;
                    }
                """, [button_text, top_y, bottom_y, button_index])

            btn_null = await self.page.evaluate("(el) => el === null || el === undefined", btn_handle)
            if btn_null:
                log(f"[PINNACLE] ✗ Botón '{button_text}' no encontrado en la sección.")
                await btn_handle.dispose()
                return False

            btn_el = btn_handle.as_element()
            if btn_el:
                btn_txt = await self.page.evaluate("(el) => el.innerText?.trim() || ''", btn_handle)
                log(f"[PINNACLE] ✓ Botón encontrado: '{btn_txt}' — dando click...")
                await btn_el.scroll_into_view_if_needed()
                await btn_el.click(force=True)
                log(f"[PINNACLE] ✓ Click en cuota realizado.")
            await btn_handle.dispose()
            return True

        except Exception as e:
            log(f"[PINNACLE] Error aplicando reglas de mercado: {e}")
            return False

    async def radar_search(self, keyword: str, evento: str, canal: str, sport: str = "") -> bool:
        """
        Búsqueda única en Pinnacle:
        1. Trae la pestaña al frente
        2. Inyecta el keyword en el buscador
        3. Espera resultados (detecta "Sin resultados")
        4. Filtra por deporte via URL
        5. Scoring y clic en el mejor candidato
        """
        import time as _time

        # Deporte esperado como segmento URL
        expected_sport_url = self._SPORT_URL_MAP.get(sport.lower(), "")
        if expected_sport_url:
            log(f"[PINNACLE] Filtro de deporte URL: esperando '/{expected_sport_url}/' en href")

        await self.page.bring_to_front()

        # ── Encontrar input de búsqueda ─────────────────────────────────
        SEARCH_SELECTORS = [
            "input[placeholder*='Search']",
            "input[placeholder*='Buscar']",
            "input[type='search']",
            "[data-test='search-input']",
            "header input",
            "input[type='text']",
        ]

        search_input = None
        for selector in SEARCH_SELECTORS:
            try:
                el = self.page.locator(selector).first
                if await el.is_visible(timeout=1000):
                    search_input = el
                    break
            except Exception:
                continue

        if not search_input:
            log("[PINNACLE] ⚠ Input de búsqueda no encontrado.")
            return False

        bbox = await search_input.bounding_box()
        if not bbox:
            log("[PINNACLE] ⚠ No se pudo obtener bounding_box del input.")
            return False

        # ── Ejecutar búsqueda (UNA SOLA VEZ) ────────────────────────────
        log(f"[PINNACLE][SEARCH] Buscando: '{keyword}'")

        cx = bbox["x"] + bbox["width"] / 2
        cy = bbox["y"] + bbox["height"] / 2
        await self.page.mouse.move(cx, cy)
        await search_input.click()

        # Limpiar historial si aparece
        try:
            borrar_btn = self.page.locator("text='Borrar'").first
            if await borrar_btn.is_visible(timeout=800):
                await borrar_btn.click()
                await asyncio.sleep(0.1)
                await search_input.click()
        except Exception:
            pass

        await search_input.fill(keyword)
        await self.page.keyboard.press("Enter")
        await search_input.blur()

        # Limpiar historial post-búsqueda
        try:
            borrar_btn2 = self.page.locator("text='Borrar'").first
            if await borrar_btn2.is_visible(timeout=500):
                await borrar_btn2.click()
        except Exception:
            pass

        # ── Esperar y evaluar resultados ────────────────────────────────
        log(f"[PINNACLE][DEBUG] Esperando contenedor principal 'main .contentBlock'...")
        start_t = time.time()
        try:
            await self.page.wait_for_selector("main .contentBlock", state="visible", timeout=5000)
            log(f"[PINNACLE][DEBUG] Contenedor encontrado en {time.time() - start_t:.2f} segundos.")
        except Exception:
            try:
                sin_resultados = self.page.locator("text='Sin resultados'").first
                if await sin_resultados.is_visible(timeout=500):
                    log(f"[PINNACLE][SEARCH] ✗ 'Sin resultados' detectado para '{keyword}'. Evento no existe.")
                    return False
            except Exception:
                pass
            log(f"[PINNACLE][DEBUG] Timeout esperando .contentBlock. ¿Está la página cargando?")
            try:
                main_text = await self.page.locator("main").inner_text()
                log(f"[PINNACLE][DEBUG] Texto actual en <main>: {repr(main_text[:200])}")
                await self.page.screenshot(path="debug_pinnacle_search_fail.png", full_page=True)
                log("[PINNACLE][DEBUG] Captura guardada en debug_pinnacle_search_fail.png")
            except Exception as e:
                log(f"[PINNACLE][DEBUG] Error capturando estado de fallo: {e}")
            return False

        # ── Extracción de Candidatos (Selectores Universales) ───────────
        selector_candidatos = 'main .contentBlock div[class*="row-"], main .contentBlock a[href*="/match/"]'
        candidatos = self.page.locator(selector_candidatos)
        
        log(f"[PINNACLE][DEBUG] Esperando a que se poblen los resultados en el DOM...")
        try:
            await self.page.wait_for_selector(selector_candidatos, state="attached", timeout=4000)
        except Exception:
            pass
            
        count = await candidatos.count()
        log(f"[PINNACLE][DEBUG] Elementos candidatos contados: {count}")
        
        if count == 0:
            log(f"[PINNACLE][SEARCH] ✗ No se encontraron filas para '{keyword}'. Ejecutando volcado DOM...")
            try:
                main_html = await self.page.locator("main").inner_html()
                import re
                test_ids = set(re.findall(r'data-test-id="([^"]+)"', main_html))
                log(f"[PINNACLE][DEBUG] data-test-id encontrados en <main>: {test_ids}")
                
                main_text = await self.page.locator("main").inner_text()
                log(f"[PINNACLE][DEBUG] Texto actual en <main>: {repr(main_text[:300])}")
                
                await self.page.screenshot(path="debug_pinnacle_search_empty.png", full_page=True)
                log("[PINNACLE][DEBUG] Captura de emergencia guardada en debug_pinnacle_search_empty.png")
            except Exception as e:
                log(f"[PINNACLE][DEBUG] Error en radiografia DOM: {e}")
            return False

        import difflib
        # El parámetro 'evento' se extrajo de pinnacle_leg.get("evento", "") en execute()
        target_string = evento.lower().replace("-", " ").replace("vs", " ")
            
        target_string = target_string.lower().replace("-", " ")
        log(f"[PINNACLE][MATCHING] Evaluando {count} candidatos contra target: '{target_string}'")

        best_score = 0.0
        best_item = None
        best_text = ""

        for i in range(count):
            item = candidatos.nth(i)
            try:
                raw_text = await item.inner_text()
                clean_text = " ".join(raw_text.split()).lower()
                
                # Filtro de ruido: Ignorar cabeceras o divs vacíos
                if len(clean_text) < 5:
                    continue
                
                score = difflib.SequenceMatcher(None, target_string, clean_text).ratio() * 100
                log(f"[PINNACLE][MATCHING] [{i}] Score: {score:.1f}% -> '{clean_text[:80]}'")

                if score > best_score:
                    best_score = score
                    best_item = item
                    best_text = clean_text
            except Exception as e:
                log(f"[PINNACLE][MATCHING] Error evaluando fila {i}: {e}")

        # ── Ejecución (Nativa y Veloz) ──────────────────────────────────
        if best_item:
            log(f"[PINNACLE][MATCHING] ✓ Mejor candidato seleccionado (Score: {best_score:.1f}%).")
            
            # Validación de Seguridad por URL (Capa Protectora)
            if expected_sport_url:
                try:
                    href = (await best_item.evaluate("""el => {
                        const link = el.tagName === 'A' ? el : el.querySelector('a[href]');
                        return link ? link.getAttribute('href') : '';
                    }""")).strip().lower()
                    
                    if not href:
                        log(f"[PINNACLE][MATCHING] ⚠ No se encontró enlace (href) en el candidato para validar deporte.")
                    elif f"/{expected_sport_url.lower()}/" not in href and expected_sport_url.lower() not in href:
                        log(f"[PINNACLE][MATCHING] ✗ Abortando: El enlace '{href}' NO pertenece al deporte '{expected_sport_url}'.")
                        return False
                    else:
                        log(f"[PINNACLE][MATCHING] ✓ Validación URL OK: '{expected_sport_url}' presente en '{href}'.")
                except Exception as e:
                    log(f"[PINNACLE][MATCHING] Error validando URL del candidato: {e}")

            try:
                await best_item.scroll_into_view_if_needed()
                await asyncio.sleep(0.1)  # Breve pausa para asentar DOM
                await best_item.click()
                
                try:
                    await self.page.wait_for_url(lambda url: "/search/" not in url, timeout=3000)
                except Exception:
                    pass
                    
                return True
            except Exception as e:
                log(f"[PINNACLE][SEARCH] ✗ Error al hacer clic nativo: {e}")
                return False
        else:
            log(f"[PINNACLE][SEARCH] ✗ No se encontró ningún candidato válido para hacer clic.")
            return False

