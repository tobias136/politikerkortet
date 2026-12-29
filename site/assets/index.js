{
const {D,byId,esc,norm,tal,pk,url,av,foKnapp,ritaFoljer,foljer,satt,nytt,jamfor,huvud,periodVal,lager,slug}=PK;
const $=i=>document.getElementById(i),P=D.personer;
const valdPer=PK.stdPer;
const mott=(p,per)=>(p.statsrad&&per===D.perioder[0])?null:p.perioder?.[per];
const kort=p=>{const per=mott(p,valdPer)?valdPer:D.perioder.find(x=>mott(p,x));if(!per)return p.position;const r=p.perioder[per];return `${tal(r.aktivitet)} insatser ${per}`};
const rad=(p,extra)=>`<div class="rad">${av(p,56)}<div><a href="${url(p)}">${esc(p.namn)}</a><div class="fine pt ${pk(p.parti_kort)}"><span class="sw"></span><span>${esc(p.parti)}, ${kort(p)}</span></div>${extra||''}</div>${foKnapp(p)}</div>`;

/* kammaren: en plats per tjänstgörande ledamot, ordnade efter parti */
{const ORD=['V','S','MP','C','L','KD','M','SD'];const led=P.filter(p=>!p.statsrad),har=Object.keys(D.mandat||{}).length>0;
 const antal=Object.fromEntries(ORD.map(k=>[k,Math.max(har?D.mandat[k]||0:0,led.filter(p=>p.parti_kort===k).length)]));
 const tot=ORD.reduce((s,k)=>s+antal[k],0);const R=9,r0=136,dr=19;const rad_=[...Array(R)].map((_,i)=>r0+i*dr),sum=rad_.reduce((a,b)=>a+b,0);
 let kvar=tot;const pl=[];rad_.forEach((r,i)=>{const n=i===R-1?kvar:Math.round(tot*r/sum);kvar-=n;for(let j=0;j<n;j++){const a=Math.PI*(1-(n>1?j/(n-1):.5));pl.push({a,x:300+r*Math.cos(a),y:302-r*Math.sin(a)})}});
 pl.sort((p,q)=>q.a-p.a||p.y-q.y);
 let i=0;for(const k of ORD){const mina=led.filter(p=>p.parti_kort===k),n=antal[k];const steg=n/Math.max(mina.length,1);const pa=new Map(mina.map((p,j)=>[Math.min(n-1,Math.floor(j*steg+steg/2)),p]));for(let j=0;j<n;j++,i++){pl[i].k=k;pl[i].p=mina.length===n?mina[j]:pa.get(j)}}
 const svg=$('kammare');svg.innerHTML=pl.map((s,n)=>`<circle class="${pk(s.k)}${s.p?'':' t'}" data-n="${n}" cx="${s.x.toFixed(1)}" cy="${s.y.toFixed(1)}" r="${s.p&&led.length<tot*.6?8.6:7.6}"/>`).join('');
 const med=pl.map((s,n)=>({...s,n})).filter(s=>s.p);let nu=null;
 const visa=s=>{if(!s||s===nu)return;nu=s;svg.querySelector('.kopia')?.remove();svg.querySelector('.on')?.classList.remove('on');const c=svg.children[s.n];c.classList.add('on');svg.appendChild(c.cloneNode()).classList.add('kopia');const p=s.p;
  $('plats').innerHTML=`${av(p,58)}<a href="${url(p)}">${esc(p.namn)}</a><span class="mut">${esc(p.parti)}<br>${esc(p.valkrets||'')}</span>`};
 const nara=(e,max)=>{const m=svg.getScreenCTM().inverse(),q=new DOMPoint(e.clientX,e.clientY).matrixTransform(m);let b=null,d=max;for(const s of med){const l=Math.hypot(s.x-q.x,s.y-q.y);if(l<d){d=l;b=s}}return b};
 svg.addEventListener('pointermove',e=>{if(e.pointerType==='mouse')visa(nara(e,26))});
 svg.addEventListener('click',e=>{const s=nara(e,46);if(!s)return;if(e.pointerType==='mouse'||e.detail===0)location.href=url(s.p);else visa(s)});
 const mest=[...med].sort((a,b)=>(b.p.perioder?.[valdPer]?.anforanden||0)-(a.p.perioder?.[valdPer]?.anforanden||0))[0];visa(mest);
 $('partival').innerHTML=ORD.filter(k=>antal[k]).map(k=>{const n=led.find(p=>p.parti_kort===k)?.parti||k;return `<li class="${pk(k)}"><a href="politiker.html#parti-${k.toLowerCase()}" title="${esc(n)}"><span class="sw"></span>${k} <small>${antal[k]}</small><span class="sr"> ledamöter, ${esc(n)}</span></a></li>`}).join('');
 $('kamnot').textContent=led.length<tot?`En prick per ledamot, ordnade efter parti. De ${led.length} starka prickarna har en profil, resten är på väg in.`:'En prick per ledamot, ordnade efter parti. Klicka på en för att öppna profilen.';
}

/* du följer */
const ritaF=()=>{const l=Object.keys(foljer()).map(i=>byId.get(i)).filter(Boolean);$('foljer').hidden=!l.length;$('foljer-l').innerHTML=l.map(p=>{const n=nytt(p.id);return rad(p,`<div class="${n.length?'ny':'fine'}">${n.length?'Nytt: '+esc(n.join(', ')):'Inget nytt sedan sist'}</div>`)}).join('');ritaFoljer()};
ritaF();addEventListener('pk-foljer',ritaF);

/* valkrets */
{const vk=[...new Set(P.map(p=>p.valkrets).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'sv'));const n=v=>P.filter(p=>p.valkrets===v);const s=$('vk');
 s.innerHTML=vk.map(v=>`<option>${esc(v)}</option>`).join('');const sparad=lager.las('pk-valkrets',null);s.value=vk.includes(sparad)?sparad:[...vk].sort((a,b)=>n(b).length-n(a).length)[0];
 let alla=false;const rita=()=>{const l=n(s.value),v=alla?l:l.slice(0,8);$('vk-l').innerHTML=`<div class="vg">${v.map(p=>rad(p)).join('')}</div>`+(l.length>8?`<button type="button" class="b" id="vk-mer">${alla?'Visa färre':`Visa alla ${l.length}`}</button>`:'');$('vk-mer')?.addEventListener('click',()=>{alla=!alla;rita();$('vk-mer').focus()});ritaFoljer()};s.addEventListener('change',()=>{alla=false;lager.spara('pk-valkrets',s.value);rita()});rita();
 $('vk-alla').addEventListener('click',()=>{n(s.value).forEach(p=>{if(!foljer()[p.id])satt(p.id,true)})});}

/* topplistor */
{const T=[['anforanden','Flest anföranden'],['motioner','Flest motioner'],['narvaro','Högst närvaro vid voteringar'],['fragor','Flest skriftliga frågor']];
 const rita=per=>{$('topp-l').innerHTML=T.filter(([k])=>P.some(p=>mott(p,per)?.[k]!=null)).slice(0,3).map(([k,t])=>{const m=PK.MATT.find(x=>x.k===k);const l=P.filter(p=>mott(p,per)&&p.perioder[per][k]!=null&&(k!=='narvaro'||p.perioder[per].mojliga>=18)).sort((a,b)=>b.perioder[per][k]-a.perioder[per][k]).slice(0,5);const max=k==='narvaro'?1:l[0]?.perioder[per][k]||1;
  return `<div><h3>${t}</h3><ol>${l.map(p=>`<li class="${pk(p.parti_kort)}"><span class="n"><a href="${url(p)}">${esc(p.namn)} (${esc(p.parti_kort)})</a><b class="num">${m.f(p.perioder[per])}</b></span><span class="bar"><i style="width:${p.perioder[per][k]/max*100}%"></i></span></li>`).join('')}</ol><a class="alla" href="politiker.html#sort-${k}">Se hela listan</a></div>`}).join('');
  const antal=P.filter(p=>mott(p,per)).length;$('topp-not').textContent=`Bland ${antal} ledamöter på sajten ${per}. Många motioner eller inlägg säger hur mycket någon lagt fram, inte hur bra det är. Frånvaro kan vara överenskommen mellan partierna.`};
 periodVal($('topp-per'),valdPer,rita);rita(valdPer);}

/* jämför */
{const l=P.filter(p=>mott(p,valdPer)).sort((a,b)=>a.namn.localeCompare(b.namn,'sv'));const o=l.map(p=>`<option value="${esc(p.id)}">${esc(p.namn)} (${esc(p.parti_kort)})</option>`).join('');$('ja').innerHTML=$('jb').innerHTML=o;
 const t=[...l].sort((a,b)=>b.perioder[valdPer].anforanden-a.perioder[valdPer].anforanden);const b=t.find(p=>p.parti_kort!==t[0]?.parti_kort)||t[1];
 if(t[0]&&b){$('ja').value=t[0].id;$('jb').value=b.id;const rita=()=>{const x=byId.get($('ja').value),y=byId.get($('jb').value);$('jh').innerHTML=huvud(x)+huvud(y);$('jl').innerHTML=jamfor(x,y,valdPer);$('jo').href=`jamfor.html#${x.id}-${y.id}`};$('jamfor').addEventListener('change',rita);rita()}else $('jamfor').hidden=true;}
}
