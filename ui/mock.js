// 設計稿用的示範資料與畫面（歌名、歌詞都是自編的示範內容）
const screen = (location.hash || '#now').slice(1);
const NAV = [['now','正在播放','now'],['lib','歌曲庫','lib'],['learn','學歌練習','learn'],['list','歌單','list'],['hist','聽歌紀錄','hist'],['set','設定','set']];
const navKey = screen === 'src' ? 'now' : screen;

function side(){
  return `<div class="brand"><div class="logo">${ic('note')}</div><div><b>今天練歌了沒</b><small>聽到就會唱</small></div></div>
  ${NAV.map(([k,t,i])=>`<div class="nav ${k===navKey?'on':''}">${ic(i)}${t}${k==='learn'?'<span class="badge">3 首</span>':''}</div>`).join('')}
  <div class="grow"></div>
  <div class="listen"><div class="row"><span class="dot"></span>正在聽電腦的聲音<div class="eq"><span></span><span></span><span></span><span></span></div></div>
  來源：Chrome．YouTube<br>不用麥克風，只聽電腦播放的聲音</div>`;
}

function now(){
  return `<div class="top"><h1>正在播放</h1><span class="sp"></span>
    <span class="pill info">${ic('globe')}Chrome．YouTube</span>
    <span class="pill ok">${ic('shield')}已確認是這首</span>
    <span class="pill ok">${ic('wave')}已對準歌聲 +0.3 秒</span>
  </div>
  <div class="np">
    <div class="np-left">
      <div class="cover"></div>
      <div><div class="np-title">晚風的方向</div><div class="np-artist">示範歌手．《海邊的信》</div></div>
      <div class="chips"><span class="pill hot">國語</span><span class="pill info">逐字歌詞</span><span class="pill">網易雲</span></div>
      <div class="glass conf"><div class="ring" style="--v:97"><b>97</b></div>
        <div><div class="t">歌詞正確度 97 分</div><div class="d">4 個歌詞庫裡有 3 份一致，<br>歌聲比對也吻合</div></div></div>
    </div>
    <div class="lyrics">
      <div class="ly far">堤防上的燈一盞一盞亮</div>
      <div class="ly">走過黃昏的堤防</div>
      <div class="ly">海風把影子拉長</div>
      <div class="ly cur" style="--p:58%">你說明天會更亮</div>
      <div class="ly tr">下一句　我把心事寫在沙上</div>
      <div class="ly">潮水帶走了慌張</div>
      <div class="ly gap">間奏 12 秒</div>
    </div>
    <div class="glass side-card">
      <h3>${ic('note')}這首歌</h3>
      <div class="stats"><div class="stat"><small>聽過</small><b>12 次</b></div><div class="stat"><small>練唱</small><b>5 次</b></div>
        <div class="stat"><small>熟練度</small><b class="stars">★★★<i>★★</i></b></div><div class="stat"><small>難句</small><b>2 句</b></div></div>
      <div style="margin-top:12px">
        <button class="act hl">${ic('star')}收藏到歌曲庫</button>
        <button class="act">${ic('learn')}加入學歌練習</button>
        <button class="act">${ic('flag')}這句標成難句</button>
        <button class="act">${ic('edit')}歌詞不對？換來源或修正</button>
        <button class="act">${ic('down')}匯出歌詞</button>
      </div>
      <div class="memo">筆記：副歌第二句換氣要早一點</div>
    </div>
  </div>
  <div class="glass bar">
    <div class="prog"><span>1:23</span><div class="track"><b></b><em style="left:22%"></em><em style="left:47%"></em><em style="left:71%"></em></div><span>3:35</span></div>
    <div class="l"><button class="btn">${ic('ab')}A-B 循環</button><button class="btn">${ic('redo')}重唱這句</button></div>
    <div class="c"><button class="btn icon">${ic('prev')}</button><button class="btn pri round">${ic('pause')}</button><button class="btn icon">${ic('next')}</button></div>
    <div class="r"><div class="offset"><button>−</button><span>延遲 0.0 秒</span><button>+</button></div>
      <button class="btn">${ic('monitor')}桌面歌詞</button><button class="btn icon">${ic('text')}</button></div>
  </div>`;
}

const SONGS = [
 ['晚風的方向','示範歌手','國語','逐字','ok',97,60,12,'今天 21:40','#ff6a5c','#7a4dff','#ffb347'],
 ['海口的燈塔','阿海與樂團','台語','逐句','ok',93,40,4,'今天 20:15','#2ec4b6','#1b4965','#cbf3f0'],
 ['舊街的霓虹','示範歌手 C','粵語','逐字','ok',95,20,2,'昨天 23:02','#f72585','#3a0ca3','#4cc9f0'],
 ['夕焼けの道','サンプル','日文','逐字','ok',94,45,6,'昨天 22:10','#ff9e00','#ff0054','#ffd6a5'],
 ['Northbound','Demo Artist','英文','逐句','ok',98,85,20,'12/27','#06d6a0','#118ab2','#ffd166'],
 ['山頂的燈','示範歌手 E','國語','自動對時','warn',86,10,1,'12/27','#8338ec','#3a86ff','#ff006e'],
 ['阿母的灶跤','示範歌手 F','台語','我校正過','info',100,65,9,'12/26','#e76f51','#264653','#e9c46a'],
 ['（無法辨識）','—','—','找不到','bad',0,0,1,'12/26','#555','#333','#777'],
];
function lib(){
  return `<div class="top"><h1>歌曲庫</h1><span class="sub">播過的歌會自動存起來</span><span class="sp"></span>
    <button class="btn">${ic('db')}備份／還原</button><button class="btn pri">${ic('down')}匯出歌詞本</button></div>
  <div class="kpis">
    <div class="glass kpi"><div class="ic">${ic('note')}</div><div><small>存了幾首</small><b>412<em>首</em></b></div></div>
    <div class="glass kpi"><div class="ic" style="color:var(--ok)">${ic('shield')}</div><div><small>歌詞已確認</small><b>401<em>首</em></b></div></div>
    <div class="glass kpi"><div class="ic" style="color:var(--a1)">${ic('learn')}</div><div><small>這週學會</small><b>5<em>首</em></b></div></div>
    <div class="glass kpi"><div class="ic" style="color:var(--bad)">${ic('alert')}</div><div><small>要你處理</small><b>3<em>首</em></b></div></div>
  </div>
  <div class="tools"><div class="search">${ic('search')}搜尋歌名、歌手，或是記得的一句歌詞</div>
    <div class="seg"><button class="on">全部<em>412</em></button><button>國語<em>231</em></button><button>台語<em>48</em></button><button>粵語<em>37</em></button><button>日文<em>41</em></button><button>英文<em>55</em></button></div>
    <span class="sp" style="flex:1"></span><button class="btn">${ic('star')}只看收藏</button></div>
  <div class="glass table">
    <div class="thead"><span></span><span>歌名</span><span>歌手</span><span>語言</span><span>歌詞</span><span>正確度</span><span>熟練度</span><span>聽過</span><span>最後播放</span></div>
    ${SONGS.map(s=>`<div class="trow"><div class="cover" style="--c1:${s[9]};--c2:${s[10]};--c3:${s[11]}"></div>
      <div class="nm"><b>${s[0]}</b></div><div class="ar">${s[1]}</div><div><span class="lang">${s[2]}</span></div>
      <div><span class="pill ${s[4]}">${s[3]}</span></div>
      <div class="num">${s[5]? s[5]+' 分':'—'}</div>
      <div class="meter"><i><b style="width:${s[6]}%"></b></i>${s[6]}%</div>
      <div class="num">${s[7]} 次</div><div class="num">${s[8]}</div></div>`).join('')}
  </div>
  <div class="foot"><button class="btn sm">${ic('redo')}找不到的歌再找一次</button><button class="btn sm">${ic('edit')}貼上歌詞自動對時</button>
    <span class="hint">歌詞的優先順序：你校正過的 ＞ 逐字 ＞ 逐句 ＞ 自動對時</span></div>`;
}

function learn(){
  const L = [
    ['夕焼けの道を歩く','yuuyake no michi wo aruku','走在夕陽下的路上','ok','已會'],
    ['風が名前を呼んだ','kaze ga namae wo yonda','風喊了我的名字','ok','已會'],
    ['明日はきっと晴れる','ashita wa kitto hareru','明天一定會放晴','warn','練習中'],
    ['小さな声で歌う','chiisana koe de utau','用小小的聲音唱著','bad','難句'],
    ['遠い海まで届け','tooi umi made todoke','傳到遙遠的海邊吧','','還沒練'],
  ];
  return `<div class="top"><h1>學歌練習</h1><span class="sub">夕焼けの道．サンプル</span><span class="sp"></span>
    <div class="seg"><button class="on">跟著唸</button><button>遮字背詞</button><button>整首看</button></div></div>
  <div class="pr">
    <div class="glass lines">
      ${L.map((l,i)=>`<div class="ln ${i===2?'on':''}"><span class="no">${String(i+1).padStart(2,'0')}</span>
        <div><div class="o">${l[0]}</div><div class="rm">${l[1]}</div><div class="zh">${l[2]}</div></div>
        <span class="pill ${l[3]}">${l[4]}</span></div>`).join('')}
      <div class="ln mask"><span class="no">06</span><div><div class="o">波の<span>音</span>を<span>聞</span>いて</div><div class="zh">遮字背詞：想一下空格是什麼字，按一下就會顯示</div></div><span class="pill">背誦</span></div>
    </div>
    <div class="glass coach">
      <h3>第 3 句　明日はきっと晴れる</h3>
      <div class="big-play"><button class="btn pri round">${ic('play')}</button><div><b style="font-size:15px">跟著唸這句</b><div style="font-size:12.5px;color:var(--ink3);margin-top:4px">唱完這句會停 2 秒讓你跟著唸，重複 3 次後換下一句</div></div></div>
      <div class="kv"><span>重複次數</span>3 次</div>
      <div class="kv"><span>句子之間停多久</span>2 秒</div>
      <div class="kv"><span>播放器能不能跳回這句</span><b style="color:var(--ok);font-weight:400">YouTube 可以</b></div>
      <div class="tg">顯示羅馬拼音<div class="switch on"></div></div>
      <div class="tg">顯示中文翻譯<div class="switch on"></div></div>
      <div class="tg">遮住部分歌詞來背<div class="switch"></div></div>
      <div style="display:flex;gap:10px;margin-top:4px"><button class="btn" style="flex:1">${ic('check')}這句我會了</button><button class="btn" style="flex:1">${ic('flag')}標成難句</button></div>
      <div style="margin-top:6px"><div style="display:flex;justify-content:space-between;font-size:13px;color:var(--ink2);margin-bottom:8px"><span>整首進度</span><span>已會 2 句．共 18 句</span></div>
        <div class="meter"><i style="height:8px"><b style="width:11%"></b></i></div></div>
      <div style="font-size:12px;color:var(--ink3);line-height:1.6;margin-top:4px">日文附羅馬拼音和翻譯，粵語附粵拼，台語附台羅拼音</div>
    </div>
  </div>`;
}

function src(){
  const C = [
    ['網易雲','逐字',97,'一致','0.4 秒','96%','3／4 份','g','g','g',true],
    ['LRCLIB','逐句',94,'一致','1.1 秒','95%','3／4 份','g','g','g',false],
    ['QQ 音樂','逐字',58,'Live 版','23 秒','61%','1／4 份','y','r','y',false],
    ['酷狗','逐句',31,'DJ 版','48 秒','34%','1／4 份','r','r','r',false],
  ];
  let wave=''; for(let x=0;x<300;x++){const h=8+Math.abs(Math.sin(x*.21)*Math.cos(x*.047))*48+((x*37)%11);wave+=`<rect x="${x*4}" y="${35-h/2}" width="2.4" height="${h}" rx="1.2" fill="rgba(255,255,255,.28)"/>`;}
  return `<div class="top"><h1>歌詞不對？換來源或修正</h1><span class="sub">晚風的方向．示範歌手</span><span class="sp"></span>
    <span class="pill ok">${ic('spark')}已自動選出最可信的一份</span></div>
  <div class="src">
    ${C.map(c=>`<div class="glass cand ${c[10]?'best':''}"><div class="hd"><b>${c[0]}</b><span class="pill">${c[1]}</span>${c[10]?'<span class="pill ok">'+ic('check')+'使用中</span>':''}<span class="sp"></span>
      <div class="sc">${c[2]}<small> 分</small></div></div>
      <div class="why"><div>歌名歌手<b class="${c[7]}">${c[3]}</b></div><div>長度差<b class="${c[8]}">${c[4]}</b></div><div>歌聲比對<b class="${c[9]}">${c[5]}</b></div><div>跟別家一致<b class="${c[9]}">${c[6]}</b></div></div>
      ${c[10]?'':'<button class="btn sm" style="position:absolute;right:20px;bottom:-0px;opacity:0"></button>'}</div>`).join('')}
  </div>
  <div class="glass editor">
    <h3>${ic('edit')}自己校正<span class="pill" style="margin-left:6px">改過的版本以後都優先用</span></h3>
    <p>邊聽邊按空白鍵，每按一下就對準一句；錯字直接點文字修改；整首可以一起往前或往後移</p>
    <div class="wave"><svg viewBox="0 0 1200 70" preserveAspectRatio="none">${wave}</svg>
      <div class="mk" style="left:14%"><span>走過黃昏</span></div><div class="mk" style="left:31%"><span>海風把影子</span></div><div class="mk now" style="left:48%"><span>現在</span></div></div>
    <div class="tl"><span class="t">00:21.40</span><span>走過黃昏的堤防</span><span class="ed">已對準</span></div>
    <div class="tl"><span class="t">00:26.10</span><span>海風把影子拉長</span><span class="ed">已對準</span></div>
    <div class="tl on"><span class="t">00:31.85</span><span>你說明天會更亮</span><span class="ed">剛按下</span></div>
    <div class="tl no"><span class="t">--:--.--</span><span>我把心事寫在沙上</span><span class="ed">等你按</span></div>
    <div style="display:flex;gap:10px;margin-top:14px"><button class="btn pri"><span class="key" style="background:rgba(0,0,0,.15);color:#1a0d12">空白鍵</span>對準這句</button>
      <button class="btn">整首 −0.5 秒</button><button class="btn">整首 +0.5 秒</button><button class="btn">${ic('text')}貼上歌詞讓程式自動對時</button><span style="flex:1"></span><button class="btn">${ic('check')}存成我的版本</button></div>
  </div>`;
}

function set(){
  return `<div class="top"><h1>設定</h1><span class="sp"></span></div>
  <div class="set">
    <div class="glass sec"><h3>${ic('chip')}歌聲比對（用來確認歌詞對不對）</h3>
      <div class="gpu">${ic('check')}<div><b>偵測到 NVIDIA GeForce RTX 5060（8 GB）</b><div style="color:var(--ink3);font-size:12.5px;margin-top:3px">自動選「顯示卡模式」，每 10 秒確認一次</div></div></div>
      <div class="opt on"><div class="radio"></div><div><b>自動（建議）</b><p>有夠力的顯示卡就用顯示卡；沒有就改用處理器，比對方法相同，確認會比較慢</p></div></div>
      <div class="opt"><div class="radio"></div><div><b>只用處理器</b><p>給顯示卡很舊或是筆電用（要多等幾秒，實測後會寫上秒數）</p></div></div>
      <div class="opt"><div class="radio"></div><div><b>關閉歌聲比對</b><p>只靠歌詞庫互相比對和歌曲長度，最省電，但正確度會降低</p></div></div>
    </div>
    <div class="glass sec"><h3>${ic('wave')}怎麼辨識在播什麼</h3>
      <div class="opt on"><div class="radio"></div><div><b>媒體資訊＋聲紋都用（建議）</b><p>先讀 Windows 媒體控制的歌名，再用電腦正在放的聲音做聲紋確認，兩邊一致才顯示</p></div></div>
      <div class="opt"><div class="radio"></div><div><b>只用聲紋</b><p>播放軟體沒有提供歌名時用，例如某些網頁或播放器</p></div></div>
      <div class="tg" style="margin-top:6px">不會用麥克風收音<div class="switch on"></div></div>
    </div>
    <div class="glass sec"><h3>${ic('db')}歌詞來源順序</h3>
      ${[['網易雲','有逐字'],['QQ 音樂','有逐字'],['酷狗','有逐字'],['LRCLIB','開放資料庫'],['Musixmatch','國際歌詞庫']].map((p,i)=>`<div class="prio"><span class="n">${i+1}</span>${p[0]}<small>${p[1]}</small>${ic('move')}</div>`).join('')}
    </div>
    <div class="glass sec"><h3>${ic('keyb')}存歌與快速鍵</h3>
      <div class="tg">播過的歌自動存進歌曲庫<div class="switch on"></div></div>
      <div class="tg">開機自動開啟、縮到右下角<div class="switch on"></div></div>
      <div class="tg">歌曲庫存放位置<span style="color:var(--ink3);font-size:12.5px">C:\\今天練歌了沒\\資料</span></div>
      <div class="tg">開關桌面歌詞<span><span class="key">Ctrl</span> <span class="key">Alt</span> <span class="key">L</span></span></div>
      <div class="tg">歌詞提早／延後 0.1 秒<span><span class="key">Ctrl</span> <span class="key">Alt</span> <span class="key">←</span> <span class="key">→</span></span></div>
      <div class="tg">重唱這句<span><span class="key">Ctrl</span> <span class="key">Alt</span> <span class="key">R</span></span></div>
    </div>
  </div>`;
}

function desk(){
  document.body.insertAdjacentHTML('beforeend',`<div class="desk">
    <div class="win"><div class="tb">● ● ●　YouTube - Google Chrome</div><div class="vid">影片畫面</div></div>
    <div class="ovl"><div class="tools">${ic('text')}${ic('lock')}${ic('x')}</div><div class="a">你說明天會更亮</div><div class="b">我把心事寫在沙上</div></div>
    <div class="callout" style="right:60px;top:90px"><b>桌面歌詞</b><br>蓋在任何程式上面，拖到哪就停在哪<br>按鎖頭後滑鼠可以直接點到下面的視窗<br>可調字體大小、透明度、單行或雙行</div>
    <div class="callout" style="right:60px;top:250px"><b>主視窗可以縮到右下角</b><br>辨識照常在背景跑，換歌會自動換歌詞</div>
    <div class="task"><i></i><i></i><i></i><i style="background:linear-gradient(120deg,#ffb15c,#ff5e7e)"></i><i></i></div>
  </div>`);
}

document.getElementById('side').innerHTML = side();
const R = {now, lib, learn, src, set, desk};
document.getElementById('main').innerHTML = screen==='desk' ? '' : (R[screen]||now)();
if(screen==='desk') desk();
