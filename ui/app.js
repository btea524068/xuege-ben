// 今天練歌了沒：真程式畫面（資料來自 Python 端 window.pywebview.api）
const $ = s => document.querySelector(s);
const api = () => window.pywebview && window.pywebview.api;
let page = 'now', S = {}, LY = null, lyKey = '', lastSnapAt = 0, cfg = {};
const NAV = [['now','正在播放','now'],['lib','歌曲庫','lib'],['learn','學歌練習','learn'],['set','設定','set'],['about','關於','note']];
const LANGS = ['國語','台語','粵語','日文','英文'];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function fmt(t){ if(t==null||t<0) return '--:--'; t=Math.max(0,t); return Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0'); }
function toast(m){ const e=$('#toast'); e.textContent=m; e.classList.add('on'); clearTimeout(e._t); e._t=setTimeout(()=>e.classList.remove('on'),2800); }

function side(){
  const st = S.status||{}, ok = !st.capture_err;
  return `<div class="brand"><img class="logo img" src="logo.png" alt=""><div><b>今天練歌了沒</b><small>聽到就會唱</small></div></div>
  ${NAV.map(([k,t,i])=>`<div class="nav ${k===page?'on':''}" title="${t}" onclick="go('${k}')">${ic(i)}<span class="nt">${t}</span></div>`).join('')}
  <div class="grow"></div>
  <div class="listen"><div class="row"><span class="dot" style="${ok?'':'background:var(--bad)'}"></span>${ok?'正在聽電腦的聲音':'錄不到電腦聲音'}
    ${ok&&S.playing?'<div class="eq"><span></span><span></span><span></span><span></span></div>':''}</div>
    ${ok?`來源：${esc(st.app||'偵測中')}<br>不用麥克風，只聽電腦播放的聲音`:esc(st.capture_err)}</div>`;
}
function go(p){ page=p; if(p==='src') ED=null; render(); if(p==='lib') loadLib(); if(p==='set') loadSet(); if(p==='about') loadAbout(); }

// ---------- 正在播放 ----------
function nowPage(){
  const s = S.song;
  if(!s) return `<div class="top"><h1>正在播放</h1></div><div class="glass empty" style="height:calc(100vh - 140px)"><b>放一首歌試試看</b>
    用 YouTube、Spotify、KKBOX 或任何播放軟體放歌，<br>今天練歌了沒會自動認出是哪首，並把歌詞同步顯示在這裡。</div>`;
  const viaTxt = {media:'媒體資訊', shazam:'聲紋辨識', 'media+shazam':'已確認是這首'}[s.via]||'';
  const conf = s.conf||0, ringC = conf>=85?'var(--ok)':conf>=60?'var(--warn)':'var(--bad)';
  const stTxt = {searching:'正在找歌詞…', notfound:'找不到這首的歌詞', unknown:'認不出這首歌'}[s.state];
  const vo = s.vid_off ? `（影片和原曲差 ${s.vid_off>0?'+':''}${s.vid_off} 秒，已自動補）` : '';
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
        <div><div class="t">${s.state==='notfound'?'找不到歌詞':s.state==='searching'?'正在找歌詞':`歌詞正確度 ${conf} 分`}</div><div class="d">${LY&&LY.cands?`找到 ${LY.cands.length} 份候選，${(LY.cands[0]?.why?.agree||0)+1} 份內容一致`:s.state==='notfound'?'會繼續用聲紋聽，認出是哪首就自動換':'請稍候'}</div></div></div>
    </div>
    <div class="lyrics live" id="lyr">${stTxt?`<div class="empty"><b>${stTxt}</b>${s.state==='notfound'?'可以到「歌詞不對？」貼上歌詞，程式會自動對時':''}</div>`:'<div class="lyw" id="lyw"></div>'}</div>
    <div class="glass side-card" id="songcard">${songCard()}</div>
  </div>
  <div class="glass bar">
    <div class="prog"><span id="pt">--:--</span><div class="track" id="trk" onclick="seekBar(event)"><b id="pb" style="width:0"></b>${markers()}</div><span>${fmt(s.dur)}</span></div>
    <div class="l"><button class="btn ${S.ab?'on':''}" id="abbtn" onclick="abStep()" title="A-B 循環（Ctrl+Alt+A）">${ic('ab')}<span class="lbl">${abLabel()}</span></button><button class="btn" onclick="again()" title="重唱這句（Ctrl+Alt+R）">${ic('redo')}<span class="lbl">重唱這句</span></button><button class="btn" id="replay" onclick="replay()" title="重聽這句">${ic('wave')}<span class="lbl">重聽這句</span></button></div>
    <div class="c">${ctlBtns()}</div>
    <div class="r"><div class="offset"><button onclick="nudge(-0.1)">−</button><span id="offv">延遲 ${s.offset.toFixed(1)} 秒</span><button onclick="nudge(0.1)">+</button></div>
      <button class="btn" onclick="overlay()" title="桌面歌詞（Ctrl+Alt+L）">${ic('monitor')}<span class="lbl">桌面歌詞</span></button></div>
  </div>`;
}
let INFO = null, infoKey = '';
async function loadInfo(){ INFO = await api().song_info(); const c=$('#songcard'); if(c) c.innerHTML = songCard(); const t=$('#trk'); if(t){ t.querySelectorAll('em').forEach(e=>e.remove()); t.insertAdjacentHTML('beforeend', markers()); } if(page==='learn') render(); }
function stars(n){ n=Math.max(0,Math.min(5,n||0)); return '★'.repeat(n)+`<i>${'★'.repeat(5-n)}</i>`; }
function hardCount(){ return INFO ? Object.values(INFO.marks||{}).filter(v=>v==='hard').length : 0; }
function songCard(){
  const s=S.song||{}, I=INFO||{};
  return `<h3>${ic('note')}這首歌</h3>
    <div class="stats"><div class="stat"><small>聽過</small><b>${I.plays??'—'} 次</b></div><div class="stat"><small>練唱</small><b>${I.practice??0} 次</b></div>
      <div class="stat"><small>熟練度</small><b class="stars">${stars(I.mastery)}</b></div><div class="stat"><small>難句</small><b>${hardCount()} 句</b></div></div>
    <div style="margin-top:12px">
      <button class="act ${I.fav?'hl':''}" onclick="favToggle()">${ic('star')}${I.fav?'已收藏（再按取消）':'收藏到歌曲庫'}</button>
      <button class="act" onclick="go('learn')">${ic('learn')}到學歌練習</button>
      <button class="act" onclick="markHard()">${ic('flag')}這句標成難句</button>
      <button class="act" onclick="go('src')">${ic('edit')}歌詞不對？換來源或修正</button>
      <button class="act" onclick="exportLy('lrc')">${ic('down')}匯出歌詞（LRC）</button>
      <button class="act" onclick="exportLy('txt')">${ic('text')}匯出歌詞（純文字）</button>
    </div>
    <textarea class="note" placeholder="筆記：例如副歌第二句換氣要早一點" onchange="api().save_note(this.value);toast('筆記已存')">${esc(I.note||'')}</textarea>
    <div class="memo">時間差：${s.offset>0?'+':''}${s.offset??0} 秒${s.vid_off?`．影片和原曲差 ${s.vid_off} 秒（已自動補）`:''}${(S.caps||{}).seek?'．這個播放程式可以跳回某一句':'．這個播放程式不能跳回，重唱會改成重聽錄音'}</div>`;
}
function markers(){
  if(!LY||!INFO||!S.song||!S.song.dur) return '';
  const m=INFO.marks||{}, off=(S.song.offset||0)+(S.song.vid_off||0);
  return Object.entries(m).filter(([i,v])=>v==='hard'&&LY.lines[i]).map(([i])=>`<em style="left:${Math.min(100,Math.max(0,(LY.lines[i].t-off)/S.song.dur*100))}%" title="難句：${esc(LY.lines[i].text)}"></em>`).join('') +
    (S.ab?`<i class="abseg" style="left:${(S.ab[0]-off)/S.song.dur*100}%;width:${S.ab[1]?((S.ab[1]-S.ab[0])/S.song.dur*100):0.4}%"></i>`:'');
}
function abLabel(){ return !S.ab?'A-B 循環':S.ab[1]==null?'設 B 點':'取消 A-B'; }
function ctlBtns(){ const c=S.caps||{};
  return `<button class="btn icon" ${c.prev?'':'disabled'} onclick="api().ctl('prev')" title="上一首">${ic('prev')}</button><button class="btn pri round" onclick="api().ctl('toggle')" title="播放／暫停（Ctrl+Alt+空白鍵）">${ic(S.playing?'pause':'play')}</button><button class="btn icon" ${c.next?'':'disabled'} onclick="api().ctl('next')" title="下一首">${ic('next')}</button>`; }
async function abStep(){ const r=await api().ab(); toast(r.msg); }
async function again(){ const r=await api().again(); if(r) toast(r.msg); }
async function favToggle(){ await api().toggle_fav(); loadInfo(); }
async function markHard(){ const i=S.idx; if(i==null||i<0){ toast('還沒唱到第一句'); return; } const cur=(INFO&&INFO.marks||{})[i]; await api().set_mark(i, cur==='hard'?'':'hard'); toast(cur==='hard'?`第 ${i+1} 句取消難句`:`第 ${i+1} 句標成難句`); loadInfo(); }
async function exportLy(k){ const r=await api().export_lyric(k); toast(r.msg); if(r.ok) api().open_folder(r.path); }
function seekBar(ev){ if(!(S.caps||{}).seek||!S.song||!S.song.dur) return; const r=ev.currentTarget.getBoundingClientRect(); api().ctl('seek', (ev.clientX-r.left)/r.width*S.song.dur); }
// 每一句拆成一個個字（逐字歌詞照每個字的時間；逐句歌詞把時間平均分給每個字），換行時也只會亮到真的唱到的字
function spansOf(l){
  if(l.words && l.words.length){
    return l.words.map(([st,du,tx])=>`<span class="w" data-s="${st}" data-e="${st+du}">${esc(tx)}</span>`).join('');
  }
  const ch=[...l.text], n=ch.filter(c=>c.trim()).length||1, end=l.end??(l.t+4), dur=Math.max(0.3,end-l.t);
  let k=0; return ch.map(c=>{ if(!c.trim()) return c===' '?' ':esc(c); const st=l.t+dur*k/n, e=l.t+dur*(k+1)/n; k++; return `<span class="w" data-s="${st.toFixed(2)}" data-e="${e.toFixed(2)}">${esc(c)}</span>`; }).join('');
}
function buildLyrics(){
  const w = $('#lyw'); if(!w || !LY) return;
  w.innerHTML = LY.lines.map((l,i)=>`<div class="ly" data-i="${i}" onclick="clickLine(${i})">${spansOf(l)}${l.trans?`<span class="tr2">${esc(l.trans)}</span>`:''}</div>`).join('') + '<div class="gapmark" id="gapm">♪ 間奏</div>';
  w._cur = -2; w._gap = null;
}
function clickLine(i){ if((S.caps||{}).seek){ api().seek_line(i); toast(`從第 ${i+1} 句開始播`); } else toast('這個播放程式不能跳到某一句'); }
function lyrT(){ let t = S.t; if(t==null) return null; if(S.playing) t += (performance.now()-lastSnapAt)/1000; return t; }
function curLine(L, t){
  let i=-1; for(let k=0;k<L.length;k++){ if(L[k].t <= t) i=k; else break; }
  // 這句已經唱完（還沒到下一句）：不再把這句當成正在唱；空檔超過 4 秒才顯示「間奏」
  const gap = i>=0 && t > (L[i].end ?? L[i].t+6) + 0.4;
  const long = gap && (i+1>=L.length || L[i+1].t - (L[i].end ?? L[i].t+6) > 4);
  return {i, gap, long};
}
function fillSpans(el, t){
  for(const sp of el.querySelectorAll('.w')){
    const st=+sp.dataset.s, e=+sp.dataset.e;
    if(t>=e){ if(sp.className!=='w d'){ sp.className='w d'; sp.style.removeProperty('--p'); } }
    else if(t>st){ sp.className='w p'; sp.style.setProperty('--p', ((t-st)/(e-st)*100).toFixed(1)+'%'); }
    else if(sp.className!=='w'){ sp.className='w'; sp.style.removeProperty('--p'); }
  }
}
function frame(){
  requestAnimationFrame(frame);
  if(page!=='now' || !S.song || !LY) return;
  const w = $('#lyw'); if(!w) return;
  if(!w.children.length) buildLyrics();
  const t = lyrT(); if(t==null) return;
  const L = LY.lines, {i, gap, long} = curLine(L, t);
  const key = i + (gap?'g':'');
  if(key !== w._cur){
    [...w.querySelectorAll('.ly')].forEach((e,k)=>{ e.className = 'ly' + (k===i&&!gap?' cur':k===i&&gap?' past':Math.abs(k-i)>2?' far':''); if(!(k===i&&!gap)) e.querySelectorAll('.w').forEach(x=>{x.className='w';x.style.removeProperty('--p');}); });
    w._cur = key;
    const gm=$('#gapm'); if(gm) gm.style.display = long?'block':'none';
    const box = $('#lyr').clientHeight, el = w.querySelectorAll('.ly')[gap?Math.min(i+1,L.length-1):Math.max(i,0)];
    if(el) w.style.transform = `translateY(${box/2 - el.offsetTop - el.offsetHeight/2}px)`;
  }
  if(i>=0 && !gap) fillSpans(w.querySelectorAll('.ly')[i], t);
  const pb=$('#pb'), pt=$('#pt'); const pos=(S.pos||0)+(S.playing?(performance.now()-lastSnapAt)/1000:0);
  if(pt) pt.textContent = fmt(pos); if(pb && S.song.dur) pb.style.width = Math.min(100,pos/S.song.dur*100)+'%';
}

// ---------- 歌詞來源＋自己校正 ----------
let ED = null, EDI = 0;
function edInit(){ ED = LY.lines.map(l=>({t:l.t, text:l.text, set:true})); EDI = Math.max(0,S.idx??0); }
function srcPage(){
  const s=S.song; if(!s||!LY) return `<div class="top"><h1>歌詞不對？換來源或修正</h1></div><div class="glass empty" style="height:400px">${s&&s.state==='notfound'?'<b>找不到這首的歌詞</b>':''}${s?'':'目前沒有在播的歌'}</div>${s&&s.state==='notfound'?pasteBox():''}`;
  if(!ED) edInit();
  return `<div class="top"><h1>歌詞不對？換來源或修正</h1><span class="sub">${esc(s.title)}．${esc(s.artist)}</span><span class="sp"></span><span class="pill ok">${ic('spark')}目前使用：${esc(LY.source)}</span></div>
  <div class="src">${(LY.cands||[]).map((c,i,arr)=>`<div class="glass cand ${c.source===LY.source?'best':''}"><div class="hd"><b>${esc(c.source)}${arr.slice(0,i).some(x=>x.source===c.source)?'（第 2 份）':''}</b><span class="pill">${{word:'逐字',line:'逐句',plain:'文字'}[c.kind]}</span>${c.source===LY.source?'<span class="pill ok">使用中</span>':''}<span class="sp"></span><div class="sc">${c.score}<small> 分</small></div></div>
    <div style="font-size:13px;color:var(--ink2);margin-bottom:10px">${esc(c.title)}／${esc(c.artist)}</div>
    <div class="why"><div>歌名相符<b>${Math.round(c.why.title*100)}%</b></div><div>歌手相符<b>${Math.round(c.why.artist*100)}%</b></div><div>長度差<b>${c.why.dur==null?'—':c.why.dur+' 秒'}</b></div><div>跟別家一致<b>${c.why.agree} 家</b></div></div>
    ${c.source===LY.source?'':`<button class="btn sm" style="margin-top:12px" onclick="useCand(${i});ED=null">改用這份</button>`}</div>`).join('')}</div>
  <div class="glass editor" id="editor" tabindex="0" onkeydown="edKey(event)">
    <h3>${ic('edit')}自己校正<span class="pill" style="margin-left:6px">改過的版本以後都優先用</span></h3>
    <p>點一下這個區塊，再邊聽邊按<b>空白鍵</b>：每按一下就把選取的那句對準現在的時間，並跳到下一句。↑↓ 選句子，錯字直接點文字修改。</p>
    <div class="tls">${ED.map((l,i)=>`<div class="tl ${i===EDI?'on':''} ${l.set?'':'no'}" onclick="EDI=${i};render();$('#editor').focus()"><span class="t">${l.t==null?'--:--.--':fmtMs(l.t-(S.song.offset||0)-(S.song.vid_off||0))}</span><span contenteditable="true" onblur="ED[${i}].text=this.textContent">${esc(l.text)}</span><span class="ed">${l.set?(i===EDI?'選取中':'已對準'):'等你按'}</span></div>`).join('')}</div>
    <div style="display:flex;gap:10px;margin-top:14px;flex-wrap:wrap"><button class="btn pri" onclick="edTap()"><span class="key" style="background:rgba(0,0,0,.15);color:#1a0d12">空白鍵</span>對準這句</button>
      <button class="btn" onclick="edShift(-0.5)">整首 −0.5 秒</button><button class="btn" onclick="edShift(0.5)">整首 +0.5 秒</button><button class="btn" onclick="edInit();render()">還原</button><span style="flex:1"></span><button class="btn" onclick="edSave()">${ic('check')}存成我的版本</button></div>
  </div>
  ${pasteBox()}`;
}
function pasteBox(){ return `<div class="glass editor"><h3>${ic('text')}貼上歌詞讓程式自動對時</h3><p>從別的地方複製正確的歌詞貼進來，一行一句。程式會對到有時間軸的版本；對不到的句子再用上面的空白鍵對準。</p>
  <textarea id="paste" class="paste" placeholder="把歌詞貼在這裡"></textarea><div style="margin-top:10px"><button class="btn pri" onclick="edPaste()">${ic('spark')}自動對時</button></div></div>`; }
function fmtMs(t){ t=Math.max(0,t); return String(Math.floor(t/60)).padStart(2,'0')+':'+(t%60).toFixed(2).padStart(5,'0'); }
function nowLyrT(){ return S.t==null?null:S.t+(S.playing?(performance.now()-lastSnapAt)/1000:0); }
function edTap(){ const t=nowLyrT(); if(t==null){ toast('現在讀不到播放時間'); return; } ED[EDI].t=Math.max(0,t-0.15); ED[EDI].set=true; EDI=Math.min(ED.length-1,EDI+1); render(); $('#editor')&&$('#editor').focus(); }
function edKey(e){ if(e.target.isContentEditable) return; if(e.code==='Space'){ e.preventDefault(); edTap(); } else if(e.key==='ArrowDown'){ e.preventDefault(); EDI=Math.min(ED.length-1,EDI+1); render(); $('#editor').focus(); } else if(e.key==='ArrowUp'){ e.preventDefault(); EDI=Math.max(0,EDI-1); render(); $('#editor').focus(); } }
function edShift(v){ ED.forEach(l=>{ if(l.t!=null) l.t=Math.max(0,l.t+v); }); render(); }
async function edSave(){ document.activeElement&&document.activeElement.blur&&document.activeElement.blur(); const off=(S.song.offset||0)+(S.song.vid_off||0); const r=await api().save_user_lyric(ED.filter(l=>l.text.trim()).map(l=>({t:(l.t??0)-off, text:l.text}))); toast(r.msg); ED=null; lyKey=''; }
async function edPaste(){ const r=await api().align_paste($('#paste').value); toast(r.msg); if(r.ok){ const off=((S.song&&S.song.offset)||0)+((S.song&&S.song.vid_off)||0); ED=r.lines.map(l=>({t:l.t+off, text:l.text, set:l.ok})); EDI=Math.max(0,ED.findIndex(l=>!l.set)); if(!LY) LY={lines:[],cands:[],source:''}; render(); } }

// ---------- 歌曲庫 ----------
let LIB = [], libLang='', libText='', libFav=false;
async function delSong(btn, id){ if(!btn.classList.contains('sure')){ btn.classList.add('sure'); btn.textContent='確定刪除？'; setTimeout(()=>{ if(btn.isConnected){ btn.classList.remove('sure'); btn.textContent='刪除'; } },3000); return; } await api().delete_song(id); toast('已刪除'); loadLib(); }
async function cycleLang(id, cur){ const L=['國語','台語','粵語','日文','英文']; const v=L[(L.indexOf(cur)+1)%L.length]; await api().set_song_lang(id, v); toast(`語言改成「${v}」`); loadLib(); }
async function delNF(){ const n = await api().delete_notfound(); toast(n?`已刪除 ${n} 筆找不到歌詞的`:'沒有找不到歌詞的歌'); loadLib(); }
async function loadLib(){ LIB = await api().songs(libLang, libText, libFav); if(page==='lib') render(); }
function libPage(){
  const cnt = l => LIB.filter(x=>!l||x.lang===l).length;
  return `<div class="top"><h1>歌曲庫</h1><span class="sub">播過的歌會自動存起來</span></div>
  <div class="tools"><input class="search" placeholder="搜尋歌名、歌手，或記得的一句歌詞" value="${esc(libText)}" onchange="libText=this.value;loadLib()" style="color:var(--ink);outline:none">
    <div class="seg"><button class="${libLang?'':'on'}" onclick="libLang='';loadLib()">全部</button>${LANGS.map(l=>`<button class="${libLang===l?'on':''}" onclick="libLang='${l}';loadLib()">${l}</button>`).join('')}</div>
    <div class="seg"><button class="${libFav?'on':''}" onclick="libFav=!libFav;loadLib()">${ic('star')}只看收藏</button></div></div>
  <div style="display:flex;justify-content:flex-end;margin:-6px 0 10px"><button class="btn sm" onclick="delNF()">${ic('x')}刪除所有找不到歌詞的</button></div>
  <div class="glass table"><div class="thead"><span></span><span>歌名</span><span>歌手</span><span>語言</span><span>歌詞</span><span>正確度</span><span>熟練度</span><span>聽過</span><span>最後播放</span><span></span></div>
  ${LIB.map(s=>`<div class="trow"><div class="cover" style="width:42px;height:42px"></div><div class="nm"><b>${s.fav?'★ ':''}${esc(s.title)}</b></div><div class="ar">${esc(s.artist)}</div>
    <div><span class="lang click" title="語言標錯了？點一下換" onclick="cycleLang(${s.id},'${s.lang||''}')">${s.lang||'—'}</span></div><div><span class="pill ${s.user_edited?'info':s.kind?'ok':'bad'}">${s.user_edited?'我校正過':{word:'逐字',line:'逐句',plain:'文字'}[s.kind]||'找不到'}</span></div>
    <div class="num">${s.conf!=null?s.conf+' 分':'—'}</div><div class="meter"><i><b style="width:${s.mastery*20}%"></b></i>${s.mastery*20}%</div>
    <div class="num">${s.plays} 次</div><div class="num">${new Date(s.last_played*1000).toLocaleDateString('zh-TW')}</div><div><button class="del" onclick="delSong(this,${s.id})">刪除</button></div></div>`).join('') || '<div class="empty" style="height:200px">還沒有歌，放一首歌就會自動存進來</div>'}</div>`;
}

// ---------- 學歌練習 ----------
let LM = 'read', LSEL = null, LREP = 3, LGAP = 2, SHOW_RM = true, SHOW_TR = true, MASK = {}, REVEAL = {};
const MST = {'':['還沒練',''], practice:['練習中','warn'], ok:['已會','ok'], hard:['難句','bad']};
function maskText(t, i){
  if(REVEAL[i]) return esc(t);
  const ch=[...t]; let seed=(i+1)*7919;
  return ch.map((c,k)=>{ seed=(seed*1103515245+12345)&0x7fffffff; return (/[\p{L}\p{N}]/u.test(c) && seed%3===0) ? `<span class="hole">${esc(c)}</span>` : esc(c); }).join('');
}
function learnPage(){
  if(!LY||!S.song) return `<div class="top"><h1>學歌練習</h1></div><div class="glass empty" style="height:400px"><b>先放一首歌</b>認出歌、對到歌詞後，就可以在這裡逐句練習</div>`;
  const m=(INFO&&INFO.marks)||{}, L=LY.lines, n=L.filter(l=>l.text.trim()).length, okN=Object.values(m).filter(v=>v==='ok').length;
  const sel = LSEL ?? Math.max(0,S.idx??0), cl=L[sel]||L[0], D=S.drill, caps=S.caps||{};
  const romanNote = {'日文':'日文附羅馬拼音和中文翻譯','粵語':'粵語附粵拼','台語':'台語目前沒有可靠的自動台羅拼音，之後會再找','英文':'英文有翻譯時會一起顯示','國語':''}[S.song.lang]||'';
  return `<div class="top"><h1>學歌練習</h1><span class="sub">${esc(S.song.title)}．${esc(S.song.artist)}</span><span class="sp"></span>
    <div class="seg"><button class="${LM==='read'?'on':''}" onclick="LM='read';render()">跟著唸</button><button class="${LM==='mask'?'on':''}" onclick="LM='mask';REVEAL={};render()">遮字背詞</button><button class="${LM==='all'?'on':''}" onclick="LM='all';render()">整首看</button></div></div>
  <div class="pr">
    <div class="glass lines" id="lnbox">${L.map((l,i)=>!l.text.trim()?'':`<div class="ln ${i===sel?'on':''} ${D&&D.i===i?'drill':''} ${i===S.idx?'now':''}" onclick="LSEL=${i};render()" ondblclick="api().seek_line(${i})">
      <span class="no">${String(i+1).padStart(2,'0')}</span>
      <div><div class="o">${LM==='mask'?`<span onclick="event.stopPropagation();REVEAL[${i}]=1;render()">${maskText(l.text,i)}</span>`:esc(l.text)}</div>${SHOW_RM&&l.roman&&LM!=='mask'?`<div class="rm">${esc(l.roman)}</div>`:''}${SHOW_TR&&l.trans&&LM!=='mask'?`<div class="zh">${esc(l.trans)}</div>`:''}</div>
      <span class="pill ${MST[m[i]||''][1]}" onclick="event.stopPropagation();cycleMark(${i})" title="點一下切換：還沒練 → 練習中 → 已會">${MST[m[i]||''][0]}</span></div>`).join('')}</div>
    <div class="glass coach">
      <h3>第 ${sel+1} 句　${esc(cl.text)}</h3>
      ${D?`<div class="big-play"><button class="btn pri round" onclick="api().drill_stop()">${ic('pause')}</button><div><b style="font-size:15px">正在跟著唸第 ${D.i+1} 句</b><div style="font-size:12.5px;color:var(--ink3);margin-top:4px">${D.phase==='gap'?'換你唸':'聽一次'}．還剩 ${D.left} 次，按左邊停止</div></div></div>`
          :`<div class="big-play"><button class="btn pri round" ${caps.seek?'':'disabled'} onclick="drill(${sel})">${ic('play')}</button><div><b style="font-size:15px">跟著唸這句</b><div style="font-size:12.5px;color:var(--ink3);margin-top:4px">唱完這句會停 ${LGAP} 秒讓你跟著唸，重複 ${LREP} 次後換下一句</div></div></div>`}
      <div class="kv"><span>重複次數</span><div class="stepper"><button onclick="LREP=Math.max(1,LREP-1);render()">−</button><b>${LREP} 次</b><button onclick="LREP=Math.min(9,LREP+1);render()">+</button></div></div>
      <div class="kv"><span>句子之間停多久</span><div class="stepper"><button onclick="LGAP=Math.max(0,LGAP-1);render()">−</button><b>${LGAP} 秒</b><button onclick="LGAP=Math.min(10,LGAP+1);render()">+</button></div></div>
      <div class="kv"><span>播放程式能不能跳回這句</span><b style="color:${caps.seek?'var(--ok)':'var(--warn)'};font-weight:400">${caps.seek?esc(caps.app||'可以')+' 可以':'不行（換 YouTube 或 Spotify 網頁版就可以）'}</b></div>
      <div class="tg">顯示拼音<div class="switch ${SHOW_RM?'on':''}" onclick="SHOW_RM=!SHOW_RM;render()"></div></div>
      <div class="tg">顯示翻譯<div class="switch ${SHOW_TR?'on':''}" onclick="SHOW_TR=!SHOW_TR;render()"></div></div>
      <div style="display:flex;gap:10px;margin-top:4px"><button class="btn" style="flex:1" onclick="setMark(${sel},'ok')">${ic('check')}這句我會了</button><button class="btn" style="flex:1" onclick="setMark(${sel},'hard')">${ic('flag')}標成難句</button></div>
      <div style="display:flex;gap:10px"><button class="btn" style="flex:1" ${caps.seek?'':'disabled'} onclick="api().seek_line(${sel})">${ic('redo')}從這句開始播</button></div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><button class="btn" style="min-width:0" title="這句設為 A 點" onclick="abSet(${sel},'a')">${ic('ab')}設為 A 點</button><button class="btn" style="min-width:0" title="這句設為 B 點" onclick="abSet(${sel},'b')">${ic('ab')}設為 B 點</button>${S.ab?`<button class="btn" style="grid-column:1/3" onclick="abClear()">取消 A-B 循環</button>`:''}</div>
      <div style="margin-top:6px"><div style="display:flex;justify-content:space-between;font-size:13px;color:var(--ink2);margin-bottom:8px"><span>整首進度</span><span>已會 ${okN} 句．共 ${n} 句</span></div>
        <div class="meter"><i style="height:8px;width:100%"><b style="width:${n?okN/n*100:0}%"></b></i></div></div>
      <div style="font-size:12px;color:var(--ink3);line-height:1.6;margin-top:4px">${romanNote}${romanNote?'<br>':''}點句子選取、點兩下從那句開始播；點右邊標籤切換練習狀態</div>
    </div>
  </div>`;
}
async function abSet(i,w){ const r=await api().ab_set(i,w); toast(r.msg); }
async function abClear(){ if(S.ab){ await api().ab(); if(S.ab&&S.ab[1]==null) await api().ab(); } toast('已取消 A-B 循環'); }
async function cycleMark(i){ const cur=((INFO&&INFO.marks)||{})[i]||''; const nx={'':'practice',practice:'ok',ok:'',hard:'practice'}[cur]; await api().set_mark(i,nx); loadInfo(); }
async function setMark(i,v){ const cur=((INFO&&INFO.marks)||{})[i]||''; await api().set_mark(i, cur===v?'':v); loadInfo(); }
async function drill(i){ const r=await api().drill_start(i,LREP,LGAP); toast(r.msg); }

// ---------- 設定 ----------
let DEV = {out:[], in:[], apps:[]}, SCAN = null, AMSG = '';
let HK = [], HKREC = null;
function hkRec(a){ HKREC = a; render(); }
window.addEventListener('keydown', async e => {
  if(!HKREC) return; e.preventDefault();
  if(['Control','Alt','Shift','Meta'].includes(e.key)) return;
  if(e.key==='Escape'){ HKREC=null; render(); return; }
  const m=[]; if(e.ctrlKey) m.push('CTRL'); if(e.altKey) m.push('ALT'); if(e.shiftKey) m.push('SHIFT');
  if(!m.length){ toast('要按住 Ctrl、Alt 或 Shift 其中一個再按'); return; }
  const k = {ArrowLeft:'LEFT',ArrowRight:'RIGHT',ArrowUp:'UP',ArrowDown:'DOWN',' ':'SPACE',Home:'HOME',End:'END',PageUp:'PAGEUP',PageDown:'PAGEDOWN'}[e.key] || (e.code.startsWith('Key')?e.code.slice(3):e.code.startsWith('Digit')?e.code.slice(5):/^F\d+$/.test(e.key)?e.key:null);
  if(!k){ toast('這個鍵不能用，換一個'); return; }
  const act=HKREC; HKREC=null; HK = await api().set_hotkey(act, [...m,k].join('+'));
  const it = HK.find(x=>x.action===act); toast(it && it.ok ? '已改好' : '這組被別的程式佔用了，換一組試試'); render();
});
async function setOv(k,v){ cfg[k]=v; await api().set(k,v); await api().overlay_apply(); render(); }
async function loadSet(){ cfg = await api().settings(); DEV = await api().devices(); HK = await api().hotkey_list(); render(); }
async function setIn(v){ cfg.in_dev=v; await api().set_input(v); AMSG=''; render(); }
function setKey(k,v){ cfg[k]=v; api().set(k,v); if(k==='trad') lyKey=''; render(); }
async function scanIn(){ SCAN='run'; render(); SCAN = await api().scan_inputs(); render(); }
async function testOut(){ AMSG='播放中…'; render(); AMSG=(await api().test_output()).msg; render(); }
async function replay(){ const r = await api().replay_line(); toast(r.msg); }
function audioSec(){
  const st=S.status||{}, sel=(v,c)=>v===(c||'')?'selected':'';
  const inOpts = `<option value="" ${sel('',cfg.in_dev)}>自動：跟著 Windows 預設喇叭${DEV.default_out?'（'+esc(DEV.default_out)+'）':''}</option>
    ${DEV.out.length?`<optgroup label="播放裝置：錄它播出的聲音">${DEV.out.map(d=>`<option value="spk:${esc(d.id)}" ${sel('spk:'+d.id,cfg.in_dev)}>${esc(d.name)}</option>`).join('')}</optgroup>`:''}
    ${DEV.in.length?`<optgroup label="錄音裝置：虛擬音效線、立體聲混音、機架輸出">${DEV.in.map(d=>`<option value="mic:${esc(d.id)}" ${sel('mic:'+d.id,cfg.in_dev)}>${esc(d.name)}</option>`).join('')}</optgroup>`:''}`;
  const apps = (DEV.apps||[]).concat((st.apps||[])).filter((x,i,a)=>a.findIndex(y=>y[0]===x[0])===i);
  const appOpts = `<option value="" ${sel('',cfg.media_app)}>自動：正在播放的那個</option>${apps.map(([id,n])=>`<option value="${esc(id)}" ${sel(id,cfg.media_app)}>${esc(n)}</option>`).join('')}${cfg.media_app&&!apps.some(a=>a[0]===cfg.media_app)?`<option value="${esc(cfg.media_app)}" selected>${esc(cfg.media_app)}（目前沒開）</option>`:''}`;
  const outOpts = `<option value="" ${sel('',cfg.out_dev)}>Windows 預設喇叭</option>${DEV.out.map(d=>`<option value="${esc(d.id)}" ${sel(d.id,cfg.out_dev)}>${esc(d.name)}</option>`).join('')}`;
  const scan = SCAN==='run' ? '<div class="memo">每個裝置錄一下，大約 2 秒…</div>' : Array.isArray(SCAN) && !SCAN.length ? '<div class="memo">這台電腦找不到任何播放或錄音裝置，請到 Windows 的「設定 → 系統 → 音效」確認</div>' : Array.isArray(SCAN) ? `<div class="scan">${SCAN.sort((a,b)=>b.level-a.level).map(r=>`<div class="srow" onclick="setIn(${esc(JSON.stringify(r.spec))})"><span>${esc(r.name)}</span><i><b style="width:${Math.min(100,Math.max(0,r.level)*400)}%"></b></i><em>${r.level<0?'無法錄':r.level>0.01?'有聲音':'安靜'}</em></div>`).join('')}<div class="memo">點一個有聲音的裝置就會改用它</div></div>` : '';
  return `<div class="glass sec wide"><h3>${ic('wave')}音源</h3>
    <div class="arow"><label>辨識音源</label><select onchange="setIn(this.value)">${inOpts}</select><button class="btn" onclick="scanIn()">找出有聲音的裝置</button></div>
    <div class="ameter"><i><b id="lvbar"></b></i><span id="lvtxt">${esc(st.capture_err||st.device||'—')}</span></div>
    ${scan}
    <div class="arow"><label>跟隨的播放程式</label><select onchange="setKey('media_app',this.value)">${appOpts}</select></div>
    <div class="arow"><label>輸出裝置</label><select onchange="setKey('out_dev',this.value)">${outOpts}</select><button class="btn" onclick="testOut()">播放測試音</button></div>
    ${AMSG?`<div class="memo">${esc(AMSG)}</div>`:''}
    <div class="memo">用機架軟體或別的播放器時：辨識音源選它實際輸出到的裝置（常是虛擬音效線）。輸出裝置是「重聽這句」和測試音播出的地方；和辨識音源同一個裝置時，播放的那幾秒會暫停收音，不會錄到自己。</div>
    ${DEV.err?`<div class="memo" style="color:#ff8a7a">${esc(DEV.err)}</div>`:''}</div>`;
}
function setPage(){
  const st=S.status||{}, dev = st.asr_device==='cuda'?'顯示卡模式':st.asr_device==='cpu'?'處理器模式':(st.asr_state||'載入中');
  const opt=(k,v,t,p)=>`<div class="opt ${cfg[k]===v?'on':''}" onclick="setKey('${k}',${esc(JSON.stringify(v))})"><div class="radio"></div><div><b>${t}</b><p>${p}</p></div></div>`;
  return `<div class="top"><h1>設定</h1></div><div class="set">${audioSec()}
    <div class="glass sec"><h3>${ic('chip')}歌聲比對</h3><div class="gpu">${ic('check')}<div><b>目前：${dev}</b><div style="color:var(--ink3);font-size:12.5px;margin-top:3px">${esc(st.asr_err||st.asr_state||'')}</div></div></div>
      ${opt('asr','auto','自動（建議）','有夠力的顯示卡就用顯示卡；沒有就改用處理器，比對方法相同')}${opt('asr','cpu','只用處理器','給顯示卡很舊或是筆電用')}${opt('asr','off','關閉歌聲比對','只靠歌詞庫互相比對和歌曲長度')}<div style="color:var(--ink3);font-size:12.5px;margin-top:8px">改了之後要關掉程式再開才會套用</div></div>
    <div class="glass sec"><h3>${ic('wave')}辨識</h3>${opt('use_media',true,'媒體資訊＋聲紋都用（建議）','先讀 Windows 媒體控制的歌名，再用聲紋確認')}${opt('use_media',false,'只用聲紋','播放軟體沒有提供歌名時用')}
      <div class="tg" style="margin-top:6px">不會用麥克風收音<span style="color:var(--ink3);font-size:12.5px">只聽電腦播放的聲音</span></div>
      <div class="tg">簡體歌詞轉成繁體<div class="switch ${cfg.trad!==false?'on':''}" onclick="setKey('trad',${cfg.trad===false})"></div></div>
      <div class="tg">播過的歌自動存進歌曲庫<div class="switch ${cfg.autosave!==false?'on':''}" onclick="setKey('autosave',${cfg.autosave===false})"></div></div></div>
    <div class="glass sec"><h3>${ic('monitor')}桌面歌詞</h3>
      <div class="kv"><span>背景</span><div class="seg"><button class="${(cfg.ov_bg||'color')==='none'?'on':''}" onclick="setOv('ov_bg','none')">透明（只有字）</button><button class="${(cfg.ov_bg||'color')==='color'?'on':''}" onclick="setOv('ov_bg','color')">色塊</button></div></div>
      ${(cfg.ov_bg||'color')==='color'?`<div class="kv"><span>背景顏色</span><div style="display:flex;gap:8px;align-items:center">${['#101018','#000000','#1b2a4a','#3a1430','#ffffff'].map(c=>`<span class="sw ${(cfg.ov_bg_color||'#101018')===c?'on':''}" style="background:${c}" onclick="setOv('ov_bg_color','${c}')"></span>`).join('')}<input type="color" value="${cfg.ov_bg_color||'#101018'}" onchange="setOv('ov_bg_color',this.value)"></div></div>
      <div class="kv"><span>背景透明度</span><div style="display:flex;gap:10px;align-items:center"><input type="range" min="0" max="100" value="${Math.round((cfg.ov_opacity??0.55)*100)}" oninput="this.nextElementSibling.textContent=this.value+'%'" onchange="setOv('ov_opacity',this.value/100)"><b style="min-width:44px">${Math.round((cfg.ov_opacity??0.55)*100)}%</b></div></div>`:''}
      <div class="kv"><span>唱到的字的顏色</span><div style="display:flex;gap:8px;align-items:center">${['#ffb15c','#ff5e7e','#4ee6a4','#69c7ff','#ffe45c'].map(c=>`<span class="sw ${(cfg.ov_color||'#ffb15c')===c?'on':''}" style="background:${c}" onclick="setOv('ov_color','${c}')"></span>`).join('')}</div></div>
      <div class="tg">字加黑色描邊（背景透明時比較看得清楚）<div class="switch ${cfg.ov_outline!==false?'on':''}" onclick="setOv('ov_outline',${cfg.ov_outline===false})"></div></div>
      <div class="kv"><span>字體大小</span><div class="stepper"><button onclick="setKey('ov_font',Math.max(20,(cfg.ov_font||40)-4))">−</button><b>${cfg.ov_font||40}</b><button onclick="setKey('ov_font',Math.min(96,(cfg.ov_font||40)+4))">+</button></div></div>
      <div class="kv"><span>顯示幾行</span><div class="seg"><button class="${(cfg.ov_lines||2)==1?'on':''}" onclick="setKey('ov_lines',1)">單行</button><button class="${(cfg.ov_lines||2)==2?'on':''}" onclick="setKey('ov_lines',2)">雙行</button></div></div>
      <div style="display:flex;gap:10px;margin-top:10px"><button class="btn" onclick="overlay()">${ic('monitor')}開／關桌面歌詞</button><button class="btn" onclick="lockOv()">${ic('lock')}鎖定／解鎖</button></div>
      <div class="memo">背景、顏色、透明度改了馬上生效；字體大小和行數重開桌面歌詞後生效。鎖定後滑鼠可以直接點到下面的視窗，要再拖動時用快速鍵解鎖。歌詞太長會自動縮小，再放不下就換行，不會被截掉。</div></div>
    <div class="glass sec"><h3>${ic('keyb')}快速鍵（在別的程式裡也能按）</h3>
      <div class="memo" style="margin-bottom:8px">點按鍵就可以改，再按下新的組合（至少要有 Ctrl、Alt 或 Shift 其中一個）。</div>
      ${HK.map(h=>`<div class="tg">${esc(h.desc)}<span class="hkbtn ${HKREC===h.action?'rec':''}" onclick="hkRec('${h.action}')">${HKREC===h.action?'請按下新的組合鍵…':h.keys.map(k=>`<span class="key">${esc(k)}</span>`).join(' ')}${h.ok===false&&HKREC!==h.action?' <em style="color:var(--bad);font-style:normal;font-size:12px">被別的程式佔用，點這裡改</em>':''}</span></div>`).join('')}</div></div>`;
}

// ---------- 關於 ----------
let AB = null;
async function loadAbout(){ AB = await api().about(); render(); }
function mdLite(t){ return esc(t).replace(/^## (.*)$/gm,'<h4>$1</h4>').replace(/^# (.*)$/gm,'').replace(/^- (.*)$/gm,'<li>$1</li>').replace(/\n{2,}/g,'<br>'); }
function aboutPage(){
  if(!AB) return '<div class="top"><h1>關於</h1></div>';
  const b = AB.build||{};
  return `<div class="top"><h1>關於</h1></div><div class="about">
    <div class="glass sec ahead"><img class="logo big img" src="logo.png" alt=""><div><h2>${esc(AB.app)}</h2><p class="slogan">聽到就會唱</p>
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
  const k = d.song ? `${d.song.id}|${d.song.title}|${d.song.source}|${d.song.state}|${d.song.lang}` : '';
  if(k !== lyKey){ lyKey = k; LY = d.song && d.song.state==='ready' ? await api().lyric() : null; ED = null; LSEL = null; INFO = null; render(); loadInfo(); return; }
  const dk = JSON.stringify([d.drill&&d.drill.i, d.drill&&d.drill.phase, d.drill&&d.drill.left, d.ab, d.idx, (d.caps||{}).seek, d.playing]);
  if(dk !== window._dk){ window._dk = dk;
    if(page==='learn') render();
    if(page==='now'){ const ab=$('#abbtn'); if(ab){ ab.className='btn'+(d.ab?' on':''); ab.innerHTML=ic('ab')+'<span class="lbl">'+abLabel()+'</span>'; } const c=$('.bar .c'); if(c) c.innerHTML=ctlBtns(); const t=$('#trk'); if(t){ t.querySelectorAll('em,i.abseg').forEach(e=>e.remove()); t.insertAdjacentHTML('beforeend', markers()); } } }
  const sig = JSON.stringify([page, d.song&&d.song.via, d.song&&d.song.conf, d.song&&d.song.asr, d.song&&d.song.offset, (d.status||{}).app, (d.status||{}).capture_err, d.playing]);
  const lb=$('#lvbar'); if(lb){ const lv=((d.status||{}).level)||0; lb.style.width=Math.min(100,lv*400)+'%'; const lt=$('#lvtxt'); if(lt) lt.textContent=((d.status||{}).capture_err)||((d.status||{}).device)||'—'; }
  if(sig !== lastSig){ lastSig = sig; $('#side').innerHTML = side();
    if(page==='now'){ const o=$('#offv'); /* 只更新會變的小地方，避免歌詞跳動 */ if(o && d.song) o.textContent=`延遲 ${d.song.offset.toFixed(1)} 秒`; }
    else if(page==='lib'||page==='about') render(); }
};
function nudge(v){ api().nudge(v); }
function useCand(i){ api().use_candidate(i); toast('已改用這份歌詞'); lyKey=''; }
async function overlay(){ const on = await api().toggle_overlay(); toast(on?'桌面歌詞已開啟':'桌面歌詞已關閉'); }
async function lockOv(){ const on = await api().lock_overlay(); toast(on?'桌面歌詞已鎖定，滑鼠可點到下面的視窗':'桌面歌詞已解鎖（或還沒開啟）'); }
document.body.insertAdjacentHTML('beforeend','<div class="toast" id="toast"></div>');
window.addEventListener('pywebviewready', ()=>{ render(); });
window.addEventListener('resize', ()=>{ const w=$('#lyw'); if(w) w._cur=-2; });
render(); requestAnimationFrame(frame);
