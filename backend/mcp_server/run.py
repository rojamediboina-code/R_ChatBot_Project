from __future__ import annotations

import uvicorn


def main() -> None:
    uvicorn.run("mcp_server.server:app", host="0.0.0.0", port=8001, reload=False)


if __name__ == "__main__":
    main()
