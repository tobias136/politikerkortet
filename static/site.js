/* Politikerkortet: funktioner som alla sidor delar. Kräver assets/data.js och settings.js. */
const PK=(()=>{
  const root=document.documentElement.dataset.root||'';
  const D=window.PK_DATA||{personer:[],perioder:[]};
  const S=Object.assign({visaPortratt:true,visaAnnonser:false},window.PK_SETTINGS||{});
  const byId=new Map(D.personer.map(p=>[p.id,p]));
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const norm=s=>String(s??'').toLocaleLowerCase('sv').normalize('NFD').replace(/[\u0300-\u036f]/g,'');
  const slug=s=>norm(s).replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
  const tal=(v,d=0)=>v==null?'–':v.toLocaleString('sv-SE',{maximumFractionDigits:d});
  const pk=p=>'p-'+(/^(S|V|MP|C|L|KD|M|SD)$/.test(p)?p:'X');
  const url=p=>`${root}p/${encodeURIComponent(p.id)}.html`;
  const av=(p,s=52)=>`<span class="av ${pk(p.parti_kort)}" style="--s:${s}px" aria-hidden="true">${esc(p.initialer)}${S.visaPortratt!==false&&p.bild_url?`<img src="${esc(p.bild_url)}" alt="" loading="lazy" onerror="this.remove()">`:''}</span>`;
  const MATT=[
    {k:'narvaro',n:'Närvaro vid voteringar',kort:'Närvaro',f:r=>r.narvaro==null?'–':tal(r.narvaro*100)+' %',u:r=>r.mojliga?`${tal(r.rostade)} av ${tal(r.mojliga)}`:'',max:1},
    {k:'anforanden',n:'Anföranden',kort:'Anföranden'},{k:'motioner',n:'Motioner',kort:'Motioner'},
    {k:'fragor',n:'Skriftliga frågor',kort:'Frågor'},{k:'interpellationer',n:'Interpellationer',kort:'Interpellationer'},
    {k:'mot_partiet',n:'Röster mot partiet',kort:'Mot partiet',f:r=>r.mot_partiet==null?'–':tal(r.mot_partiet*100,1)+' %',u:r=>r.med_linje?`${tal(r.avvikelser)} av ${tal(r.med_linje)}`:''}
  ].map(m=>({f:r=>tal(r[m.k]),u:()=>'',...m}));
  const stdPer=(D.perioder.find(p=>D.personer.some(x=>(x.perioder?.[p]?.mojliga||0)>=100)))||D.perioder[1]||D.perioder[0];
  const lager={las(k,d){try{return JSON.parse(localStorage.getItem(k))??d}catch(e){return d}},spara(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}};

  /* Följ: sparas bara i besökarens webbläsare, med de tal som gällde vid senaste besöket */
  const bild=p=>{const r=p.perioder?.[D.perioder[0]]||{};return {anforanden:r.anforanden||0,motioner:r.motioner||0,fragor:r.fragor||0,interpellationer:r.interpellationer||0,beslut:p.beslut||0,handelser:p.handelser||0}};
  const foljer=()=>lager.las('pk-foljer',{});
  const satt=(id,on)=>{const f=foljer();on?f[id]=bild(byId.get(id)||{}):delete f[id];lager.spara('pk-foljer',f);ritaFoljer();dispatchEvent(new Event('pk-foljer'))};
  const sett=id=>{const f=foljer();if(f[id]&&byId.has(id)){f[id]=bild(byId.get(id));lager.spara('pk-foljer',f)}};
  const nytt=id=>{const f=foljer()[id],p=byId.get(id);if(!f||!p)return [];const n=bild(p),ord={anforanden:['anförande','anföranden'],motioner:['motion','motioner'],fragor:['skriftlig fråga','skriftliga frågor'],interpellationer:['interpellation','interpellationer'],beslut:['beslut','beslut'],handelser:['händelse','händelser']};
    return Object.keys(ord).filter(k=>n[k]>(f[k]||0)).map(k=>{const d=n[k]-(f[k]||0);return `${d} ${ord[k][d===1?0:1]}`})};
  const foKnapp=p=>`<button type="button" class="fo" data-folj="${esc(p.id)}" aria-pressed="false" aria-label="Följ ${esc(p.namn)}">Följ</button>`;
  const ritaFoljer=()=>{const f=foljer();document.querySelectorAll('[data-folj]').forEach(b=>{const on=!!f[b.dataset.folj];b.setAttribute('aria-pressed',on);const t=b.querySelector('span')||b;t.textContent=on?'Följer':'Följ'})};
  document.addEventListener('click',e=>{const b=e.target.closest('[data-folj]');if(b)satt(b.dataset.folj,!foljer()[b.dataset.folj])});

  /* Sökfält med förslag */
  const traff=(q,n=8)=>{q=norm(q.trim());if(!q)return [];return D.personer.map(p=>{const t=norm(p.namn);const i=t.startsWith(q)?0:t.split(' ').some(w=>w.startsWith(q))?1:t.includes(q)?2:norm(p.valkrets).includes(q)||norm(p.parti)===q?3:9;return [i,p]}).filter(x=>x[0]<9).sort((a,b)=>a[0]-b[0]).slice(0,n).map(x=>x[1])};
  const sok=(box,valj)=>{const inp=box.querySelector('input'),ul=box.querySelector('ul');let hits=[],ix=-1;
    const stang=()=>{ul.hidden=true;inp.setAttribute('aria-expanded','false');inp.removeAttribute('aria-activedescendant');ix=-1};
    const rita=()=>{hits=traff(inp.value);if(!inp.value.trim())return stang();
      ul.innerHTML=hits.length?hits.map((p,i)=>`<li role="option" id="${ul.id}-${i}" data-i="${i}" aria-selected="${i===ix}">${av(p,40)}<span><b>${esc(p.namn)}</b><small>${esc(p.parti)}${p.valkrets?', '+esc(p.valkrets):''}</small></span></li>`).join(''):`<li role="option" aria-disabled="true" aria-selected="false">Ingen träff bland de ${D.personer.length} profiler som finns.</li>`;
      ul.hidden=false;inp.setAttribute('aria-expanded','true');ix>=0?inp.setAttribute('aria-activedescendant',`${ul.id}-${ix}`):inp.removeAttribute('aria-activedescendant')};
    const ta=i=>{const p=hits[i];if(p){stang();valj(p,inp)}};
    inp.addEventListener('input',()=>{ix=-1;rita()});
    inp.addEventListener('keydown',e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){if(!hits.length)return;e.preventDefault();ix=(ix+(e.key==='ArrowDown'?1:-1)+hits.length)%hits.length;rita();ul.children[ix]?.scrollIntoView({block:'nearest'})}else if(e.key==='Enter'){if(inp.value.trim()){e.preventDefault();ta(Math.max(ix,0))}}else if(e.key==='Escape')stang()});
    ul.addEventListener('pointerdown',e=>{e.preventDefault()});
    ul.addEventListener('click',e=>{const li=e.target.closest('[data-i]');if(li)ta(+li.dataset.i)});
    inp.addEventListener('blur',()=>setTimeout(stang,120))};
  const oppna=p=>{location.href=url(p)};

  /* Jämförelse: två personer sida vid sida under en mandatperiod */
  const huvud=p=>`<div class="ph">${av(p,64)}<div><a href="${url(p)}">${esc(p.namn)}</a><div class="fine pt ${pk(p.parti_kort)}"><span class="sw"></span>${esc(p.parti)}</div></div></div>`;
  const jamfor=(a,b,per)=>{const x=a.perioder?.[per],y=b.perioder?.[per];
    const cell=(p,r,m,max,c)=>r&&r[m.k]!=null?`<div class="v ${c} ${pk(p.parti_kort)}"><span class="num">${m.f(r)}</span><span class="bar">${r[m.k]?`<i style="width:${Math.min(100,r[m.k]/max*100)}%"></i>`:''}</span>${m.u(r)?`<small class="num">${m.u(r)}</small>`:''}</div>`:`<div class="v ${c}"><small>${r?'Inte hämtat':'Satt inte i riksdagen eller mäts inte'}</small></div>`;
    return `<div class="vs">${MATT.filter(m=>(x&&x[m.k]!=null)||(y&&y[m.k]!=null)).map(m=>{const max=m.max||Math.max(x?.[m.k]||0,y?.[m.k]||0);return `<div class="r">${cell(a,x,m,max,'va')}<div class="k">${m.n}</div>${cell(b,y,m,max,'vb')}</div>`}).join('')||'<p class="note">Ingen av dem har uppgifter för den här mandatperioden. Välj en annan period.</p>'}</div>`};
  const periodVal=(el,val,cb)=>{el.innerHTML=D.perioder.map((p,i)=>`<button type="button" data-per="${esc(p)}" aria-pressed="${p===val}">${esc(p)}${i?'':' (pågår)'}</button>`).join('');el.onclick=e=>{const b=e.target.closest('[data-per]');if(!b)return;el.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));cb(b.dataset.per)}};
  const kopiera=async(b,text)=>{const t=b.querySelector('span')||b,f=t.textContent;try{await navigator.clipboard.writeText(text);t.textContent='Länken är kopierad'}catch(e){t.textContent='Det gick inte att kopiera'}setTimeout(()=>t.textContent=f,2200)};

  document.addEventListener('DOMContentLoaded',()=>{
    document.querySelectorAll('.cb[data-oppna]').forEach(b=>sok(b,oppna));
    document.querySelectorAll('[data-bild]').forEach(e=>{if(S.visaPortratt===false)return;const im=new Image();im.alt=e.dataset.alt||'';im.onload=()=>{e.appendChild(im);document.querySelectorAll('[data-fotokredit]').forEach(x=>x.hidden=false)};im.src=e.dataset.bild});
    if(S.visaAnnonser)document.querySelectorAll('[data-annons]').forEach(e=>{e.hidden=false});
    ritaFoljer()});
  return {stdPer,D,S,byId,esc,norm,slug,tal,pk,url,av,MATT,lager,foljer,satt,sett,nytt,foKnapp,ritaFoljer,sok,jamfor,huvud,periodVal,kopiera};
})();
