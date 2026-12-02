// Gera as frases na tela e a assinatura (PNG transparente 1080x1920) no visual da Radiestesia Brasil.
// Uso: node cartelas.js entrada.json pasta_saida
const {chromium}=require('playwright');const fs=require('fs');const path=require('path');
const [,,inp,out]=process.argv;const cfg=JSON.parse(fs.readFileSync(inp,'utf8'));
const F=path.resolve(__dirname,'../assets/fonts');
const V='#164A4E',D='#E2C07E',DE='#B8893F',O='#FBFAF7';
const css=`@font-face{font-family:NR;src:url(file://${F}/Newsreader.ttf);font-weight:200 800}
@font-face{font-family:NR;font-style:italic;src:url(file://${F}/Newsreader-Italic.ttf);font-weight:200 800}
@font-face{font-family:MR;src:url(file://${F}/Manrope.ttf);font-weight:200 800}@font-face{font-family:CZ;src:url(file://${F}/Cinzel.ttf);font-weight:400 900}
html,body{margin:0;width:1080px;height:1920px;background:transparent;overflow:hidden}
.card{position:absolute;left:96px;right:96px;padding:30px 44px 34px;background:rgba(22,74,78,.68);border-radius:28px;text-align:center;font-family:NR;font-weight:500;font-size:58px;line-height:1.14;color:${O}}
.card em{font-style:italic;color:${D}} .linha{width:110px;height:2px;background:${D};margin:20px auto 0}
.ass{position:absolute;left:0;right:0;top:1580px;text-align:center}
.ass .n{font-family:CZ;font-weight:600;font-size:30px;letter-spacing:.24em;color:${D};text-shadow:0 1px 10px rgba(0,0,0,.55)}`;
const simbolo=`<svg width="70" height="70" viewBox="0 0 200 200" style="display:block;margin:0 auto 12px;filter:drop-shadow(0 1px 6px rgba(0,0,0,.5))"><circle cx="100" cy="100" r="86" fill="none" stroke="${D}" stroke-width="7"/><path d="M58 156 Q100 176 142 156" fill="none" stroke="${O}" stroke-width="6" stroke-linecap="round"/><g transform="rotate(9 100 32)"><circle cx="100" cy="32" r="7" fill="none" stroke="${D}" stroke-width="6"/><line x1="100" y1="39" x2="100" y2="78" stroke="${D}" stroke-width="5"/><polygon points="86,88 114,88 121,108 100,160 79,108" fill="${D}"/></g></svg>`;
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:1920}});
 const shot=async(body,name)=>{fs.writeFileSync(path.join(out,'_c.html'),`<html><head><meta charset="utf-8"><style>${css}</style></head><body>${body}</body></html>`);
  await p.goto('file://'+path.resolve(out,'_c.html'));await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(100);await p.screenshot({path:path.join(out,name),omitBackground:true});};
 const top = cfg.posicao==='topo' ? 'top:170px' : 'top:1120px';
 for(let i=0;i<cfg.frases.length;i++){const t=cfg.frases[i].replace(/\*([^*]+)\*/g,'<em>$1</em>');
  await shot(`<div class="card" style="${top}">${t}<div class="linha"></div></div>`,`cartela_${i}.png`);}
 await shot(`<div class="ass">${simbolo}<div class="n">ANDRESSA QUINTINO · TERAPIAS</div></div>`,'assinatura.png');
 await b.close();})();
