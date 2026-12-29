{
const {D,byId,esc,jamfor,huvud,periodVal,kopiera}=PK;const $=i=>document.getElementById(i);
const l=D.personer.filter(p=>Object.keys(p.perioder||{}).length).sort((a,b)=>a.namn.localeCompare(b.namn,'sv'));
$('ja').innerHTML=$('jb').innerHTML=l.map(p=>`<option value="${esc(p.id)}">${esc(p.namn)} (${esc(p.parti_kort)})</option>`).join('');
let per=D.perioder.find(p=>l.some(x=>(x.perioder[p]?.mojliga||0)>=100))||D.perioder[0];
const las=()=>{const [a,b]=location.hash.slice(1).split('-').map(i=>byId.get(i)).map(p=>p&&l.includes(p)?p:null);const t=[...l].sort((x,y)=>(y.perioder[per]?.anforanden||0)-(x.perioder[per]?.anforanden||0));const A=a||t[0],B=b||t.find(p=>p!==A&&p.parti_kort!==A.parti_kort)||t[1];$('ja').value=A.id;$('jb').value=B.id};
const rita=()=>{const x=byId.get($('ja').value),y=byId.get($('jb').value);$('jh').innerHTML=huvud(x)+huvud(y);$('jl').innerHTML=jamfor(x,y,per);
  const F=[['Valkrets',p=>p.valkrets],['Född',p=>p.fodd],['I riksdagen första gången',p=>p.sedan],['Utskott just nu',p=>(p.utskott||[]).join(', ')]];
  $('jf').innerHTML=`<div class="vs" style="border:0">${F.map(([k,f])=>`<div class="r"><div class="v va t">${esc(f(x)||'–')}</div><div class="k">${k}</div><div class="v t">${esc(f(y)||'–')}</div></div>`).join('')}</div>`};
const spara=()=>{try{history.replaceState(null,'','#'+$('ja').value+'-'+$('jb').value)}catch(e){}};
if(l.length>1){las();periodVal($('jp'),per,p=>{per=p;rita()});rita();document.querySelector('.pair').addEventListener('change',()=>{spara();rita()});addEventListener('hashchange',()=>{las();rita()});$('jk').addEventListener('click',e=>{spara();kopiera(e.currentTarget,location.href)})}
}
