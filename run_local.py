"""Launch the local dashboard and two independent demo processes."""
import os
from pathlib import Path
import subprocess
import sys
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
processes = {}


def start(port):
    env = os.environ.copy()
    if port == 8000:
        module = "backend.main:app"
        for i in (1, 2):
            env[f"WEB_0{i}_HEALTH_URL"] = f"http://127.0.0.1:800{i}/health"
    else:
        module = "demo.main:app"
        env["INSTANCE_NAME"] = f"web-0{port - 8000}"
    processes[port] = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", module, "--host", "127.0.0.1",
         "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env
    )


def stop(port):
    proc = processes[port]
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def main():
    try:
        for port in (8000, 8001, 8002):
            start(port)
        time.sleep(2)
        if any(proc.poll() is not None for proc in processes.values()):
            sys.exit("Startup failed. Check dependencies and ports 8000-8002.")
        print("Dashboard: http://127.0.0.1:8000  |  API: http://127.0.0.1:8000/docs")
        while True:
            choice = input("1 or 2: toggle a demo server | b: open browser | q: quit > ").strip().lower()
            if choice == "q":
                break
            if choice == "b":
                webbrowser.open("http://127.0.0.1:8000")
            if choice in ("1", "2"):
                port = 8000 + int(choice)
                if processes[port].poll() is None:
                    stop(port)
                    print(f"Stopped web-0{choice}")
                else:
                    start(port)
                    print(f"Starting web-0{choice}")
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        for port in processes:
            stop(port)


if __name__ == "__main__":
    main()
