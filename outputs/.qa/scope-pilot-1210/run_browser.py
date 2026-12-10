import os,socket,subprocess,time,sys,shutil
from pathlib import Path
q=Path(__file__).resolve().parent
base=q/"checkout"
assert q.name=="scope-pilot-1210"
env=os.environ|dict(DATABASE_URL="postgresql+psycopg://o4a:o4a@127.0.0.1:5571/scope_pilot_1210",AUTO_CREATE_SCHEMA="false",VITE_DEV_PROXY_TARGET="http://127.0.0.1:5548",VITE_API_BASE_URL="/api/v1")
node=shutil.which("node")
def listening(port):
    with socket.socket() as s:return not s.connect_ex(("127.0.0.1",port))
children=[]
try:
    for port,cmd,cwd in [(5548,[sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","5548","--lifespan","off"],base/"backend"),(5547,[node,"node_modules/vite/bin/vite.js","--host","127.0.0.1","--port","5547","--strictPort"],base/"frontend")]:
        assert not listening(port)
        with (q/f"server-{port}.log").open("w") as log:
            proc=subprocess.Popen(cmd,cwd=cwd,env=env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        children.append(proc)
        for _ in range(240):
            if listening(port):break
            if proc.poll() is not None:raise RuntimeError(port)
            time.sleep(.5)
        else:raise TimeoutError(port)
    subprocess.run([node,sys.argv[1]],env=env,cwd=base/"frontend",check=True)
finally:
    for p in reversed(children):p.terminate();p.wait(timeout=20)
