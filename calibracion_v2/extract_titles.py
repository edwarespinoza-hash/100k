import sys
import os
import requests
import psutil
from playwright.sync_api import sync_playwright

def obtener_puertos_activos():
    puertos = []
    for p in psutil.process_iter(['pid', 'name']):
        try:
            name = p.info.get('name', '')
            if name and ('sun' in name.lower() or 'chrome' in name.lower() or 'edge' in name.lower() or 'brave' in name.lower()):
                for conn in p.connections(kind='tcp'):
                    if conn.status == 'LISTEN':
                        puertos.append(conn.laddr.port)
        except: pass
    return puertos

def extract_titles():
    candidate_ports = list(range(9222, 9231))
    for p in obtener_puertos_activos():
        if p not in candidate_ports: candidate_ports.insert(0, p)
            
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
        except: pass
        if debug_port: break
        
    if not debug_port:
        print("ERROR|No navegador con tinbet")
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
                
        target_frame = None
        for frame in page.frames:
            try:
                if "eventpage_fe_Markets_container" in frame.content():
                    target_frame = frame
                    break
            except: pass
            
        if not target_frame:
            print("ERROR|No iframe")
            return
            
        js_get_titles = """
        () => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let res = [];
            for(let i=0; i<titulosEls.length; i++) {
                res.push((titulosEls[i].innerText || titulosEls[i].textContent || "").trim());
            }
            return res;
        }
        """
        
        titles = target_frame.evaluate(js_get_titles)
        print("\n--- TÍTULOS ENCONTRADOS EN EL DOM ---")
        for t in titles:
            print(t)
        print("-------------------------------------\n")

if __name__ == '__main__':
    extract_titles()
