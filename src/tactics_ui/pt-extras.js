'use strict';
// PT 3.2: táticas extras no mesmo teste, painel variado de adversários e temporada.
// Fica por último na página: usa state, reference, saveInfo, saveLoaded, saveMode e api já prontos.
window.ptExtras=[];
const PT_MAX=6;
const ptNome=s=>s?.teams?.[0]?.tactic_name||'Tática sem nome';
const ptMesmoTime=s=>{const a=s?.teams?.[0]?.roster_source,b=state?.teams?.[0]?.roster_source;return !!a&&!!b&&a.id===b.id&&a.club_uid===b.club_uid;};
const ptBarra=document.createElement('div');
ptBarra.id='pt-extras';ptBarra.className='pt-extras';ptBarra.setAttribute('data-i18n-skip','');ptBarra.hidden=true;
document.querySelector('.runbar').append(ptBarra);
const ptEstilo=document.createElement('style');
ptEstilo.textContent=`.runbar{flex-wrap:wrap}.pt-extras{flex-basis:100%;display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center;font-size:13px;padding-top:6px}.pt-extras[hidden]{display:none}
.pt-tag{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line,#dfe6df);border-radius:6px;padding:2px 4px 2px 8px;max-width:260px}.pt-tag span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pt-tag button{border:0;background:none;cursor:pointer;font-size:15px;line-height:1;padding:4px;color:inherit}.pt-tabela{width:100%;border-collapse:collapse;font-size:13px;margin:8px 0}.pt-tabela th,.pt-tabela td{text-align:left;padding:4px 8px}.pt-tabela th{background:transparent;color:inherit;font-weight:600}.pt-form{display:grid;gap:12px;margin:14px 0}.pt-form label{display:grid;gap:4px}`;
document.head.append(ptEstilo);
function ptDesenha(){
 ptBarra.hidden=saveMode!=='save';
 const letras=window.ptExtras.map((s,i)=>`<span class="pt-tag"><b>${String.fromCharCode(67+i)}</b><span title="${esc(ptNome(s))}">${esc(ptNome(s))}</span><button type="button" data-pt-tira="${i}" aria-label="Tirar ${esc(ptNome(s))}">×</button></span>`).join('');
 ptBarra.innerHTML=`<button type="button" class="button small" id="pt-junta" ${window.ptExtras.length>=PT_MAX?'disabled':''}>Guardar tática do quadro no teste</button><button type="button" class="button small" id="pt-ideal">Elenco ideal e variações</button>${letras||'<span class="muted">Até 6 táticas além da A e da B, todas com os mesmos jogos.</span>'}`;
 ptBarra.querySelector('#pt-ideal').onclick=ptIdeal;
 ptBarra.querySelector('#pt-junta').onclick=()=>{
  if(!saveLoaded)return toast('Carregue o time do save no quadro primeiro');
  const nome=prompt('Nome desta tática no teste',ptNome(state));
  if(nome===null)return;
  const copia=clone(state);if(nome.trim())copia.teams[0].tactic_name=nome.trim().slice(0,100);
  window.ptExtras.push(copia);ptDesenha();updateSaveTotal();
  toast('Tática guardada como '+String.fromCharCode(66+window.ptExtras.length)+'. A do quadro continua sendo a B.');
 };
 ptBarra.querySelectorAll('[data-pt-tira]').forEach(b=>b.onclick=()=>{window.ptExtras.splice(+b.dataset.ptTira,1);ptDesenha();updateSaveTotal();});
}
const ptDrawAntes=drawSaveMode;
drawSaveMode=function(...a){const r=ptDrawAntes(...a);ptDesenha();return r;};
const ptApiAntes=api;
api=async function(url,data){
 if(url==='/api/run'&&data&&saveMode==='save'&&window.ptExtras.length&&!data.leagueRun){
  if(!data.reference)throw Error('Para testar várias táticas, salve a referência A e marque a comparação A/B');
  if(new Set([data.scenario,data.reference,...window.ptExtras].map(s=>s.teams[0].name)).size>1)throw Error('Há táticas com elencos diferentes no mesmo teste. Aplique o elenco ideal em todas ou carregue o time do save de novo');
  if(!window.ptExtras.every(ptMesmoTime))throw Error('Há tática guardada de outro save ou time. Tire-a da lista antes de rodar');
  const escolhidos=saveOpponents.filter(o=>saveChosen.has(o.key)).map(({key})=>({key}));
  // Várias táticas usam rodada única e sem parada antecipada.
  data={...data,extras:clone(window.ptExtras),leagueRun:{two_rounds:false,retest_count:0,opponents:escolhidos}};
 }
 return ptApiAntes(url,data);
};
// Elenco ideal: o melhor jogador do save para cada posto, em todas as táticas do teste.
const ptFuncao=r=>window.FM27I18n.translate(roles()[r]?.label||r);
function ptIdeal(){
 if(!saveLoaded||!state.teams[0].roster_source)return toast('Carregue o time do save no quadro primeiro');
 const livres=PT_MAX-window.ptExtras.length,d=document.createElement('dialog');
 d.className='save-dialog';d.setAttribute('data-i18n-skip','');
 d.innerHTML=`<h2>Elenco ideal e variações</h2><p>Troca os seus jogadores pelos melhores das cinco grandes ligas do save para cada posição e função. Vale para a tática do quadro, a referência A e as guardadas.</p>
 <div class="pt-form">
  <label>Habilidade atual máxima (200 = sem limite)<input data-f="max" type="number" min="80" max="200" value="200" required></label>
  <p class="tiny muted">Com craques em todas as posições o time ganha quase sempre, e fica mais difícil separar as táticas. Um limite perto do nível dos adversários ajuda.</p>
  <label>Criar variações da tática<input data-f="n" type="number" min="0" max="${livres}" value="${livres}" required></label>
  <label>Lados do campo<select data-f="symmetry"><option value="both">Simétricas e assimétricas</option><option value="symmetric">Só simétricas</option><option value="asymmetric">Só assimétricas</option></select></label>
  <label>Posições<select data-f="style"><option value="both">Convencionais e não convencionais</option><option value="conventional">Só convencionais</option><option value="unconventional">Só não convencionais</option></select></label>
 </div>
 <p class="tiny muted">As variações mantêm a mentalidade e as instruções de equipe do quadro. Jogadores dos adversários marcados ficam de fora, para ninguém atuar dos dois lados. O seu save não muda.</p>
 <p role="status" data-aviso></p>
 <div class="dialog-actions"><button type="button" class="button" data-fechar>Fechar</button><button type="button" class="button primary" data-ir>Montar</button></div>`;
 const f=n=>d.querySelector(`[data-f="${n}"]`),aviso=d.querySelector('[data-aviso]'),ir=d.querySelector('[data-ir]');
 d.querySelector('[data-fechar]').onclick=()=>d.close();
 ir.onclick=async()=>{
  if(!f('max').reportValidity()||!f('n').reportValidity())return;
  ir.disabled=true;aviso.textContent='Lendo os jogadores do save. Na primeira vez pode levar alguns minutos.';
  try{
   const ref=reference&&ptMesmoTime(reference)?reference:null,guardadas=window.ptExtras.filter(ptMesmoTime);
   const r=await api('/api/ideal-squad',{save_id:saveLoaded.save_id,club_uid:saveLoaded.club_uid,scenarios:[state,...(ref?[ref]:[]),...guardadas].map(clone),
    max_ability:Number(f('max').value),variations:Number(f('n').value),symmetry:f('symmetry').value,style:f('style').value,seed:Math.floor(Math.random()*1e9),
    exclude_clubs:[...new Set(saveOpponents.filter(o=>saveChosen.has(o.key)).map(o=>o.club_uid))]});
   const prontas=[...r.scenarios];state=prontas.shift();reference=ref?prontas.shift():clone(state);
   window.ptExtras=[...prontas,...r.variations];
   storeComparisonReference();save();saveModeDraft();
   if(r.variations.length)$('#compare').checked=true;
   render();drawSaveMode();updateSaveTotal();
   const nomes=['B (quadro)',...(ref?['A (referência)']:[]),...window.ptExtras.map((_,i)=>String.fromCharCode(67+i))];
   d.innerHTML=`<h2>Elenco ideal montado</h2><p>${r.pool.players} jogadores de ${r.pool.clubs} times avaliados.${r.pool.clubs<r.pool.clubs_total?` Faltaram ${r.pool.clubs_total-r.pool.clubs} times: o arquivo do save mudou depois da leitura. Clique em Ler save e monte de novo para usar todos.`:''} A nota vai de 1 a 20 e compara os atributos com o que cada função pede.</p>
   ${r.lineups.map((l,i)=>`<details ${i?'':'open'}><summary><b>${nomes[i]}</b> ${esc(l.tactic||'Tática sem nome')} · nota ${String(l.fit).replace('.',',')} · habilidade média ${l.ability}</summary><table class="pt-tabela"><tr><th>Com bola / sem bola</th><th>Função</th><th>Jogador</th><th>Hab.</th><th>Nota</th></tr>${l.players.map(p=>`<tr><td>${p.position} / ${p.position_without}</td><td>${esc(ptFuncao(p.role))}</td><td>${esc(p.name)}</td><td>${p.ability}</td><td>${String(p.fit).replace('.',',')}</td></tr>`).join('')}</table>${l.dropped?`<p class="tiny muted">${l.dropped} instrução(ões) individual(is) retirada(s): o jogo não permite nessa função.</p>`:''}</details>`).join('')}
   <p class="tiny muted">Para voltar aos seus jogadores, carregue o time do save no quadro de novo e tire as táticas guardadas.</p><div class="dialog-actions"><button type="button" class="button primary" data-fechar>Fechar</button></div>`;
   d.querySelector('[data-fechar]').onclick=()=>d.close();
  }catch(e){aviso.textContent=window.FM27I18n.translate(e.message);ir.disabled=false;}
 };
 d.onclose=()=>d.remove();document.body.append(d);d.showModal();
}
// Painel variado: mantém os já marcados e completa buscando formações e estilos ainda não cobertos.
function ptFormacao(o){return o.coach?.variants?.[0]?.formation||o.coach?.preset_name||o.source_kind||'';}
function ptVariado(lista,total,marcados){
 const escolhidos=lista.filter(o=>marcados.has(o.key)),times=new Set(escolhidos.map(o=>o.club_uid));
 const conta=(f,v)=>escolhidos.filter(o=>f(o)===v).length;
 const plano=o=>o.coach?.preset_index??o.key,estilo=o=>o.coach?.style_id??'';
 while(escolhidos.length<total){
  let melhor=null,nota=Infinity;
  for(const o of lista){
   if(o.available===false||times.has(o.club_uid))continue;
   const n=4*conta(ptFormacao,ptFormacao(o))+2*conta(plano,plano(o))+conta(estilo,estilo(o));
   if(n<nota){nota=n;melhor=o;}
  }
  if(!melhor)break;
  escolhidos.push(melhor);times.add(melhor.club_uid);
 }
 return escolhidos;
}
const ptOponentesAntes=showSaveOpponents;
showSaveOpponents=function(report,opcoes){
 const r=ptOponentesAntes(report,opcoes),dialogo=[...document.querySelectorAll('dialog.opponent-picker')].pop();
 if(!dialogo)return r;
 const linha=document.createElement('div');linha.className='save-team-controls';linha.setAttribute('data-i18n-skip','');
 linha.innerHTML='<label>Times no painel<input type="number" min="2" max="40" value="12" data-pt-total></label><button type="button" class="button small" data-pt-variado>Completar com formações variadas</button><span class="tiny" role="status" data-pt-resumo></span>';
 dialogo.querySelector('[data-search]').before(linha);
 linha.querySelector('[data-pt-variado]').onclick=()=>{
  const campo=linha.querySelector('[data-pt-total]');if(!campo.reportValidity())return;
  const caixas=[...dialogo.querySelectorAll('[data-opponent]')],marcados=new Set(caixas.filter(c=>c.checked).map(c=>c.dataset.opponent));
  const painel=ptVariado(report.opponents,Number(campo.value),marcados),chaves=new Set(painel.map(o=>o.key));
  caixas.forEach(c=>{c.checked=chaves.has(c.dataset.opponent);});
  caixas[0]?.dispatchEvent(new Event('change'));
  linha.querySelector('[data-pt-resumo]').textContent=`${painel.length} times, ${new Set(painel.map(ptFormacao)).size} formações diferentes`;
 };
 return r;
};
// Temporada
document.querySelector('#pt-temporada').onclick=async()=>{
 const pagina=()=>window.open('/temporada.html','_blank');
 try{
  const atual=await api('/api/season');
  if(atual.status==='running')return pagina();
  const pronto=saveMode==='save'&&saveLoaded&&state.teams[0].roster_source;
  const planos=[['Referência A',reference],...window.ptExtras.map((s,i)=>['Tática '+String.fromCharCode(67+i),s])].filter(([,s])=>s&&ptMesmoTime(s));
  const d=document.createElement('dialog');d.className='save-dialog';d.setAttribute('data-i18n-skip','');
  d.innerHTML=`<h2>Simular temporada da liga</h2><p>Joga o calendário do save com cansaço, lesões e suspensões. A tática do quadro é o plano A.</p>
  ${pronto?'':'<p class="results-error">Entre em jogo do save e carregue o seu time no quadro primeiro.</p>'}
  <div class="pt-form">
   <label>Jogos<select data-f="remaining"><option value="1">Só os que faltam nesta temporada</option><option value="">Temporada inteira (save antes da 1ª rodada)</option></select></label>
   <label>Quantas temporadas<input data-f="seasons" type="number" min="1" max="20" value="4" required></label>
   <label>Ao mesmo tempo<input data-f="parallel" type="number" min="1" max="8" value="4" required></label>
   <label>Plano B<select data-f="plano"><option value="">Sem plano B</option>${planos.map(([r,s],i)=>`<option value="${i}">${r}: ${esc(ptNome(s))}</option>`).join('')}</select></label>
   <p class="tiny muted">${planos.length?'Com plano B, o Lab roda também sem ele, com as mesmas sementes, para medir a diferença.':'Para ter plano B, monte a outra tática no quadro e guarde-a no teste ou salve como referência A.'}</p>
   <label>Quando usar o plano B<select data-f="rule"><option value="away">Fora de casa</option><option value="stronger">Contra times mais fortes</option><option value="away_stronger">Fora de casa contra times mais fortes</option></select></label>
  </div>
  <p class="tiny muted">Feche o FM27 antes: a simulação usa o Steam. Só Premier League e La Liga têm as regras de suspensão prontas. Cartões e copas de antes da data do save não entram na conta.</p>
  <div class="dialog-actions"><button type="button" class="button" data-ver>Ver a última</button><button type="button" class="button" data-fechar>Fechar</button><button type="button" class="button primary" data-ir ${pronto?'':'disabled'}>Começar</button></div>`;
  const f=n=>d.querySelector(`[data-f="${n}"]`);
  d.querySelector('[data-fechar]').onclick=()=>d.close();d.querySelector('[data-ver]').onclick=()=>{d.close();pagina();};
  d.querySelector('[data-ir]').onclick=async()=>{
   if(!f('seasons').reportValidity()||!f('parallel').reportValidity())return;
   const botao=d.querySelector('[data-ir]');botao.disabled=true;
   try{
    await api('/api/season/start',{save_id:saveLoaded.save_id,club_uid:saveLoaded.club_uid,scenario:clone(state),plan_b:f('plano').value!==''?clone(planos[Number(f('plano').value)][1]):null,
     rule:f('rule').value,seasons:Number(f('seasons').value),parallel:Number(f('parallel').value),remaining:!!f('remaining').value,seed:Math.floor(Math.random()*1e9)});
    d.close();pagina();
   }catch(e){botao.disabled=false;toast(window.FM27I18n.translate(e.message));}
  };
  d.onclose=()=>d.remove();document.body.append(d);d.showModal();
 }catch(e){toast(e.message);}
};
ptDesenha();
