import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const root=path.resolve(import.meta.dirname,'../../outputs'),qa=path.join(root,'.qa/auditoria-operativa-1210');
const d=JSON.parse(await fs.readFile(path.join(qa,'matrices.json'),'utf8'));const w=Workbook.create();
for(const [name,title,headers,data,widths] of [
 ['Rutas','Recorridos observados en Chromium',['ID','Perfil sintético','Ruta visible','Destino','Resultado','Vista o restricción','Evidencia'],d.routes,[15,27,52,42,39,65,45]],
 ['Catálogo','Cobertura del catálogo operativo',['Código','Función','Estado','Primera acción a probar','Causa o límite','Referencia','Coincidencias'],d.codes,[28,37,42,80,43,57,16]],
 ['Procesos','Procesos operativos P01 a P14',['Proceso','Nombre','Decisión a demostrar','Evidencia actual','Límite'],d.processes,[14,32,46,43,55]],
 ['Evidencias','Índice del expediente de pruebas',['Ruta dentro del ZIP','Bytes','SHA-256','Corte UTC'],d.evidence,[50,16,75,42]]
]){
 const s=w.worksheets.add(name);s.showGridLines=false;s.getRange('A1:A4').format.columnWidth=2.83;
 s.getRange('B2').values=[[title]];s.getRange('B2').format.font={name:'Arial',bold:true,size:14,color:'#233B50'};s.getRange('B3').values=[[name]];
 const area=s.getRangeByIndexes(5,1,data.length+1,headers.length);area.values=[headers,...data];area.format.font={name:'Arial',size:10};area.format.wrapText=true;
 const table=s.tables.add(area.address.split('!').at(-1),true,'Audit'+name.normalize('NFD').replace(/[^A-Za-z]/g,''));table.style='TableStyleLight9';
 widths.forEach((width,i)=>s.getRangeByIndexes(5,i+1,data.length+1,1).format.columnWidth=width);
 area.format.autofitRows();s.freezePanes.freezeRows(6);
}
w.recalculate();const dest=path.join(root,'O4B1-auditoria-operativa-1210/Matriz_auditoria.xlsx');
await(await SpreadsheetFile.exportXlsx(w)).save(dest);
const img=await w.render({sheetName:'Catálogo',range:'B6:D12',scale:1,format:'png'});await fs.writeFile(path.join(qa,'matrix.png'),new Uint8Array(await img.arrayBuffer()));
