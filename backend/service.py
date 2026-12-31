"""Start one private service on an OS-assigned loopback port."""
import json
import logging
import os
import socket
import sys
import threading


def run():
    if sys.argv[1:] == ["--web-check"]:
        from omnios.webcheck import main
        return main()
    if len(sys.argv) == 3 and sys.argv[1] == "--qemu-worker":
        from omnios.qemu_worker import supervise
        return supervise(sys.argv[2])
    import psutil
    import uvicorn
    from omnios.main import create_app

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    token = os.environ.pop("OMNIOS_SESSION_TOKEN", "")
    application = create_app(token)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", int(os.environ.get("OMNIOS_PORT", "0"))))
        listener.listen(128)
        server = uvicorn.Server(uvicorn.Config(application, access_log=False, log_level="warning",
                                               proxy_headers=False, timeout_graceful_shutdown=5))
        parent_pid = os.getenv("OMNIOS_PARENT_PID")
        if parent_pid:
            parent = psutil.Process(int(parent_pid))

            def watch_parent():
                parent.wait()
                server.should_exit = True
            threading.Thread(target=watch_parent, daemon=True).start()
        print(json.dumps({"port": listener.getsockname()[1]}), flush=True)
        server.run(sockets=[listener])
    return 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    raise SystemExit(run())
