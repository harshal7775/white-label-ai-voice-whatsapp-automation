import asyncio
import sys

import websockets


async def main() -> None:
    url = sys.argv[1]
    async with websockets.connect(url, open_timeout=5):
        print("websocket_connected")


asyncio.run(main())
