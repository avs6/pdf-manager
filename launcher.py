from __future__ import annotations

import os
import sys
import time
import socket
import threading
import webbrowser


HOST = "127.0.0.1"
PORT_CANDIDATES = [8443, 8445, 8446]
STARTUP_TIMEOUT_S = 25.0
POLL_INTERVAL_S = 0.2


def resource_path(rel: str) -> str:
    # When bundled by PyInstaller, files are extracted to sys._MEIPASS
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def exe_dir() -> str:
    # Directory where the EXE lives (or script dir during dev runs)
    return os.path.dirname(os.path.abspath(sys.argv[0]))


def is_listening(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        try:
            s.connect((host, port))
            return True
        except Exception:
            return False


def pick_port() -> int | None:
    for p in PORT_CANDIDATES:
        if not is_listening(HOST, p):
            return p
    return None


def redirect_logs(log_path: str) -> None:
    # Always create a log beside the EXE for easy debugging
    log_file = open(log_path, "w", encoding="utf-8")
    sys.stdout = log_file
    sys.stderr = log_file
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:
        pass


def open_browser_when_ready(port: int) -> None:
    url = f"http://{HOST}:{port}"
    deadline = time.time() + STARTUP_TIMEOUT_S
    while time.time() < deadline:
        if is_listening(HOST, port):
            try:
                webbrowser.open(url, new=1)
            except Exception:
                pass
            return
        time.sleep(POLL_INTERVAL_S)


def main() -> int:
    log_path = os.path.join(exe_dir(), "pdf-manager.log")
    redirect_logs(log_path)

    print("Starting PDF Manager...")
    print("EXE dir:", exe_dir())
    print("sys.executable:", sys.executable)

    port = pick_port()
    if port is None:
        print("ERROR: All ports busy:", PORT_CANDIDATES)
        return 1

    print("Selected port:", port)

    # Hard-force Streamlit settings (env + CLI flags).
    # The key here is: we will pass ONLY FLAGS to bootstrap.run(args=...),
    # and app.py is passed as main_script_path.
    os.environ["STREAMLIT_SERVER_ADDRESS"] = HOST
    os.environ["STREAMLIT_SERVER_PORT"] = str(port)
    os.environ["STREAMLIT_SERVER_HEADLESS"] = "true"
    os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    os.environ["STREAMLIT_GLOBAL_DEVELOPMENT_MODE"] = "false"

    app_py = resource_path("app.py")
    print("App path:", app_py)
    if not os.path.exists(app_py):
        print("ERROR: app.py not found in bundle (check --add-data).")
        return 2

    # Open the browser only after the chosen port is actually listening
    threading.Thread(target=open_browser_when_ready, args=(port,), daemon=True).start()

    try:
        from streamlit.web import bootstrap

        # IMPORTANT:
        # args must be ONLY the flags that come AFTER:
        #   streamlit run app.py <FLAGS...>
        # Do NOT include "run" or "app.py" in args.
        flags = [
            "--server.address", HOST,
            "--server.port", str(port),
            "--server.headless", "true",
            "--browser.gatherUsageStats", "false",
        ]

        print("Launching Streamlit with flags:", flags)

        bootstrap.run(
            main_script_path=app_py,
            command_line="streamlit run",
            args=flags,
            flag_options={},
        )
        return 0

    except Exception as e:
        print("FATAL:", repr(e))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
