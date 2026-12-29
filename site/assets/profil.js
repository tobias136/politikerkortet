{
const {D,byId,esc,pk,url,av,sett,foKnapp,ritaFoljer,kopiera}=PK;
const me=byId.get(window.PK_ID);
/* mandatperiod i nyckeltalen */
const seg=document.getElementById('kt-per');
const rita=()=>{for(const el of document.querySelectorAll('.panel:not([hidden]) .strip')){const k=el.dataset.k,per=el.dataset.per,w=el.clientWidth;if(!w||!me)continue;
  const v=D.personer.filter(p=>p.id!==me.id&&p.perioder?.[per]?.[k]!=null&&!(p.statsrad&&per===D.perioder[0])).map(p=>p.perioder[per][k]),m=me.perioder[per][k];
  const max=k==='narvaro'?1:Math.max(...v,m,k==='mot_partiet'?.01:1),x=n=>4+(w-8)*n/max;
  el.innerHTML=`<svg viewBox="0 0 ${w} 36"><line class="ax" x1="0" x2="${w}" y1="33" y2="33"/>${v.map(n=>`<line class="o" x1="${x(n).toFixed(1)}" x2="${x(n).toFixed(1)}" y1="13" y2="32"/>`).join('')}<rect class="me" x="${(x(m)-4).toFixed(1)}" y="2" width="8" height="31"/></svg>`}};
seg?.addEventListener('click',e=>{const b=e.target.closest('[data-p]');if(!b)return;seg.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));document.querySelectorAll('.panel').forEach(p=>p.hidden=p.dataset.panel!==b.dataset.p);rita()});
const ro=new ResizeObserver(rita);ro.observe(document.querySelector('.ct section'));rita();
document.getElementById('dela').addEventListener('click',e=>kopiera(e.currentTarget,location.href.split('#')[0]));
if(me){sett(me.id);
  const fler=D.personer.filter(p=>p.id!==me.id&&(me.valkrets?p.valkrets===me.valkrets:p.parti_kort===me.parti_kort)).slice(0,5);
  if(fler.length)document.getElementById('mer-l').innerHTML=fler.map(p=>`<div class="rad">${av(p,48)}<div><a href="${url(p)}">${esc(p.namn)}</a><div class="fine pt ${pk(p.parti_kort)}"><span class="sw"></span>${esc(p.parti)}</div></div>${foKnapp(p)}</div>`).join('');else document.getElementById('mer').hidden=true;
  ritaFoljer()}else document.getElementById('mer').hidden=true;
document.querySelectorAll('.sc').forEach(e=>{e.tabIndex=0;e.setAttribute('role','region');e.setAttribute('aria-label',(e.closest('section,div')&&e.previousElementSibling?.previousElementSibling?.matches('h3')?e.previousElementSibling.previousElementSibling.textContent:e.previousElementSibling?.textContent||'Tabell').slice(0,60)+', kan rullas i sidled')});
/* markera avsnittet i menyn */
const links=[...document.querySelectorAll('.sec a')],mal=links.map(a=>document.getElementById(a.hash.slice(1)));
let nu=null;const mark=()=>{let i=0;mal.forEach((t,j)=>{if(t.getBoundingClientRect().top<=110)i=j});if(innerHeight+scrollY>=document.documentElement.scrollHeight-4)i=links.length-1;if(i===nu)return;nu=i;links.forEach((a,j)=>j===i?a.setAttribute('aria-current','true'):a.removeAttribute('aria-current'));const a=links[i],n=a.parentElement;if(a.offsetLeft<n.scrollLeft||a.offsetLeft+a.offsetWidth>n.scrollLeft+n.clientWidth)n.scrollLeft=a.offsetLeft-60};
let t=false;addEventListener('scroll',()=>{if(!t){t=true;requestAnimationFrame(()=>{t=false;mark()})}},{passive:true});mark();
}
