"""Start the browser-test server with an isolated, disposable database."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="orbit-tests-") as directory:
        env = dict(os.environ, POSTGRES_HOST="", DEBUG="1",
                   DATABASE_PATH=str(Path(directory) / "test.sqlite3"))
        command = [sys.executable, "manage.py"]
        subprocess.run(command + ["migrate", "--noinput"], cwd=root, env=env, check=True)
        with subprocess.Popen(command + ["runserver", "127.0.0.1:8001", "--noreload"],
                              cwd=root, env=env) as server:
            signal.signal(signal.SIGTERM, lambda *_: server.terminate())
            server.wait()


if __name__ == "__main__":
    main()
