import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

root=Path(__file__).resolve().parents[2]
qa=root/"outputs/.qa/o4b1-revision-1210"
audit="--audit" in sys.argv
pending="--pending" in sys.argv
if pending:qa=root/"outputs/.qa/o4b1-pending"
if audit:qa=root/"outputs/.qa/auditoria-operativa-1210"
qa.mkdir(parents=True,exist_ok=True)
node=shutil.which("node")
assert node
db=os.environ["PYPMIS_TEST_DATABASE_URL"]
assert db.rsplit("@",1)[-1]=="127.0.0.1:5571/o4b1_validation_1210"
if audit:
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    name="o4b1_audit_"+str(int(time.time()))
    admin=create_engine(make_url(db).set(database="postgres"),isolation_level="AUTOCOMMIT")
    with admin.connect() as c:c.exec_driver_sql(f"CREATE DATABASE {name} TEMPLATE o4b1_validation_1210")
    db=make_url(db).set(database=name).render_as_string(hide_password=False)
    (qa/"clone.txt").write_text(name,encoding="utf8")
env=os.environ|{"DATABASE_URL":db,"AUTO_CREATE_SCHEMA":"false","VITE_DEV_PROXY_TARGET":"http://127.0.0.1:5538",
                "VITE_API_BASE_URL":"/api/v1","O4B1_BROWSER_DIR":str(qa),"PLAYWRIGHT_JUNIT_OUTPUT_NAME":str(qa/"browser.xml")}
procs=[]
try:
    for command,cwd,port in [
        ([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","5538","--lifespan","off"],root/"backend",5538),
        ([node,"node_modules/vite/bin/vite.js","--host","127.0.0.1","--port","5537","--strictPort"],root/"frontend",5537)
    ]:
        import socket
        with socket.socket() as sock: assert sock.connect_ex(("127.0.0.1",port))!=0
        procs.append(subprocess.Popen(command,cwd=cwd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
        for _ in range(180):
            if procs[-1].poll() is not None:raise RuntimeError("No inició el servidor aislado")
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1",port))==0:break
            time.sleep(.3)
        else:raise RuntimeError("Servidor aislado no disponible")
    spec="e2e/operational-navigation-audit.spec.ts" if audit else "e2e/maintenance-recurrence-revalidation.spec.ts"
    if pending:spec="e2e/maintenance-meter-exchange.spec.ts"
    subprocess.run([node,"node_modules/@playwright/test/cli.js","test",spec,
                    "--project=chromium","--workers=1","--reporter=line,junit","--output",str(qa/"browser-artifacts")],
                   cwd=root/"frontend",env=env,check=True)
finally:
    for p in reversed(procs):p.terminate();p.wait(timeout=15)
