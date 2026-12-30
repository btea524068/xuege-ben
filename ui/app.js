// 今天練歌了沒：真程式畫面（資料來自 Python 端 window.pywebview.api）
const $ = s => document.querySelector(s);
const api = () => window.pywebview && window.pywebview.api;
let page = 'now', S = {}, LY = null, lyKey = '', lastSnapAt = 0, cfg = {};
const NAV = [['now','正在播放','now'],['lib','歌曲庫','lib'],['learn','學歌練習','learn'],['set','設定','set'],['about','關於','note']];
const LANGS = ['國語','台語','粵語','日文','英文'];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function fmt(t){ if(t==null||t<0) return '--:--'; t=Math.max(0,t); return Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0'); }
function toast(m){ const e=$('#toast'); e.textContent=m; e.classList.add('on'); clearTimeout(e._t); e._t=setTimeout(()=>e.classList.remove('on'),1800); }

function side(){
  const st = S.status||{}, ok = !st.capture_err;
  return `<div class="brand"><div class="logo">${ic('note')}</div><div><b>今天練歌了沒</b><small>聽到就會唱</small></div></div>
  ${NAV.map(([k,t,i])=>`<div class="nav ${k===page?'on':''}" onclick="go('${k}')">${ic(i)}${t}</div>`).join('')}
  <div class="grow"></div>
  <div class="listen"><div class="row"><span class="dot" style="${ok?'':'background:var(--bad)'}"></span>${ok?'正在聽電腦的聲音':'錄不到電腦聲音'}
    ${ok&&S.playing?'<div class="eq"><span></span><span></span><span></span><span></span></div>':''}</div>
    ${ok?`來源：${esc(st.app||'偵測中')}<br>不用麥克風，只聽電腦播放的聲音`:esc(st.capture_err)}</div>`;
}
function go(p){ page=p; render(); if(p==='lib') loadLib(); if(p==='set') loadSet(); if(p==='about') loadAbout(); }

// ---------- 正在播放 ----------
function nowPage(){
  const s = S.song;
  if(!s) return `<div class="top"><h1>正在播放</h1></div><div class="glass empty" style="height:calc(100vh - 140px)"><b>放一首歌試試看</b>
    用 YouTube、Spotify、KKBOX 或任何播放軟體放歌，<br>今天練歌了沒會自動認出是哪首，並把歌詞同步顯示在這裡。</div>`;
  const viaTxt = {media:'媒體資訊', shazam:'聲紋辨識', 'media+shazam':'已確認是這首'}[s.via]||'';
  const conf = s.conf||0, ringC = conf>=85?'var(--ok)':conf>=60?'var(--warn)':'var(--bad)';
  const stTxt = {searching:'正在找歌詞…', notfound:'找不到這首的歌詞', unknown:'認不出這首歌'}[s.state];
  return `<div class="top"><h1>正在播放</h1><span class="sp"></span>
    <span class="pill info">${ic('globe')}${esc(s.app||'電腦聲音')}</span>
    <span class="pill ${s.via==='media+shazam'?'ok':''}">${ic('shield')}${viaTxt}</span>
    ${s.asr!=null?`<span class="pill ${s.asr>=0.6?'ok':'warn'}">${ic('wave')}歌聲比對 ${Math.round(s.asr*100)}%</span>`:''}</div>
  <div class="np">
    <div class="np-left">
      <div class="cover"></div>
      <div><div class="np-title">${esc(s.title)}</div><div class="np-artist">${esc(s.artist)}</div></div>
      <div class="chips">${s.lang?`<span class="pill hot">${s.lang}</span>`:''}${s.kind?`<span class="pill info">${{word:'逐字歌詞',line:'逐句歌詞',plain:'只有文字'}[s.kind]}</span>`:''}${s.source?`<span class="pill">${esc(s.source)}</span>`:''}</div>
      <div class="glass conf"><div class="ring" style="--v:${conf};background:conic-gradient(${ringC} ${conf}%,rgba(255,255,255,.08) 0)"><b>${conf}</b></div>
        <div><div class="t">歌詞正確度 ${conf} 分</div><div class="d">${LY&&LY.cands?`找到 ${LY.cands.length} 份候選，${(LY.cands[0]?.why?.agree||0)+1} 份內容一致`:'計算中'}</div></div></div>
    </div>
    <div class="lyrics live" id="lyr">${stTxt?`<div class="empty"><b>${stTxt}</b>${s.state==='notfound'?'可以到「歌詞不對？」貼上歌詞，程式會自動對時':''}</div>`:'<div class="lyw" id="lyw"></div>'}</div>
    <div class="glass side-card">
      <h3>${ic('note')}這首歌</h3>
      <button class="act hl" onclick="fav()">${ic('star')}收藏到歌曲庫</button>
      <button class="act" onclick="go('learn')">${ic('learn')}到學歌練習</button>
      <button class="act" onclick="go('src')">${ic('edit')}歌詞不對？換來源或修正</button>
      <div class="memo">時間差：${s.offset>0?'+':''}${s.offset} 秒（已自動校正）</div>
    </div>
  </div>
  <div class="glass bar">
    <div class="prog"><span id="pt">--:--</span><div class="track"><b id="pb" style="width:0"></b></div><span>${fmt(s.dur)}</span></div>
    <div class="l"></div><div class="c"></div>
    <div class="r"><button class="btn" id="replay" onclick="replay()">${ic('wave')}重聽這句</button><div class="offset"><button onclick="nudge(-0.1)">−</button><span id="offv">延遲 ${s.offset.toFixed(1)} 秒</span><button onclick="nudge(0.1)">+</button></div>
      <button class="btn" onclick="overlay()">${ic('monitor')}桌面歌詞</button></div>
  </div>`;
}
function buildLyrics(){
  const w = $('#lyw'); if(!w || !LY) return;
  w.innerHTML = LY.lines.map((l,i)=>`<div class="ly" data-i="${i}">${esc(l.text)}${l.trans?`<span class="tr2">${esc(l.trans)}</span>`:''}</div>`).join('');
  w._cur = -2;
}
function frame(){
  requestAnimationFrame(frame);
  if(page!=='now' || !S.song || !LY) return;
  const w = $('#lyw'); if(!w) return;
  if(!w.children.length) buildLyrics();
  let t = S.t; if(t==null) return;
  if(S.playing) t += (performance.now()-lastSnapAt)/1000;
  const L = LY.lines; let i = -1;
  for(let k=0;k<L.length;k++){ if(L[k].t <= t) i=k; else break; }
  if(i !== w._cur){
    [...w.children].forEach((e,k)=>{ e.className = 'ly' + (k===i?' cur':Math.abs(k-i)>2?' far':''); e.style.setProperty('--p','0%'); });
    w._cur = i;
    const box = $('#lyr').clientHeight, el = w.children[Math.max(i,0)];
    if(el) w.style.transform = `translateY(${box/2 - el.offsetTop - el.offsetHeight/2}px)`;
  }
  if(i>=0){ // 逐字填色
    const l = L[i], el = w.children[i]; let p;
    if(l.words && l.words.length){ const tot = l.text.length||1; let done=0;
      for(const [st,du,tx] of l.words){ if(t>=st+du) done+=tx.length; else if(t>st){ done += tx.length*(t-st)/du; break;} else break; }
      p = done/tot*100;
    } else { const end = l.end ?? (l.t+4); p = Math.min(100, Math.max(0,(t-l.t)/(end-l.t)*100)); }
    el.style.setProperty('--p', p.toFixed(1)+'%');
  }
  const pb=$('#pb'), pt=$('#pt'); const pos=(S.pos||0)+(S.playing?(performance.now()-lastSnapAt)/1000:0);
  if(pt) pt.textContent = fmt(pos); if(pb && S.song.dur) pb.style.width = Math.min(100,pos/S.song.dur*100)+'%';
}

// ---------- 歌詞來源 ----------
function srcPage(){
  const s=S.song; if(!s||!LY) return `<div class="top"><h1>歌詞來源</h1></div><div class="glass empty" style="height:400px">目前沒有在播的歌</div>`;
  return `<div class="top"><h1>歌詞不對？換來源或修正</h1><span class="sub">${esc(s.title)}．${esc(s.artist)}</span></div>
  <div class="src">${LY.cands.map((c,i)=>`<div class="glass cand ${c.source===LY.source&&i===0?'best':''}"><div class="hd"><b>${esc(c.source)}</b><span class="pill">${{word:'逐字',line:'逐句',plain:'文字'}[c.kind]}</span><span class="sp"></span><div class="sc">${c.score}<small> 分</small></div></div>
    <div style="font-size:13px;color:var(--ink2);margin-bottom:10px">${esc(c.title)}／${esc(c.artist)}</div>
    <div class="why"><div>歌名相符<b>${Math.round(c.why.title*100)}%</b></div><div>歌手相符<b>${Math.round(c.why.artist*100)}%</b></div><div>長度差<b>${c.why.dur==null?'—':c.why.dur+' 秒'}</b></div><div>跟別家一致<b>${c.why.agree} 家</b></div></div>
    <button class="btn sm" style="margin-top:12px" onclick="useCand(${i})">改用這份</button></div>`).join('')}</div>`;
}

// ---------- 歌曲庫 ----------
let LIB = [], libLang='', libText='';
async function loadLib(){ LIB = await api().songs(libLang, libText, false); if(page==='lib') render(); }
function libPage(){
  const cnt = l => LIB.filter(x=>!l||x.lang===l).length;
  return `<div class="top"><h1>歌曲庫</h1><span class="sub">播過的歌會自動存起來</span></div>
  <div class="tools"><input class="search" placeholder="搜尋歌名、歌手，或記得的一句歌詞" value="${esc(libText)}" onchange="libText=this.value;loadLib()" style="color:var(--ink);outline:none">
    <div class="seg"><button class="${libLang?'':'on'}" onclick="libLang='';loadLib()">全部</button>${LANGS.map(l=>`<button class="${libLang===l?'on':''}" onclick="libLang='${l}';loadLib()">${l}</button>`).join('')}</div></div>
  <div class="glass table"><div class="thead"><span></span><span>歌名</span><span>歌手</span><span>語言</span><span>歌詞</span><span>正確度</span><span>熟練度</span><span>聽過</span><span>最後播放</span></div>
  ${LIB.map(s=>`<div class="trow"><div class="cover" style="width:42px;height:42px"></div><div class="nm"><b>${esc(s.title)}</b></div><div class="ar">${esc(s.artist)}</div>
    <div><span class="lang">${s.lang||'—'}</span></div><div><span class="pill ${s.user_edited?'info':s.kind?'ok':'bad'}">${s.user_edited?'我校正過':{word:'逐字',line:'逐句',plain:'文字'}[s.kind]||'找不到'}</span></div>
    <div class="num">${s.conf!=null?s.conf+' 分':'—'}</div><div class="meter"><i><b style="width:${s.mastery*20}%"></b></i>${s.mastery*20}%</div>
    <div class="num">${s.plays} 次</div><div class="num">${new Date(s.last_played*1000).toLocaleDateString('zh-TW')}</div></div>`).join('') || '<div class="empty" style="height:200px">還沒有歌，放一首歌就會自動存進來</div>'}</div>`;
}

// ---------- 學歌練習（逐句） ----------
function learnPage(){
  if(!LY) return `<div class="top"><h1>學歌練習</h1></div><div class="glass empty" style="height:400px">先放一首歌，就可以逐句練習</div>`;
  return `<div class="top"><h1>學歌練習</h1><span class="sub">${esc(S.song.title)}</span></div>
  <div class="glass lines" style="height:calc(100vh - 140px);overflow:auto">${LY.lines.map((l,i)=>`<div class="ln ${i===S.idx?'on':''}"><span class="no">${String(i+1).padStart(2,'0')}</span><div><div class="o">${esc(l.text)}</div>${l.roman?`<div class="rm">${esc(l.roman)}</div>`:''}${l.trans?`<div class="zh">${esc(l.trans)}</div>`:''}</div><span class="pill">${fmt(l.t)}</span></div>`).join('')}</div>`;
}

// ---------- 設定 ----------
let DEV = {out:[], in:[], apps:[]}, SCAN = null, AMSG = '';
async function loadSet(){ cfg = await api().settings(); DEV = await api().devices(); render(); }
async function setIn(v){ cfg.in_dev=v; await api().set_input(v); AMSG=''; render(); }
function setKey(k,v){ cfg[k]=v; api().set(k,v); render(); }
async function scanIn(){ SCAN='run'; render(); SCAN = await api().scan_inputs(); render(); }
async function testOut(){ AMSG='播放中…'; render(); AMSG=(await api().test_output()).msg; render(); }
async function replay(){ const r = await api().replay_line(); toast(r.msg); }
function toast(m){ let t=$('#toast'); if(!t){ t=document.createElement('div'); t.id='toast'; document.body.appendChild(t); } t.textContent=m; t.className='show'; clearTimeout(t._h); t._h=setTimeout(()=>t.className='',3200); }
function audioSec(){
  const st=S.status||{}, sel=(v,c)=>v===(c||'')?'selected':'';
  const inOpts = `<option value="" ${sel('',cfg.in_dev)}>自動：跟著 Windows 預設喇叭${DEV.default_out?'（'+esc(DEV.default_out)+'）':''}</option>
    ${DEV.out.length?`<optgroup label="播放裝置：錄它播出的聲音">${DEV.out.map(d=>`<option value="spk:${esc(d.id)}" ${sel('spk:'+d.id,cfg.in_dev)}>${esc(d.name)}</option>`).join('')}</optgroup>`:''}
    ${DEV.in.length?`<optgroup label="錄音裝置：虛擬音效線、立體聲混音、機架輸出">${DEV.in.map(d=>`<option value="mic:${esc(d.id)}" ${sel('mic:'+d.id,cfg.in_dev)}>${esc(d.name)}</option>`).join('')}</optgroup>`:''}`;
  const apps = (DEV.apps||[]).concat((st.apps||[])).filter((x,i,a)=>a.findIndex(y=>y[0]===x[0])===i);
  const appOpts = `<option value="" ${sel('',cfg.media_app)}>自動：正在播放的那個</option>${apps.map(([id,n])=>`<option value="${esc(id)}" ${sel(id,cfg.media_app)}>${esc(n)}</option>`).join('')}${cfg.media_app&&!apps.some(a=>a[0]===cfg.media_app)?`<option value="${esc(cfg.media_app)}" selected>${esc(cfg.media_app)}（目前沒開）</option>`:''}`;
  const outOpts = `<option value="" ${sel('',cfg.out_dev)}>Windows 預設喇叭</option>${DEV.out.map(d=>`<option value="${esc(d.id)}" ${sel(d.id,cfg.out_dev)}>${esc(d.name)}</option>`).join('')}`;
  const scan = SCAN==='run' ? '<div class="memo">每個裝置錄一下，大約 2 秒…</div>' : Array.isArray(SCAN) && !SCAN.length ? '<div class="memo">這台電腦找不到任何播放或錄音裝置，請到 Windows 的「設定 → 系統 → 音效」確認</div>' : Array.isArray(SCAN) ? `<div class="scan">${SCAN.sort((a,b)=>b.level-a.level).map(r=>`<div class="srow" onclick="setIn('${esc(r.spec)}')"><span>${esc(r.name)}</span><i><b style="width:${Math.min(100,Math.max(0,r.level)*400)}%"></b></i><em>${r.level<0?'無法錄':r.level>0.01?'有聲音':'安靜'}</em></div>`).join('')}<div class="memo">點一個有聲音的裝置就會改用它</div></div>` : '';
  return `<div class="glass sec wide"><h3>${ic('wave')}音源</h3>
    <div class="arow"><label>辨識音源</label><select onchange="setIn(this.value)">${inOpts}</select><button class="btn" onclick="scanIn()">找出有聲音的裝置</button></div>
    <div class="meter"><i><b id="lvbar"></b></i><span id="lvtxt">${esc(st.capture_err||st.device||'—')}</span></div>
    ${scan}
    <div class="arow"><label>跟隨的播放程式</label><select onchange="setKey('media_app',this.value)">${appOpts}</select></div>
    <div class="arow"><label>輸出裝置</label><select onchange="setKey('out_dev',this.value)">${outOpts}</select><button class="btn" onclick="testOut()">播放測試音</button></div>
    ${AMSG?`<div class="memo">${esc(AMSG)}</div>`:''}
    <div class="memo">用機架軟體或別的播放器時：辨識音源選它實際輸出到的裝置（常是虛擬音效線）。輸出裝置是「重聽這句」和測試音播出的地方；和辨識音源同一個裝置時，播放的那幾秒會暫停收音，不會錄到自己。</div>
    ${DEV.err?`<div class="memo" style="color:#ff8a7a">${esc(DEV.err)}</div>`:''}</div>`;
}
function setPage(){
  const st=S.status||{}, dev = st.asr_device==='cuda'?'顯示卡模式':st.asr_device==='cpu'?'處理器模式':(st.asr_state||'載入中');
  const opt=(k,v,t,p)=>`<div class="opt ${cfg[k]===v?'on':''}" onclick="api().set('${k}',${JSON.stringify(v)});cfg['${k}']=${JSON.stringify(v)};render()"><div class="radio"></div><div><b>${t}</b><p>${p}</p></div></div>`;
  return `<div class="top"><h1>設定</h1></div><div class="set">${audioSec()}
    <div class="glass sec"><h3>${ic('chip')}歌聲比對</h3><div class="gpu">${ic('check')}<div><b>目前：${dev}</b><div style="color:var(--ink3);font-size:12.5px;margin-top:3px">${esc(st.asr_err||st.asr_state||'')}</div></div></div>
      ${opt('asr','auto','自動（建議）','有夠力的顯示卡就用顯示卡；沒有就改用處理器，比對方法相同')}${opt('asr','cpu','只用處理器','給顯示卡很舊或是筆電用')}${opt('asr','off','關閉歌聲比對','只靠歌詞庫互相比對和歌曲長度')}</div>
    <div class="glass sec"><h3>${ic('wave')}辨識</h3>${opt('use_media',true,'媒體資訊＋聲紋都用（建議）','先讀 Windows 媒體控制的歌名，再用聲紋確認')}${opt('use_media',false,'只用聲紋','播放軟體沒有提供歌名時用')}</div></div>`;
}

// ---------- 關於 ----------
let AB = null;
async function loadAbout(){ AB = await api().about(); render(); }
function mdLite(t){ return esc(t).replace(/^## (.*)$/gm,'<h4>$1</h4>').replace(/^# (.*)$/gm,'').replace(/^- (.*)$/gm,'<li>$1</li>').replace(/\n{2,}/g,'<br>'); }
function aboutPage(){
  if(!AB) return '<div class="top"><h1>關於</h1></div>';
  const b = AB.build||{};
  return `<div class="top"><h1>關於</h1></div><div class="about">
    <div class="glass sec ahead"><div class="logo big">${ic('note')}</div><div><h2>${esc(AB.app)}</h2><p class="slogan">聽到就會唱</p>
      <div class="kv"><span>版本</span><b>v${esc(AB.version)}</b><span>建置日期</span><b>${esc(b.date||'開發版')}</b><span>程式碼版本</span><b>${esc((b.sha||'—').slice(0,7))}</b><span>歌聲比對</span><b>${esc(AB.asr==='cuda'?'顯示卡模式':AB.asr==='cpu'?'處理器模式':AB.asr||'—')}</b><span>資料存放位置</span><b class="path">${esc(AB.data_dir)}</b></div></div></div>
    <div class="glass sec notice"><h3>${ic('shield')}使用聲明</h3><p class="em">本軟體僅供個人免費使用，不得販售或用於任何營利用途。</p><pre>${esc(AB.terms)}</pre></div>
    <div class="glass sec"><h3>${ic('list')}版本紀錄</h3><div class="log">${mdLite(AB.changelog)}</div></div>
    <div class="glass sec"><h3>${ic('chip')}使用的開放原始碼元件</h3><table class="tp"><tr><th>元件</th><th>授權</th><th>用途</th></tr>${(AB.third||[]).map(r=>`<tr><td>${esc(r[0])}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td></tr>`).join('')}</table></div>
  </div>`;
}

// ---------- 共用 ----------
function render(){
  $('#side').innerHTML = side();
  $('#main').innerHTML = ({now:nowPage, lib:libPage, learn:learnPage, src:srcPage, set:setPage, about:aboutPage}[page]||nowPage)();
  if(page==='now') buildLyrics();
}
let lastSig = '';
window.onState = async (d) => {
  const prevSong = S.song; S = d; lastSnapAt = performance.now();
  const k = d.song ? `${d.song.id}|${d.song.title}|${d.song.source}|${d.song.state}` : '';
  if(k !== lyKey){ lyKey = k; LY = d.song && d.song.state==='ready' ? await api().lyric() : null; render(); return; }
  const sig = JSON.stringify([page, d.song&&d.song.via, d.song&&d.song.conf, d.song&&d.song.asr, d.song&&d.song.offset, (d.status||{}).app, (d.status||{}).capture_err, d.playing]);
  const lb=$('#lvbar'); if(lb){ const lv=((d.status||{}).level)||0; lb.style.width=Math.min(100,lv*400)+'%'; const lt=$('#lvtxt'); if(lt) lt.textContent=((d.status||{}).capture_err)||((d.status||{}).device)||'—'; }
  if(sig !== lastSig){ lastSig = sig; if(page==='now'){ const o=$('#offv'); /* 只更新會變的小地方，避免歌詞跳動 */ $('#side').innerHTML = side(); if(o && d.song) o.textContent=`延遲 ${d.song.offset.toFixed(1)} 秒`; } else render(); }
};
function nudge(v){ api().nudge(v); }
function useCand(i){ api().use_candidate(i); toast('已改用這份歌詞'); lyKey=''; }
function fav(){ if(S.song&&S.song.id){ api().update_song(S.song.id,'fav',1); toast('已收藏'); } }
async function overlay(){ const on = await api().toggle_overlay(); toast(on?'桌面歌詞已開啟':'桌面歌詞已關閉'); }
document.body.insertAdjacentHTML('beforeend','<div class="toast" id="toast"></div>');
window.addEventListener('pywebviewready', ()=>{ render(); });
render(); requestAnimationFrame(frame);
