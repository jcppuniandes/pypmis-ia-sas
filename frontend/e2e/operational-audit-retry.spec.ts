import {test,expect} from "@playwright/test";
import fs from "node:fs";import path from "node:path";
test.use({trace:"off"});
test("Repetir las opciones con contador usando la etiqueta visible",async({page})=>{
  const dir=process.env.O4B1_BROWSER_DIR||"";test.skip(!dir.endsWith("auditoria-operativa-1210"));test.setTimeout(180000);
  const previous=JSON.parse(fs.readFileSync(path.join(dir,"maintenance_preparer.json"),"utf8"));
  const f=JSON.parse(fs.readFileSync("../outputs/.qa/wave-o4b-close-20261204/chromium/pagination-1206/fixture.json","utf8")).main;
  const base="http://127.0.0.1:5537";await page.route("**/*",r=>new URL(r.request().url()).origin===base?r.continue():r.abort());
  await page.goto(base+"/login");await page.getByLabel("User",{exact:true}).fill(f.users.maintenance_preparer);await page.getByLabel("Password",{exact:true}).fill(f.password);
  const tenant=page.getByLabel("Tenant ID (opcional)",{exact:true});if(await tenant.count())await tenant.fill(String(f.tenant_id));
  await page.getByRole("button",{name:"Sign in",exact:true}).click();await expect(page).toHaveURL(/\/app/);
  const result:any[]=[];
  for(const {key,mod,label} of previous.filter((r:any)=>r.stage==="clic no confirmado"&&r.key)){
    try{
      const macro=page.locator('button[aria-controls="'+key+'-modules"]');if(!await macro.isVisible())await page.goto(base+"/app");
      if(await macro.getAttribute("aria-expanded")==="false")await macro.click();
      const module=page.getByRole("button",{name:mod,exact:true});if(await module.getAttribute("aria-expanded")==="false")await module.click();
      const group=page.locator('[id="'+await module.getAttribute("aria-controls")+'"]');
      await group.getByText(label,{exact:true}).first().click({timeout:3000});
      await page.waitForLoadState("networkidle",{timeout:1600}).catch(()=>{});
      result.push({key,mod,label,stage:"vista",url:new URL(page.url()).pathname,empty:await page.locator(".emptySubmoduleScreen").isVisible(),headings:await page.locator("h2:visible,h3:visible,[role=alert]:visible").allTextContents()});
    }catch{result.push({key,mod,label,stage:"clic no confirmado"});}
    fs.writeFileSync(path.join(dir,"reintento.json"),JSON.stringify(result,null,2));
  }
});
