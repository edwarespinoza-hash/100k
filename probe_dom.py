"""
Sonda DOM de Pinnacle - diagnostica textos reales de acordeones de mercado.
Ejecutar: python probe_dom.py
"""
import asyncio
from playwright.async_api import async_playwright

URL = "https://www.pinnacle.com/es/soccer/egypt-premier-league/ceramica-cleopatra-vs-pyramids-fc/1630071908/#all"

KEYWORDS = ["total", "hándicap", "handicap", "córner", "corner", "esquina", "partido", "ganador"]

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        page = await browser.new_page()
        print(f"[SONDA] Navegando a {URL}")
        await page.goto(URL, wait_until="domcontentloaded")
        print("[SONDA] Esperando 5s para que React renderice...")
        await asyncio.sleep(5)

        # ── 1. Buscar todos los elementos cuyo innerText sea corto y contenga keywords ──
        results = await page.evaluate("""
            () => {
                const kws = ['total', 'hándicap', 'handicap', 'córner', 'corner', 'esquina', 'partido', 'ganador'];
                const out = [];
                document.querySelectorAll('*').forEach(el => {
                    try {
                        const t = el.innerText?.trim();
                        if (!t || t.length < 5 || t.length > 200) return;
                        const tl = t.toLowerCase();
                        if (!kws.some(k => tl.includes(k))) return;
                        const tag = el.tagName;
                        const cls = (el.className || '').toString().slice(0, 120);
                        const childCount = el.children.length;
                        out.push({ tag, cls, text: t.slice(0, 150), len: t.length, childCount });
                    } catch(e) {}
                });
                return out;
            }
        """)

        print(f"\n[SONDA] === {len(results)} elementos con keywords ===")
        for i, r in enumerate(results):
            print(f"  [{i:03d}] <{r['tag']}> children={r['childCount']} len={r['len']} | cls='{r['cls'][:80]}' | text='{r['text'][:100]}'")

        # ── 2. Buscar específicamente "Córneres" y variantes ──
        print("\n[SONDA] === Buscando 'Córneres' y variantes ===")
        corner_variants = await page.evaluate("""
            () => {
                const variants = ['Córneres', 'Corneres', 'Córner', 'Corner', 'corner', 'esquina'];
                const out = [];
                variants.forEach(v => {
                    document.querySelectorAll('*').forEach(el => {
                        try {
                            const t = el.innerText?.trim();
                            if (t && t.includes(v)) {
                                const tag = el.tagName;
                                const cls = (el.className || '').toString().slice(0, 80);
                                out.push({ variant: v, tag, cls, text: t.slice(0, 120), len: t.length });
                            }
                        } catch(e) {}
                    });
                });
                return out;
            }
        """)
        for r in corner_variants[:30]:
            print(f"  variant='{r['variant']}' <{r['tag']}> len={r['len']} | cls='{r['cls'][:60]}' | text='{r['text'][:100]}'")

        # ── 3. Dump de los char codes del primer resultado de córneres para detectar Unicode raro ──
        print("\n[SONDA] === Char codes de 'Total (Córneres)Partido' si existe ===")
        char_codes = await page.evaluate("""
            () => {
                let found = null;
                document.querySelectorAll('*').forEach(el => {
                    if (found) return;
                    try {
                        const t = el.innerText?.trim();
                        if (t && t.toLowerCase().includes('córneres') && t.length < 40) {
                            found = { text: t, codes: Array.from(t).map(c => c.charCodeAt(0)) };
                        }
                    } catch(e) {}
                });
                return found;
            }
        """)
        if char_codes:
            print(f"  Texto encontrado: '{char_codes['text']}'")
            print(f"  Char codes: {char_codes['codes']}")
        else:
            print("  ✗ No se encontró elemento con 'córneres' (len < 40)")

        # ── 4. Buscar el texto de la sección con has-text usando Playwright ──
        print("\n[SONDA] === Playwright has-text test ===")
        test_strings = [
            "Total (Córneres)Partido",
            "Total (Córneres)",
            "Córneres",
            "Hándicap",
            "Total",
            "Partido",
        ]
        for s in test_strings:
            try:
                count = await page.locator(f"*:has-text('{s}')").count()
                print(f"  has-text('{s}') → {count} elementos")
            except Exception as e:
                print(f"  has-text('{s}') → ERROR: {e}")

        print("\n[SONDA] Listo. Cerrando en 3s...")
        await asyncio.sleep(3)
        await browser.close()

asyncio.run(main())
