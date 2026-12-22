"""python -m web [--port 8000] [--offline]"""

import argparse

import uvicorn

from .server import create_app


def main() -> None:
    p = argparse.ArgumentParser(prog="web")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--offline", action="store_true", help="do not connect to testnet; juries are drawn from local random numbers")
    a = p.parse_args()

    from .network import ChainBeacon, DemoSigner, Reader

    reader = Reader()
    if not a.offline:
        reader.start()
    print(f"hwnet marketplace: http://{'localhost' if a.host in ('127.0.0.1', '0.0.0.0') else a.host}:{a.port}")
    uvicorn.run(create_app(reader, ChainBeacon(reader), DemoSigner()), host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
