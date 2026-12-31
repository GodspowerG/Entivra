"""Run from the repository root. Always creates a disposable PostgreSQL cluster."""
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile


def main():
    binary = shutil.which("initdb")
    if not binary:
        raise SystemExit("Put the PostgreSQL bin directory on PATH first")
    bin_dir = Path(binary).parent
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "db"
        secret = secrets.token_urlsafe(32)
        password = Path(tmp) / "password"
        password.write_text(secret + "\n")
        subprocess.run([binary, "-D", data, "-U", "postgres", "-A", "scram-sha-256",
                        "--pwfile", password, "-E", "UTF8", "--locale=C"], check=True)
        password.unlink()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        env = dict(os.environ, ENTIVRA_DISPOSABLE_RUN="1", DB_HOST="127.0.0.1", DB_NAME="postgres", DB_PORT=port,
                   DB_USER="postgres", DB_PASSWORD=secret, MIGRATION_DB_NAME="postgres",
                   MIGRATION_DB_USER="postgres", MIGRATION_DB_PASSWORD=secret,
                   JWT_SECRET_KEY=secrets.token_urlsafe(48), JWT_ALGORITHM="HS256",
                   JWT_ACCESS_TOKEN_EXPIRE_MINUTES="15",
                   ENTIVRA_TEST_POSTGRES_URL=f"postgresql+psycopg://postgres:{secret}@127.0.0.1:{port}/postgres")
        env["ENTIVRA_FACTOR_KEY"] = secrets.token_urlsafe(48)
        env.pop("ENTIVRA_INVITE_CODE", None)
        env["PYTHON_DOTENV_DISABLED"] = "1"
        ctl = [bin_dir / "pg_ctl", "-D", data, "-w"]
        subprocess.run(ctl + ["-o", f"-h 127.0.0.1 -p {port} -c unix_socket_directories=''", "start"], check=True)
        try:
            def run(*args):
                subprocess.run([sys.executable, "-m", *args], env=env, check=True)

            run("scripts.upgrade_check")
            run("alembic", "check")
            run("alembic", "downgrade", "base")
            run("alembic", "upgrade", "head")
            run("unittest", "discover", "-s", "tests", "-v")
            run("scripts.migrated_api")
            if "--browser" in sys.argv:
                env["ENTIVRA_INVITE_CODE"] = secrets.token_urlsafe(24)
                run("scripts.browser_flow")
        finally:
            subprocess.run(ctl + ["-m", "fast", "stop"], check=True)


if __name__ == "__main__":
    main()
