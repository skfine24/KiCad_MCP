import os
import sys

profile = os.environ.get("KICAD_MCP_PROFILE", "full").strip().lower()
if profile == "core":
    from .core_server import main
else:
    from .server import main

if __name__ == "__main__":
    sys.exit(main())
