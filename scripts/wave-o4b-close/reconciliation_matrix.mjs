import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {FileBlob, SpreadsheetFile} from '@oai/artifact-tool';

const root=path.resolve(import.meta.dirname,'../..'),cut='reconciliation-final-1210';
const qa=path.join(root,'outputs/.qa/wave-o4b-close-20261204'), log=path.join(qa,'release',cut);
const name='P&Pmis_Wave_O4B_Maintenance_Work_Management_Traceability.xlsx';
const original=path.join(root,'outputs/wave-o4b-close-20261204',name),dest=path.join(root,'outputs/wave-o4b-revalidation-20261210',name);
const w=await SpreadsheetFile.importXlsx(await FileBlob.load(original));
const data=JSON.parse(await fs.readFile(path.join(qa,'release/matrix-close.json'),'utf8'));
const s=n=>w.worksheets.getItem(n);
const row=(n,id)=>{const i=data[n].rows.findIndex(r=>r[0]===id);assert(i>=0);return i+7;};
async function render(n,range,suffix){const b=await w.render({sheetName:n,range,scale:.85,format:'png'});await fs.writeFile(path.join(log,n+'-'+suffix+'.png'),new Uint8Array(await b.arrayBuffer()));}
if(process.argv[2]==='preview'){
  await render('RELEASE_CRITERIA','B6:E12','before');
}else{
  const p=JSON.parse(await fs.readFile(path.join(log,'decision.json'),'utf8'));
  const status=p.resolved?'PASS':'BLOCKED',proof='release/'+cut+'/decision.json',junit='regression/'+cut+'/junit.xml';
  const edit=(n,address,value)=>s(n).getRange(address).values=[[value]];
  const descriptions=p.resolved?[
    'Regresión completa O4A: 16 casos aprobados. Se mantienen las mediciones locales sin SLA.',
    'O4BC-REG-01 cerrado por revalidación. Sin S1/S2 abiertos en el registro revisado.',
    'Código funcional y perfiles idénticos al corte Chromium. Sólo cambiaron tres archivos de pruebas; se repitió la suite afectada completa.'
  ]:['La regresión O4A no satisface el criterio de cierre.','O4BC-REG-01 permanece abierto.','La evidencia del reintento queda separada del corte anterior.'];
  edit('README','C7','10 de diciembre de 2026. Revalidación O4A/O4B.');
  edit('README','C8',p.decision);
  for(const [i,n] of ['REGRESSION / PERFORMANCE','DEFECTS','EVIDENCE'].entries()){
    const r=row('RELEASE_CRITERIA',n);edit('RELEASE_CRITERIA','C'+r,status);edit('RELEASE_CRITERIA','D'+r,descriptions[i]);edit('RELEASE_CRITERIA','E'+r,proof);
    const k=row('REQUIREMENTS','CLOSE-0'+(4+i));edit('REQUIREMENTS','D'+k,descriptions[i]);edit('REQUIREMENTS','F'+k,status);edit('REQUIREMENTS','G'+k,proof);
    s('RELEASE_CRITERIA').getRange('B'+r+':E'+r).format.autofitRows();
    s('REQUIREMENTS').getRange('B'+k+':G'+k).format.autofitRows();
  }
  const d=row('DEFECTS','O4BC-REG-01');
  edit('DEFECTS','E'+d,'Distinguir ausencia de ruta en 0083 y rechazo de permiso en 0084.');
  edit('DEFECTS','F'+d,'Suite completa y cobertura de las 26 familias negativas.');
  edit('DEFECTS','G'+d,p.resolved?'Corregido':'Abierto');edit('DEFECTS','H'+d,junit);
  s('DEFECTS').getRange('B'+d+':H'+d).format.autofitRows();
  function append(n,rows){const start=7+data[n].rows.length;const target=s(n).getRangeByIndexes(start-1,1,rows.length,rows[0].length);
    target.values=rows; target.format.font={name:'Arial',size:10,color:'#18364A'};target.format.wrapText=true;target.format.autofitRows();return start;}
  const t=append('TESTS',[['API PostgreSQL','Regresión O4A integrada en 0084',status,junit]]);
  const e=append('EVIDENCE_MANIFEST',p.chain);
  w.recalculate();assert.equal(s('README').getRange('C15').values[0][0],12);
  await fs.mkdir(path.dirname(dest),{recursive:true});
  await (await SpreadsheetFile.exportXlsx(w)).save(dest);
  await fs.rename(dest+'.inspect.ndjson',path.join(log,'matrix.inspect.ndjson')).catch(err=>{if(err.code!=='ENOENT')throw err;});
  const saved=await SpreadsheetFile.importXlsx(await FileBlob.load(dest));
  assert.equal(saved.worksheets.items.length,15);
  assert.equal(saved.worksheets.getItem('README').getRange('C8').values[0][0],p.decision);
  for(const [n,range] of [['README','B6:C15'],['RELEASE_CRITERIA','B6:E12'],['REQUIREMENTS','B22:G24'],['DEFECTS','B'+d+':H'+d],['TESTS','B'+t+':E'+t],['EVIDENCE_MANIFEST','B'+e+':D'+(e+p.chain.length-1)]])await render(n,range,'after');
}
