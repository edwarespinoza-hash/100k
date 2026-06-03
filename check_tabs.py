import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')
try:
    res = requests.get('http://local.adspower.net:50325/api/v1/browser/active?user_id=k1c5cpeo').json()
    if res.get('code') != 0 or 'ws' not in res.get('data', {}):
        print('Not active:', res)
        exit()
    ws = res['data']['ws']['puppeteer']
    print('WS:', ws)
    host_port = ws.split('/')[2]
    targets = requests.get(f'http://{host_port}/json/list').json()
    for t in targets:
        if t.get('type') == 'page':
            print(f"URL: {t.get('url')} - Title: {t.get('title')}")
except Exception as e:
    print("Error:", e)
