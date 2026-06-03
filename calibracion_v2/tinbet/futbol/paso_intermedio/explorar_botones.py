import requests
from playwright.sync_api import sync_playwright

def obtener_puertos():
    import psutil
    puertos = []
    for p in psutil.process_iter(['pid', 'name']):
        try:
            name = p.info.get('name', '').lower()
            if 'chrome' in name or 'sunbrowser' in name:
                conns = p.net_connections(kind='inet')
                for c in conns:
                    if c.status == 'LISTEN' and c.laddr.ip == '127.0.0.1':
                        puertos.append(c.laddr.port)
        except Exception:
            pass
    return puertos

def explorar():
    candidate_ports = list(range(9222, 9231))
    puertos_reales = obtener_puertos()
    for p in puertos_reales:
        if p not in candidate_ports:
            candidate_ports.insert(0, p)
            
    debug_port = None
    target_url = "tinbet.pe"
    for port in candidate_ports:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.5, headers={'Connection': 'close'})
            if r.status_code == 200:
                for tab in r.json():
                    if target_url in tab.get('url', '').lower() or target_url in tab.get('title', '').lower():
                        debug_port = port
                        break
        except Exception:
            pass
        if debug_port: break

    if not debug_port:
        print("No se encontró el puerto.")
        return

    import time
    time.sleep(0.5)

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
        context = browser.contexts[0]
        page = None
        for pg in context.pages:
            if target_url in pg.url.lower():
                page = pg
                break
                
        if not page:
            print("No se halló la página.")
            return

        target_frame = None
        for frame in page.frames:
            try:
                if "eventpage_fe_Markets_container" in frame.content():
                    target_frame = frame
                    break
            except Exception:
                pass

        if not target_frame:
            print("No se halló el frame.")
            return

        js_script = """
        () => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                if (texto === "Doble Oportunidad" || texto.includes("Doble Oportunidad")) {
                    let mercado = titulosEls[i];
                    while(mercado && mercado.parentElement) {
                        const pClass = mercado.parentElement.className || "";
                        if (typeof pClass === 'string' && (pClass.includes('eventpage_fe_Markets_sideMarkets') || pClass.includes('eventpage_fe_Markets_container'))) {
                            break;
                        }
                        mercado = mercado.parentElement;
                    }
                    if (mercado) {
                        const btns = mercado.querySelectorAll('button');
                        let textos = [];
                        for(let b=0; b<btns.length; b++) {
                            textos.push(btns[b].innerText.trim());
                        }
                        return textos;
                    }
                }
            }
            return ["No se encontró el mercado o no hay botones"];
        }
        """
        
        result = target_frame.evaluate(js_script)
        print("BOTONES ENCONTRADOS:")
        for r in result:
            print("-", repr(r))

if __name__ == '__main__':
    explorar()
