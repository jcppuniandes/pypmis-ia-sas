"""Run the final real browser and corroborate its selected rows on isolated PG."""
import os
import subprocess
import sys
from common import QA,ROOT,NODE,assert_freeze

def main():
    cut="pagination-1206"
    target=QA/"chromium"/cut
    assert_freeze(QA/"release"/cut/"freeze.json")
    scripts=ROOT/"scripts/wave-o4b-close"
    subprocess.run([sys.executable,str(scripts/"reuse_browser_fixture.py")],check=True)
    env=os.environ|{"O4B_CLOSE_BROWSER_FIXTURE":str(target/"fixture.json"),"O4B_CLOSE_BROWSER_OUTPUT":str(target),
                    "E2E_BASE_URL":"http://127.0.0.1:5529","PLAYWRIGHT_JUNIT_OUTPUT_NAME":str(target/"junit.xml")}
    with (target/"playwright.log").open("x",encoding="utf-8") as log:
        subprocess.run([str(NODE),"node_modules/@playwright/test/cli.js","test","e2e/maintenance-close.spec.ts",
                        "--project=chromium","--workers=1","--reporter=line,junit","--output",str(target/"artifacts")],
                       cwd=ROOT/"frontend",env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    subprocess.run([sys.executable,str(scripts/"browser_persistence.py"),"--cut",cut],check=True)
    assert_freeze(QA/"release"/cut/"freeze.json")

if __name__=="__main__":
    main()
