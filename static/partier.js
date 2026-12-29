{
const D=JSON.parse(document.getElementById('parti-data').textContent),{esc,pk}=PK,$=i=>document.getElementById(i);
const M=[{k:'narvaro',n:'Närvaro',f:r=>r.narvaro==null?null:r.narvaro*100,e:' %',d:0,max:100,t:'Andel voteringar där partiets ledamöter röstade ja, nej eller avstod. Frånvaro kan vara överenskommen mellan partierna.'},
 {k:'linje',n:'Röster med partiet',f:r=>r.linje==null?null:r.linje*100,e:' %',d:1,max:100,t:'Andel röster där ledamoten röstade som flertalet i sitt parti.'},
 {k:'anforanden_per',n:'Anföranden',f:r=>r.anforanden_per,e:'',d:1,t:'Anföranden i kammaren, i snitt per ledamot.'},{k:'motioner_per',n:'Motioner',f:r=>r.motioner_per,e:'',d:1,t:'Motioner, i snitt per ledamot. Partier i regeringen lägger fram förslag på andra sätt och skriver ofta färre.'},
 {k:'fragor_per',n:'Skriftliga frågor',f:r=>r.fragor_per,e:'',d:1,t:'Skriftliga frågor till statsråd, i snitt per ledamot. Verktyget används mest av oppositionen.'},{k:'interpellationer_per',n:'Interpellationer',f:r=>r.interpellationer_per,e:'',d:1,t:'Interpellationer till statsråd, i snitt per ledamot. Verktyget används mest av oppositionen.'}];
const har=D.perioder.flatMap(p=>p.rader);const K=M.filter(m=>har.some(r=>m.f(r)!=null));
$('period').innerHTML=D.perioder.map((p,i)=>`<option value="${i}">${esc(p.period)}${i?'':' (pågår)'}</option>`).join('');
const st=D.perioder.findIndex(p=>p.rader.some(r=>r.mojliga/r.personer>=100));$('period').value=st<0?Math.min(1,D.perioder.length-1):st;let m=K[0];
$('matt').innerHTML=K.map((x,i)=>`<button type="button" data-i="${i}" aria-pressed="${!i}">${x.n}</button>`).join('');
const v=(x,r)=>{const n=x.f(r);return n==null?'–':n.toLocaleString('sv-SE',{minimumFractionDigits:x.d,maximumFractionDigits:x.d})+x.e};
const rita=()=>{const p=D.perioder[+$('period').value];if(!p)return;const R=[...p.rader].sort((a,b)=>(m.f(b)??-1)-(m.f(a)??-1)),max=m.max||Math.max(...R.map(r=>m.f(r)||0))||1;
 const u=r=>r.mandat!=null&&r.personer<r.mandat?`${r.personer} av ${r.mandat} ledamöter med`:`${r.personer} ${r.personer===1?'ledamot':'ledamöter'} med`;
 $('stapel').innerHTML=R.map(r=>`<div class="sr2 ${pk(r.kort)}${r.personer<3?' fa':''}"><div><a href="politiker.html#parti-${r.kort.toLowerCase()}">${esc(r.namn)}</a><small>${u(r)}</small></div><div class="bar"><i style="width:${(m.f(r)||0)/max*100}%"></i></div><b class="num">${v(m,r)}</b></div>`).join('');
 $('mnot').textContent=m.t+(R.some(r=>r.personer<3)?' Bleka staplar bygger på färre än tre ledamöter och säger lite om partiet.':'');
 $('hv').innerHTML='<th scope="col">Parti</th>'+K.map(x=>`<th scope="col">${x.n}</th>`).join('');
 $('rader').innerHTML=p.rader.map(r=>`<tr><th scope="row"><span class="pt ${pk(r.kort)}"><span class="sw"></span><span data-k="${esc(r.kort)}">${esc(r.namn)}</span></span></th>${K.map(x=>`<td>${v(x,r)}</td>`).join('')}</tr>`).join('')};
$('matt').addEventListener('click',e=>{const b=e.target.closest('[data-i]');if(!b)return;m=K[+b.dataset.i];$('matt').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));rita()});
$('period').addEventListener('change',rita);rita();
}
