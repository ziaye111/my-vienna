"""Run canonical integration tests; hosting and real Google calls are never required."""
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
env = dict(os.environ, PYTHONUTF8="1", MYVIENNA_PLACES_KEY="")

def run_test(name):
    subprocess.run([sys.executable,name],cwd=ROOT,env=env,check=True,timeout=100)

def main():
    for name in ("test_visitor_upgrade_http.py", "test_access_and_recommendations.py",
                 "test_guide_and_operator.py", "test_members_http.py"):
        run_test(name)
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print("Run python test_language_http.py with the local app open on port 8765.")
        return
    with subprocess.Popen([sys.executable,"app.py"],cwd=ROOT,
                          env=dict(env,MYVIENNA_PORT="8765")) as server:
        try:
            for _ in range(50):
                if server.poll() is not None:
                    raise RuntimeError("The test server exited before listening.")
                try:
                    with urlopen("http://127.0.0.1:8765/",timeout=2) as res:
                        if res.status == 200:
                            break
                except (URLError,TimeoutError):
                    time.sleep(.2)
            else:
                raise RuntimeError("Timed out waiting for the local test server.")
            run_test("test_language_http.py")
        finally:
            server.terminate()
            server.wait(timeout=10)

if __name__ == "__main__":
    main()
