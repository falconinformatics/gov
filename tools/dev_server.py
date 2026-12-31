"""Run gov for development: throwaway settings, a scratch notebook folder and a fixed token.

    python tools/dev_server.py   ->   http://localhost:8899/?token=dev
    python tools/dev_server.py 8911   the same on another port
"""

import os
import sys
import tempfile
from pathlib import Path

scratch = Path(tempfile.gettempdir()) / "gov-dev"
(scratch / "notebooks").mkdir(parents=True, exist_ok=True)
os.environ["GOV_HOME"] = str(scratch / "home")

from gov.server import GovServer  # noqa: E402 - GOV_HOME has to be set first

if __name__ == "__main__":
    server = GovServer(int(sys.argv[1]) if len(sys.argv) > 1 else 8899, scratch / "notebooks", token="dev")
    print(server.private_address, flush=True)
    try:
        server.serve_forever()
    finally:
        server.close()
