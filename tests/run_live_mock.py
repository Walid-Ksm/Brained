"""Run pytest with the contract tests pointed at a disposable local mock."""

import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn


def main():
    os.environ["MOCK_API_PROFILE"] = "test"
    os.environ["API_TEST_CONTROLS"] = "1"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/mock-api"))
    config = uvicorn.Config("mock_api.main:app", log_level="warning")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        os.environ["API_BASE_URL"] = f"http://127.0.0.1:{listener.getsockname()[1]}/api/v1"
        server = uvicorn.Server(config)
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and worker.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("The live test mock did not start.")
            return pytest.main(["-q"])
        finally:
            server.should_exit = True
            worker.join(5)


if __name__ == "__main__":
    raise SystemExit(main())
