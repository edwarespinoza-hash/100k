"""
sondas/sonda_tinbet_mercados.py
===============================
Analiza el DOM del iframe BTI de Tinbet en una URL de partido en vivo
para revelar la estructura de acordeones, secciones de mercado y
botones de cuota disponibles.

URL objetivo: https://tinbet.pe/sportsbook/live-betting/839545825779834880
"""

import asyncio
import json
import re
from pathlib import Path
from playwright.async_api import async_playwright

TARGET_URL = "https://tinbet.pe/sportsbook/live-betting/839545825779834880"
OUTPUT_FILE = Path(__file__).parent / "reporte_tinbet_mercados.json"
OUTPUT_MD   = Path(__file__).parent / "reporte_tinbet_mercados.md"

IFRAME_ID = "#btiSportsBookIframe"

async def main():
    print(f"[SONDA] Conectando a Playwright...")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=200)
        ctx = await browser.new_context(
            viewport={"width": 1400, "height": 900},
            locale="es-ES",
        )
        page = await ctx.new_page()

        print(f"[SONDA] Navegando a: {TARGET_URL}")
        await page.goto(TARGET_URL, wait_until="networkidle", timeout=60_000)
        await asyncio.sleep(3)  # Esperar hidratación React

        # ── Detectar iframe ──────────────────────────────────────────────
        frame_bti = page.frame_locator(IFRAME_ID)
        print(f"[SONDA] Iframe '{IFRAME_ID}' localizado.")

        # ── Tomar screenshot de referencia ───────────────────────────────
        await page.screenshot(path=str(Path(__file__).parent / "sonda_mercados_full.png"), full_page=False)
        print(f"[SONDA] Screenshot guardado.")

        # ── Extraer todos los acordeones (secciones de mercado) ──────────
        print(f"[SONDA] Extrayendo secciones de mercado (acordeones)...")
        sections_data = await frame_bti.locator("div.eventpage_fe_Markets_market").evaluate_all("""
            elements => elements.map(el => {
                // Título del acordeón
                const titleEl = el.querySelector('.eventpage_fe_MarketsItem_headerLeftTitleWrapper');
                const title = titleEl ? titleEl.innerText.trim() : '[SIN TITULO]';

                // Flecha: ¿está expandido?
                const arrowEl = el.querySelector('.eventpage_fe_MarketsItem_arrow');
                const arrowUrl = arrowEl ? (arrowEl.getAttribute('url') || arrowEl.getAttribute('style') || '') : '';
                const isExpanded = arrowUrl.includes('arrow-down');

                // Botón "slider" / saButtons (el botón de opciones extendidas)
                const saButtons = Array.from(el.querySelectorAll('.eventpage_fe_Markets_saButton')).map(btn => ({
                    text: btn.innerText.trim(),
                    isSelected: btn.classList.contains('eventpage_fe_Markets_selected'),
                    hasSliderIcon: !!btn.querySelector('[url*="sliders.svg"]'),
                }));

                // Selecciones (botones de cuota dentro de la sección)
                const selections = Array.from(el.querySelectorAll('.eventpage_fe_Markets_selectionsBlock button')).map(btn => ({
                    text: btn.innerText.trim().replace(/\\n/g, ' | '),
                    ariaLabel: btn.getAttribute('aria-label') || '',
                    className: btn.className,
                }));

                return {
                    title,
                    isExpanded,
                    saButtons,
                    selectionCount: selections.length,
                    selections: selections.slice(0, 20), // máximo 20 para no saturar
                    ariaExpanded: el.getAttribute('aria-expanded'),
                };
            })
        """)

        print(f"[SONDA] Se encontraron {len(sections_data)} secciones.")

        # ── Guardar JSON crudo ───────────────────────────────────────────
        OUTPUT_FILE.write_text(json.dumps(sections_data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[SONDA] JSON crudo guardado en: {OUTPUT_FILE}")

        # ── Construir reporte Markdown ───────────────────────────────────
        md = "# Reporte DOM - Mercados Tinbet\n\n"
        md += f"**URL:** {TARGET_URL}\n\n"
        md += f"**Total de secciones detectadas:** {len(sections_data)}\n\n"
        md += "---\n\n"

        for i, sec in enumerate(sections_data):
            estado = "✅ EXPANDIDO" if sec["isExpanded"] else "❌ COLAPSADO"
            md += f"## [{i+1}] {sec['title']}   ({estado})\n\n"

            if sec["saButtons"]:
                md += "**Botones SA (opciones extendidas):**\n"
                for btn in sec["saButtons"]:
                    selected = "🔵 ACTIVO" if btn["isSelected"] else "⚪ inactivo"
                    slider   = " 🎚️ (slider)" if btn["hasSliderIcon"] else ""
                    md += f"  - `{btn['text']}`  →  {selected}{slider}\n"
                md += "\n"

            md += f"**Cuotas encontradas ({sec['selectionCount']}):**\n"
            if sec["selections"]:
                for sel in sec["selections"]:
                    md += f"  - `{sel['text']}`\n"
            else:
                md += "  *(sección colapsada o sin cuotas visibles)*\n"
            md += "\n---\n\n"

        OUTPUT_MD.write_text(md, encoding="utf-8")
        print(f"[SONDA] Reporte Markdown guardado en: {OUTPUT_MD}")
        print(f"\n[SONDA] ✅ Análisis completado. Revisa:\n  - {OUTPUT_FILE}\n  - {OUTPUT_MD}")

        await asyncio.sleep(2)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
