"""Create an ephemeral, non-superuser database connection for CI only."""
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess

def main():
    root = Path(os.environ["LOCALAPPDATA"]) / "MyViennaPg18"
    boot = os.environ["CI_BOOTSTRAP_PASSWORD"]
    port = os.environ["CI_DATABASE_PORT"]
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise SystemExit("Invalid CI PostgreSQL port.")
    psql = shutil.which("psql")
    if not psql:
        raise SystemExit("psql is required.")
    app_password = secrets.token_hex(32)
    sql = f"""
    CREATE ROLE myvienna_ci_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '{app_password}';
    GRANT USAGE, CREATE ON SCHEMA public TO myvienna_ci_app;
    """
    sub_env = dict(os.environ, PGPASSWORD=boot, PGCONNECT_TIMEOUT="5")
    subprocess.run([psql, "-Xqw", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-h",
                    "127.0.0.1", "-p", port, "-d", "myvienna_ci"], input=sql.encode(),
                   env=sub_env, check=True)
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    path = root / "app-db.json"
    with path.open("x", encoding="utf-8") as out:
        json.dump(dict(psql=psql, host="127.0.0.1", port=int(port),
                       user="myvienna_ci_app", dbname="myvienna_ci", password=app_password), out)
    path.chmod(0o600)

if __name__ == "__main__":
    main()
