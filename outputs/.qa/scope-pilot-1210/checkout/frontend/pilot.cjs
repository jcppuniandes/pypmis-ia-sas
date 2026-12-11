const {chromium}=require('@playwright/test');
const fs=require('fs'),path=require('path');
const dir=path.resolve('../..'), f=JSON.parse(fs.readFileSync(process.env.PILOT_PRIVATE));
const base='http://127.0.0.1:5547';
(async()=>{const browser=await chromium.launch();const page=await browser.newPage();
const results=[],net=[];const snap=async(label)=>{results.push({label,url:page.url(),headings:await page.locator('h1:visible,h2:visible,h3:visible,[role=alert]:visible').allTextContents(),empty:await page.locator('.emptySubmoduleScreen').allTextContents(),net:net.splice(0)});await page.screenshot({path:path.join(dir,label+'.png')});fs.writeFileSync(path.join(dir,'before.json'),JSON.stringify(results,null,2))};
try{await page.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort());page.on('response',r=>{const p=new URL(r.url()).pathname;if(p.startsWith('/api/'))net.push([p,r.status()])});
await page.goto(base+'/login');await page.getByLabel('User',{exact:true}).fill(f.users.scope_manager);
await page.getByLabel('Password',{exact:true}).fill(f.password);await page.getByLabel('Tenant ID (opcional)',{exact:true}).fill(String(f.tenant));
await page.getByRole('button',{name:'Sign in',exact:true}).click();await page.waitForURL('**/app');
for(const label of ['Scope Items','Plan Items']){
for(const selector of ['button[aria-controls="project-control-manager-modules"]','button[aria-label="Scope Manager"]']){
const b=page.locator(selector).first();if(await b.getAttribute('aria-expanded')==='false')await b.click()}
await page.getByRole('button',{name:label,exact:true}).first().click();await page.locator('.emptySubmoduleScreen').waitFor();await snap(label.replace(' ','-'))}
await page.goto(base+'/workspaces/'+f.workspace+'/scope-manager');
await page.locator('.scopeTabs,[role=alert]').first().waitFor();
for(const label of ['Scope Items','Plan Items']){const b=page.locator('.scopeTabs').getByRole('button',{name:label,exact:true});if(await b.count())await b.click();await snap('direct-'+label.replace(' ','-'))}
}finally{await browser.close()}})().catch(e=>{console.error(e.message);process.exitCode=1});
