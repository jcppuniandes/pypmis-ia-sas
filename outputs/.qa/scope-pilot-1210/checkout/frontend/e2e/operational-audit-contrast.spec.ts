import {test,expect} from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
test.use({trace:"off"});
test("Contraste focal: permiso ADMIN, P09 y ruta canónica",async({page})=>{
  const dir=process.env.O4B1_BROWSER_DIR||"";test.skip(!dir.endsWith("auditoria-operativa-1210"));
  test.setTimeout(180000);
  const f=JSON.parse(fs.readFileSync("../outputs/.qa/wave-o4b-close-20261204/chromium/pagination-1206/fixture.json","utf8")).main;
  const base="http://127.0.0.1:5537";await page.route("**/*",r=>new URL(r.request().url()).origin===base?r.continue():r.abort());
  await page.goto(base+"/login");await page.getByLabel("User",{exact:true}).fill(f.users.maintenance_executor);await page.getByLabel("Password",{exact:true}).fill(f.password);
  const tenant=page.getByLabel("Tenant ID (opcional)",{exact:true});if(await tenant.count())await tenant.fill(String(f.tenant_id));
  await page.getByRole("button",{name:"Sign in",exact:true}).click();await expect(page).toHaveURL(/\/app/);
  const results:any[]=[];const save=()=>fs.writeFileSync(path.join(dir,"contraste.json"),JSON.stringify(results,null,2));
  const admin=page.getByRole("button",{name:"Cambiar a ADMIN MODE",exact:true});
  await admin.waitFor();results.push({label:"Process Configuration",disabled:await admin.isDisabled(),reason:await admin.getAttribute("title")});save();
  for(const [mod,label] of [["Risk Manager","Risk Register"],["Project Manager","Issues"]]){
    const group=page.locator("button[aria-controls='project-control-manager-modules']");
    if(await group.getAttribute("aria-expanded")==="false")await group.click();
    const m=page.locator(".navigatorModuleButton").filter({hasText:mod}).first();if(!await m.count())continue;
    if(await m.getAttribute("aria-expanded")==="false")await m.click();
    const b=page.locator(".navigatorSubmoduleItem").filter({has:page.locator("span").filter({hasText:new RegExp("^"+label+"$")})}).first();
    await b.click();
    const empty=page.locator(".emptySubmoduleScreen").filter({hasText:label});
    const reached=await empty.waitFor({timeout:6000}).then(()=>true).catch(()=>false);
    const header=await page.locator("h2:visible").allTextContents();
    await page.reload();await page.locator(".navigatorRail").waitFor();const after=await page.locator("h2:visible").allTextContents();
    results.push({mod,label,reached,header,after,url:new URL(page.url()).pathname});save();
    await page.screenshot({path:path.join(dir,"contraste-"+label.replace(/ /g,"-")+".png")});
  }
  for(const route of ["scope-manager","cost-manager","progress-manager","contracts","quality"]){
    await page.goto(base+"/workspaces/"+f.project_workspace_id+"/"+route);
    await page.locator(".workspaceNavigator, [role=alert]").first().waitFor({timeout:15000}).catch(()=>{});
    const buttons=page.locator(".workspaceNavigator button");const menu=await buttons.evaluateAll(es=>es.map(e=>({label:(e as HTMLElement).innerText,reason:e.getAttribute("title"),disabled:(e as HTMLButtonElement).disabled})));
    results.push({label:route,url:new URL(page.url()).pathname,menu,headings:await page.locator("h1:visible,h2:visible,h3:visible,[role=alert]:visible").allTextContents()});save();
  }
});
