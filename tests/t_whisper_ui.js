const { chromium } = require('playwright'); const ok=(c,m)=>console.log((c?'  OK  ':' FALHA')+' '+m); const G=(p,f,a)=>p.evaluate(f,a);
(async () => {
  const b=await chromium.launch(); const p=await b.newPage({viewport:{width:1440,height:1000}}); const erros=[];
  p.on('pageerror',e=>erros.push(String(e))); p.on('console',m=>{ if(m.type()==='error' && !/ytimg|Failed to load resource/.test(m.text())) erros.push(m.text()) }); p.on('dialog',d=>d.accept());
  await p.goto('http://127.0.0.1:8767/plataforma?player=sim&simvel=40#AAAAAAAAAA1'); await p.waitForSelector('.aula.ativa'); await p.waitForTimeout(1800);
  console.log('ANTES (aula sem nada: sem modelo, sem audio, sem transcricao, sem IA)');
  const btn=p.locator('#infoAula button:has-text("Transcrever e montar o mapa")');
  ok(await btn.isEnabled(),'o botao "Transcrever e montar o mapa" esta liberado (nao exige baixar nada antes)');
  const aviso=await p.textContent('#infoAula'); ok(aviso.includes('baixado sozinho') && aviso.includes('480 MB'),'avisa: "o Whisper Médio (≈ 480 MB) é baixado sozinho"'); ok(await p.isVisible('#vazio'),'mapa vazio, como esperado');
  await btn.click();
  const vistos=[]; const t0=Date.now();
  while(Date.now()-t0<60000){
    const tx=await G(p,()=>{ const c=[...document.querySelectorAll('#infoAula .cartao')].find(x=>x.textContent.includes('Transcrição')); const s=c&&c.querySelector('span.mudo'); return s?s.textContent:''; });
    if(tx && (!vistos.length || vistos[vistos.length-1].replace(/\d+/g,'#')!==tx.replace(/\d+/g,'#'))) vistos.push(tx);
    if(await G(p,()=>PLAT.mapa && PLAT.mapa.fonte.estrutura==='transcricao')) break;
    await p.waitForTimeout(250);
  }
  console.log('O QUE O USUARIO VE, EM ORDEM:'); vistos.forEach(v=>console.log('   >',v.slice(0,110)));
  ok(vistos.some(v=>v.includes('Instalando o componente')),'1) instala o componente do Whisper sozinho'); ok(vistos.some(v=>/Baixando o modelo Whisper "Médio": \d+% \(\d+ MB de 480 MB/.test(v)),'2) baixa o modelo Médio com % e MB');
  const job=(await (await fetch('http://127.0.0.1:8767/api/aula/AAAAAAAAAA1/status')).json()).job||{}; ok((job.log||[]).some(x=>x.includes('baixando do YouTube')) || vistos.some(v=>v.includes('Baixando o áudio')),'3) baixa o áudio da aula (registro do servidor: "'+((job.log||[]).find(x=>x.includes('baixando do YouTube'))||'')+'")'); ok(vistos.some(v=>/Transcrevendo: \d+%/.test(v)),'4) transcreve mostrando o andamento'); ok(job.concluido && !job.erro && (job.log||[]).some(x=>x.includes('Sem IA')),'5) sem IA, termina SEM erro e monta o mapa da transcricao: "'+((job.log||[]).filter(x=>x.includes('Sem IA')).pop()||'').slice(0,100)+'"');
  await p.waitForTimeout(1500);
  const f=await G(p,()=>PLAT.mapa.fonte); ok(f.estrutura==='transcricao' && f.tempos==='transcricao','MAPA GERADO sozinho a partir do texto do Whisper: "'+f.estrutura+'"');
  const n=await G(p,()=>PLAT.passos.length), tops=await G(p,()=>PLAT.mapa.arvore.filhos.map(x=>x.titulo)); ok(n>=8,n+' itens, '+tops.length+' topicos: '+tops.slice(0,5).join(' | ')+' ...');
  ok(!(await p.isVisible('#vazio')),'o mapa aparece na tela (sem o aviso de vazio)'); ok((await p.textContent('#infoAula')).includes('Transcrição ✓'),'chip "Transcrição ✓": '+(await p.textContent('#infoAula')).match(/Transcrição ✓ \([^)]*\)/)?.[0]);
  const v0=await p.$$eval('#cena .no.vis',e=>e.length); await G(p,()=>PLAT.player.seek(PLAT.dur*0.7)); await p.waitForTimeout(800); ok(await p.$$eval('#cena .no.vis',e=>e.length)>v0,'e o mapa cresce conforme o video passa');
  ok(/Modelo em uso: Médio/.test(await p.textContent('#infoAula')),'o painel agora diz: "Modelo em uso: Médio"');
  await p.click('#mBtnExpandir'); await p.waitForTimeout(500); await p.screenshot({path:'/tmp/s_whisper_auto.png'}); await p.click('#mBtnExpandir');
  await p.click('#btnConfig'); await p.click('.abas button:has-text("Transcrição")'); await p.waitForSelector('.cartaoW'); const med=(await p.locator('.sec > .cards .cartaoW',{hasText:'Médio'}).first().textContent()); ok(med.includes('✓ Baixado') && med.includes('Em uso'),'em ⚙ → Transcrição o Médio aparece "✓ Baixado" e "Em uso"');
  console.log('erros JS:',erros); await b.close();
})();
