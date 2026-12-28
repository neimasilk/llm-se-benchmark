"""TCP relay: the only route out of the agents' internal network (to Ollama)."""
import asyncio
import os

TARGET = (os.environ["TARGET_HOST"], int(os.environ["TARGET_PORT"]))


async def pipe(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except ConnectionError:
        pass
    finally:
        w.close()


async def handle(r, w):
    try:
        ur, uw = await asyncio.open_connection(*TARGET)
    except OSError:
        w.close()
        return
    await asyncio.gather(pipe(r, uw), pipe(ur, w))


async def main():
    server = await asyncio.start_server(handle, "0.0.0.0", 11434)
    await server.serve_forever()


asyncio.run(main())
