"""Test launcher for environment/zendo-server/server.py outside Docker.

Usage: python tests/_launch_server.py <server_dir> <port>
server.py hard-codes 0.0.0.0:8000 under __main__; this only picks the port.
Everything else - engine, tools, endpoints, token, ZENDO_* env - is the real server.
"""
import sys

server_dir, port = sys.argv[1], int(sys.argv[2])
sys.path.insert(0, server_dir)

import server  # noqa: E402  (reads ZENDO_* env at import, like in the container)

server.mcp.run(transport="streamable-http", host="127.0.0.1", port=port)
