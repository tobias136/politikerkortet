{
const {D,esc,norm,slug,pk,url,av,MATT,foKnapp,ritaFoljer,foljer,lager}=PK;
const $=i=>document.getElementById(i),P=D.personer;
const KOL=MATT.filter(m=>m.k!=='mot_partiet'||P.some(p=>D.perioder.some(x=>p.perioder?.[x]?.mot_partiet!=null)));
const uniq=a=>[...new Set(a.filter(Boolean))].sort((x,y)=>x.localeCompare(y,'sv'));
const add=(id,v,t=x=>x)=>$(id).insertAdjacentHTML('beforeend',v.map(x=>`<option value="${esc(x)}">${esc(t(x))}</option>`).join(''));
const namn=Object.fromEntries(P.map(p=>[p.parti_kort,p.parti]));
add('parti',uniq(P.map(p=>p.parti_kort)),k=>`${namn[k]} (${k})`);add('valkrets',uniq(P.map(p=>p.valkrets)));add('utskott',uniq(P.flatMap(p=>p.utskott||[])));
add('period',D.perioder,p=>p+(p===D.perioder[0]?' (pågår)':''));add('sort',['namn',...KOL.map(m=>m.k)],k=>k==='namn'?'Namn':KOL.find(m=>m.k===k).n);
const STD={q:'',parti:'',valkrets:'',utskott:'',period:D.perioder.find(p=>P.some(x=>(x.perioder?.[p]?.mojliga||0)>=100))||D.perioder[0],sort:'namn',dir:1,bara:false};
let st={...STD,...lager.las('pk-lista',{})};
/* länkar som politiker.html#parti-s och #sort-motioner */
const h=location.hash.slice(1);if(h){const i=h.indexOf('-'),t=h.slice(0,i),v=h.slice(i+1);const o=['parti','valkrets','utskott'].includes(t)&&[...$(t).options].find(x=>x.value&&slug(x.value)===v);if(o)st={...STD,[t]:o.value};if(t==='sort'&&KOL.some(m=>m.k===v))st={...STD,sort:v,dir:-1}}
for(const k of ['q','parti','valkrets','utskott','period','sort']){$(k).value=st[k];if($(k).value!==st[k]){$(k).value=STD[k];st[k]=STD[k]}}$('bara').checked=st.bara;
const val=(p,k)=>k==='namn'?null:(p.statsrad&&st.period===D.perioder[0])?null:p.perioder?.[st.period]?.[k]??null;
const efter=n=>n.split(' ').pop()+' '+n;
const rita=()=>{lager.spara('pk-lista',st);const q=norm(st.q.trim()),f=foljer();
  const l=P.filter(p=>(!q||norm(p.namn).includes(q))&&(!st.parti||p.parti_kort===st.parti)&&(!st.valkrets||p.valkrets===st.valkrets)&&(!st.utskott||(p.utskott||[]).includes(st.utskott))&&(!st.bara||f[p.id]));
  l.sort((a,b)=>{if(st.sort==='namn')return efter(a.namn).localeCompare(efter(b.namn),'sv')*st.dir;const x=val(a,st.sort),y=val(b,st.sort);return x==null?(y==null?0:1):y==null?-1:(x-y)*st.dir||efter(a.namn).localeCompare(efter(b.namn),'sv')});
  $('antal').textContent=`${l.length} av ${P.length} politiker`;
  const th=(k,n,c='')=>`<th scope="col" class="${c}"${st.sort===k?` aria-sort="${st.dir<0?'descending':'ascending'}"`:''}><button type="button" data-s="${k}">${n}</button></th>`;
  $('lista').innerHTML=l.length?`<table><thead><tr>${th('namn','Namn')}<th class="vl" scope="col"><span class="fine">Valkrets</span></th>${KOL.map(m=>th(m.k,m.kort)).join('')}<th><span class="sr">Följ</span></th></tr></thead><tbody>${l.map(p=>{const r=p.perioder?.[st.period];const min=p.statsrad&&st.period===D.perioder[0];
    return `<tr><td><div class="pe">${av(p,48)}<div><a href="${url(p)}">${esc(p.namn)}</a><div class="fine pt ${pk(p.parti_kort)}"><span class="sw"></span><span>${esc(p.parti)}${p.position!=='Riksdagsledamot'?', '+esc(p.position.toLowerCase()):''}</span></div></div></div></td><td class="vl">${esc(p.valkrets||'')}</td>${!r||min?KOL.map(m=>`<td class="na${st.sort===m.k?' s':''}" data-l="${m.kort}">–</td>`).join(''):KOL.map(m=>`<td class="${st.sort===m.k?'s':''}" data-l="${m.kort}">${m.f(r)}</td>`).join('')}<td>${foKnapp(p)}</td></tr>`}).join('')}</tbody></table>`:`<p class="tom">${st.bara&&!Object.keys(f).length?'Du följer ingen än. Tryck på Följ vid ett namn, så samlas de här.':'Ingen politiker matchar filtren.'}</p>`;
  ritaFoljer()};
const satt=(k,dir)=>{if(dir!=null)st.dir=dir;else st.dir=st.sort===k?-st.dir:k==='namn'?1:-1;st.sort=k;$('sort').value=k;rita()};
$('f').addEventListener('input',e=>{const k=e.target.id;if(k==='sort')return satt(e.target.value,e.target.value==='namn'?1:-1);st[k]=k==='bara'?e.target.checked:e.target.value;rita()});
$('f').addEventListener('submit',e=>e.preventDefault());
$('lista').addEventListener('click',e=>{const b=e.target.closest('[data-s]');if(b){satt(b.dataset.s);$('lista').querySelector(`[data-s="${b.dataset.s}"]`).focus()}});
$('rensa').addEventListener('click',()=>{st={...STD};for(const k of ['q','parti','valkrets','utskott','period','sort'])$(k).value=st[k];$('bara').checked=false;rita()});
addEventListener('pk-foljer',()=>{if(st.bara)rita()});
rita();
}
