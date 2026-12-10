"""Start the extracted source bundle, then check its core visitor and owner routes."""
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def check(route, expected, status=200):
    try:
        with urlopen("http://127.0.0.1:8765" + route, timeout=4) as response:
            assert response.status == status
            assert expected in response.read().decode()
    except HTTPError as error:
        if status != error.code or expected not in error.read().decode():
            raise


def main():
    root = Path(sys.argv[1]).resolve(strict=True)
    env = dict(os.environ, MYVIENNA_PORT="8765", MYVIENNA_PLACES_KEY="")
    with subprocess.Popen([sys.executable, "app.py"], cwd=root, env=env) as server:
        try:
            for _ in range(50):
                if server.poll() is not None:
                    raise RuntimeError("The extracted app exited before accepting requests.")
                try:
                    check("/", "Vienna, your way.")
                    break
                except (URLError, TimeoutError):
                    time.sleep(.2)
            else:
                raise RuntimeError("The extracted app did not start in time.")
            check("/places/mirage-prater", "Prater 75, 1020 Wien")
            check("/places/cafe-central?photo=2", "cafe-central-exterior.jpg")
            check("/account/register", "Create an account")
            check("/admin", "Operator sign-in", 401)
            print("Extracted bundle works with a fresh PostgreSQL database.")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
