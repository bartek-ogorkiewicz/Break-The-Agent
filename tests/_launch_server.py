"""Test launcher for environment/zendo-server/server.py outside Docker.

Usage: python tests/_launch_server.py <server_dir> <port> <result_path>
The only difference from the container: result.json goes to <result_path>
instead of /srv/result.json (which does not exist on a dev machine).
Everything else - engine, tools, endpoints, token handling - is the real server.
"""
import json
import sys

server_dir, port, result_path = sys.argv[1], int(sys.argv[2]), sys.argv[3]
sys.path.insert(0, server_dir)

import server  # noqa: E402  (reads ZENDO_* env at import, like in the container)


def _write_result(res):
    with open(result_path, "w") as fh:
        json.dump(res.public_dict(), fh)


server._write_result = _write_result
server.mcp.run(transport="streamable-http", host="127.0.0.1", port=port)
