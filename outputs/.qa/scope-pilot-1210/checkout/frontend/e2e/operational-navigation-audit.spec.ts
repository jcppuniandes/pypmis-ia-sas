import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
test.use({trace:"off"});
for(const role of ["maintenance_preparer","maintenance_reader"])test("Menú operativo: "+role,async({page})=>{
  const dir=process.env.O4B1_BROWSER_DIR||"";
  test.skip(!dir.endsWith("auditoria-operativa-1210"),"Solo clon de auditoría");
  test.setTimeout(600000);
  const f=JSON.parse(fs.readFileSync("../outputs/.qa/wave-o4b-close-20261204/chromium/pagination-1206/fixture.json","utf8")).main;
  expect(f.project_workspace_id).toBe(177375994);
  const origin="http://127.0.0.1:5537", findings:any[]=[];
  const save=()=>fs.writeFileSync(path.join(dir,role+".json"),JSON.stringify(findings,null,2));
  await page.route("**/*",r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  const net:any[]=[];page.on("response",r=>{const u=new URL(r.url());if(u.pathname.startsWith("/api/"))net.push([r.request().method(),u.pathname,r.status()]);});
  const errors:string[]=[];page.on("pageerror",e=>errors.push(e.name));
  await page.goto(origin+"/login");
  await page.getByLabel("User",{exact:true}).fill(f.users[role]);
  await page.getByLabel("Password",{exact:true}).fill(f.password);
  const tenant=page.getByLabel("Tenant ID (opcional)",{exact:true});
  if(await tenant.count())await tenant.fill(String(f.tenant_id));
  await page.getByRole("button",{name:"Sign in",exact:true}).click();
  await expect(page).toHaveURL(/\/app/);
  await page.waitForFunction(()=>document.querySelectorAll(".navigatorMacroprocessButton").length>0,null,{timeout:40000}).catch(()=>{});
  await page.screenshot({path:path.join(dir,role+"-menu.png")});
  const state=async()=>page.evaluate(()=>({
    empty:!!document.querySelector(".emptySubmoduleScreen"),emptyText:document.querySelector(".emptySubmoduleScreen")?.textContent?.trim(),
    headings:[...document.querySelectorAll("h1,h2,h3,[role=alert]")].filter(e=>e.getClientRects().length).map(e=>e.textContent?.trim()).slice(0,12),
    groups:[...document.querySelectorAll(".navigatorMacroprocessButton")].map(e=>e.textContent?.trim()),
    actions:[...document.querySelectorAll("button")].filter(e=>e.getClientRects().length&&!e.closest(".navigatorRail")).map(e=>e.innerText.trim()).filter(Boolean).slice(0,35)
  }));
  findings.push({stage:"USER",url:new URL(page.url()).pathname,...await state()});save();
  for(const key of ["project-control-manager","facility-manager","property-manager"]){
    const macro=page.locator('button[aria-controls="'+key+'-modules"]');
    if(!await macro.count())continue;
    const ensure=async(l:typeof macro)=>{if(await l.getAttribute("aria-expanded")==="false")await l.click({timeout:4000});};
    await ensure(macro);
    const mods=await page.locator('[id="'+key+'-modules"] .navigatorModuleButton').evaluateAll(els=>els.map(e=>[e.getAttribute("aria-controls")!,e.getAttribute("aria-label")!]));
    for(const [id,mod] of mods){
      const group=page.locator('[id="'+id+'"]');
      const open=async()=>{if(!await macro.isVisible())await page.goto(origin+"/app");await ensure(macro);await ensure(page.locator('button[aria-controls="'+id+'"]'));};
      try{await open();}catch{findings.push({key,mod,stage:"grupo no accesible"});save();continue;}
      const labels=await group.locator(".navigatorSubmoduleItem").evaluateAll(es=>es.map(e=>e.querySelector("span")?.textContent?.trim()||"").filter(Boolean));
      for(const label of [...new Set(labels)]){
        const marker=net.length;
        try{
          await open();const btn=group.getByRole("button",{name:label,exact:true}).first();
          await btn.click({timeout:2500});
          await page.waitForLoadState("networkidle",{timeout:1500}).catch(()=>{});
          const s=await state();const record={key,mod,label,url:new URL(page.url()).pathname,...s,net:net.slice(marker),errors:[...errors],stage:"vista"};findings.push(record);
          if(/risk register|issues|accrual|scope changes|contracts|quality/i.test(label))await page.screenshot({path:path.join(dir,role+"-"+findings.length+".png")});
        }catch{findings.push({key,mod,label,stage:"clic no confirmado",url:new URL(page.url()).pathname});}
        save();
      }
    }
  }
  await page.reload();findings.push({stage:"recarga",url:new URL(page.url()).pathname,...await state()});save();
  const admin=page.getByRole("button",{name:/^admin mode$/i}).first();
  if(await admin.isVisible()){
    await admin.click();findings.push({stage:"ADMIN",url:new URL(page.url()).pathname,...await state()});save();
  }
  await page.goto(origin+"/workspaces/"+f.project_workspace_id+"/home");
  const menu=page.locator(".workspaceNavigator button");
  await menu.first().waitFor({timeout:20000}).catch(()=>{});
  const canonical=await menu.allTextContents();
  for(let i=0;i<canonical.length;i++){
    const btn=menu.nth(i),label=canonical[i].trim(),marker=net.length;
    try{
      if(await btn.isDisabled()){findings.push({stage:"deshabilitado",mod:"Workspace Navigator",label});save();continue;}
      await btn.click({timeout:3000});await page.waitForLoadState("networkidle",{timeout:2200}).catch(()=>{});
      findings.push({stage:"vista",mod:"Workspace Navigator",label,url:new URL(page.url()).pathname,...await state(),net:net.slice(marker)});
      const accrual=page.getByRole("button",{name:"Accruals",exact:true});
      if(await accrual.isVisible()){
        await accrual.click();findings.push({stage:"vista",mod:"Cost Manager",label:"Accruals",url:new URL(page.url()).pathname,...await state(),deferred:await page.getByText("DEFERRED_WITH_CONTRACT",{exact:true}).count()});
        await page.screenshot({path:path.join(dir,role+"-accrual.png")});
      }
    }catch{findings.push({stage:"clic no confirmado",mod:"Workspace Navigator",label});}
    save();
  }
});
