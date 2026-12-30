# 把介面每個畫面截圖（給設計確認用）
import sys, pathlib
from playwright.sync_api import sync_playwright
ui = pathlib.Path(sys.argv[1]).resolve(); out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
shots = [('now','01_正在播放'),('lib','02_歌曲庫'),('learn','03_學歌練習'),('src','04_歌詞來源與校正'),('desk','05_桌面歌詞'),('set','06_設定')]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={'width':1440,'height':900}, device_scale_factor=1)
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    for h, name in shots:
        pg.goto((ui / 'index.html').as_uri() + '#' + h); pg.reload(); pg.wait_for_timeout(800)
        # 檢查有沒有文字超出框
        over = pg.evaluate("""()=>[...document.querySelectorAll('.main *, .side *')].filter(e=>e.children.length==0 && e.scrollWidth>e.clientWidth+1 && getComputedStyle(e).overflow!='visible' && getComputedStyle(e).textOverflow!='ellipsis').map(e=>e.className+':'+e.textContent.slice(0,20))""")
        print(name, 'overflow:', over[:10])
        cut = pg.evaluate("()=>[...document.querySelectorAll('.glass')].filter(e=>e.getBoundingClientRect().bottom>innerHeight+1).length")
        print(name, 'cut off at 1440x900:', cut)
        pg.screenshot(path=str(out / f'{name}.png'))
        pg.set_viewport_size({'width':1366,'height':768}); pg.wait_for_timeout(300)
        cut2 = pg.evaluate("()=>[...document.querySelectorAll('.glass')].filter(e=>e.getBoundingClientRect().bottom>innerHeight+1).length")
        print(name, 'cut off at 1366x768:', cut2)
        pg.screenshot(path=str(out / f'small_{name}.png'))
        pg.set_viewport_size({'width':1440,'height':900})
    print('errors:', errs)
    if errs: sys.exit(1)
    b.close()
