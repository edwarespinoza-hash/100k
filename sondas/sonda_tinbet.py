import asyncio
import json
import logging
from pathlib import Path
from playwright.async_api import async_playwright

logging.basicConfig(level=logging.INFO, format='[SONDA] %(asctime)s - %(message)s', datefmt='%H:%M:%S')

def save_report(report_content: str):
    report_path = Path("reporte_tinbet.md")
    report_path.write_text(report_content, encoding="utf-8")
    logging.info(f"Reporte guardado en {report_path.absolute()}")

async def extract_elements(page):
    return await page.evaluate('''() => {
        const elements = [];
        const targets = document.querySelectorAll('button, a, [role="button"]');
        
        targets.forEach(el => {
            const dataAttrs = {};
            Array.from(el.attributes).forEach(attr => {
                if (attr.name.startsWith('data-')) {
                    dataAttrs[attr.name] = attr.value;
                }
            });
            
            // Buscar svg, img, div anidados con src o style
            const nested = [];
            el.querySelectorAll('svg, img, div').forEach(child => {
                const src = child.getAttribute('src');
                const style = child.getAttribute('style');
                const url = child.getAttribute('url'); // React a veces renderiza atributos no estandar
                if (src || style || url) {
                    nested.push({
                        tag: child.tagName.toLowerCase(),
                        src: src,
                        style: style,
                        url: url
                    });
                }
            });

            elements.push({
                tag: el.tagName.toLowerCase(),
                id: el.id || '',
                className: el.className || '',
                text: (el.textContent || '').substring(0, 50).trim(),
                dataAttrs: dataAttrs,
                nested: nested
            });
        });
        
        const iframes = [];
        document.querySelectorAll('iframe').forEach(ifr => {
            iframes.push({
                id: ifr.id || '',
                src: ifr.src || ''
            });
        });

        return { elements, iframes };
    }''')

async def run_session(playwright, session_num):
    logging.info(f"--- Iniciando Sesión {session_num} ---")
    browser = await playwright.chromium.launch(headless=True)
    context = await browser.new_context()
    page = await context.new_page()
    
    logging.info(f"Navegando a Tinbet...")
    await page.goto("https://tinbet.pe/sportsbook", wait_until="networkidle", timeout=60000)
    
    logging.info(f"Extrayendo elementos...")
    data = await extract_elements(page)
    
    logging.info(f"Sesión {session_num} terminada. Se encontraron {len(data['elements'])} elementos y {len(data['iframes'])} iframes.")
    await browser.close()
    return data

def analyze_data(data1, data2):
    logging.info("Analizando diferencias...")
    
    # Mapeamos los elementos por su texto para intentar emparejarlos
    map1 = {e['text']: e for e in data1['elements'] if e['text']}
    map2 = {e['text']: e for e in data2['elements'] if e['text']}
    
    common_texts = set(map1.keys()).intersection(set(map2.keys()))
    
    changed_ids = []
    stable_classes = []
    stable_data_attrs = []
    
    for text in common_texts:
        e1 = map1[text]
        e2 = map2[text]
        
        # Analizar IDs
        if e1['id'] and e2['id']:
            if e1['id'] != e2['id']:
                changed_ids.append((text, e1['id'], e2['id']))
            
        # Analizar Clases
        if e1['className'] and e1['className'] == e2['className']:
            stable_classes.append((text, e1['className']))
            
        # Analizar data-attrs
        for k, v in e1['dataAttrs'].items():
            if k in e2['dataAttrs'] and e2['dataAttrs'][k] == v:
                stable_data_attrs.append((text, k, v))

    # Construir reporte
    report = "# Reporte de Sonda Tinbet\n\n"
    
    report += "## 1. Detección de IFrames\n"
    if data1['iframes']:
        report += "Se encontraron Iframes en la página:\n"
        for ifr in data1['iframes']:
            report += f"- ID: `{ifr['id']}`, SRC: `{ifr['src']}`\n"
    else:
        report += "No se detectaron iframes. El contenido no parece estar encapsulado.\n"
        
    report += "\n## 2. IDs Dinámicos (Mutaron entre sesiones)\n"
    if changed_ids:
        for item in changed_ids[:20]: # limitar para no saturar
            report += f"- Elemento: '{item[0]}' | Sesión 1: `{item[1]}` -> Sesión 2: `{item[2]}`\n"
        if len(changed_ids) > 20:
            report += f"...y {len(changed_ids) - 20} más.\n"
    else:
        report += "No se detectaron IDs que cambiaran (o los elementos no tenían ID).\n"
        
    report += "\n## 3. Clases Estables (Mantenidas iguales)\n"
    unique_stable_classes = list(set([c[1] for c in stable_classes]))
    for cls in unique_stable_classes[:30]:
        report += f"- `{cls}`\n"
        
    report += "\n## 4. Atributos Data Estables (Anclas recomendadas)\n"
    unique_data = list(set([(d[1], d[2]) for d in stable_data_attrs]))
    for k, v in unique_data[:30]:
        report += f"- `{k}=\"{v}\"`\n"
        
    save_report(report)
    return report

async def main():
    async with async_playwright() as p:
        data1 = await run_session(p, 1)
        data2 = await run_session(p, 2)
        
        report = analyze_data(data1, data2)
        print("\n=== RESUMEN DEL ANÁLISIS ===")
        print(report[:1500] + "\n... (Revisa el archivo reporte_tinbet.md para el reporte completo)")

if __name__ == "__main__":
    asyncio.run(main())
