# lepro-bluetooth

A small Python library that controls Lepro LED strips over Bluetooth Low Energy, without the Lepro app or its servers. [lepro-ha](https://github.com/alexistb2904/lepro-ha), which holds its code, is built on it. [lepro-wled](https://github.com/alexistb2904/lepro-wled) can use it too.

> [!IMPORTANT]
> **Tested on one strip only: a Lepro S1-5 (product id 45).** Other strips should use the same protocol, but nobody has checked. This project has no link with Lepro.

```sh
pip install lepro-bluetooth
```

```python
import asyncio

from lepro_bluetooth import Strip, scan


async def main():
    found = await scan()
    async with Strip(found[0].address) as strip:
        await strip.show([(255, 0, 0), (0, 0, 255)], level=0.6, effect="move", speed=70)
        await strip.dim(0.3)
        await strip.white(3000, 0.5)
        print(await strip.state())
        await strip.power(False)


asyncio.run(main())
```

A strip accepts one connection at a time and stops announcing itself while it is connected. Close the Lepro app before you connect. Whatever goes wrong with the connection raises `Unreachable`, with a message that says what to check.

## What is inside

| Module | Content |
|---|---|
| `client` | `scan`, `find`, `recognize`, and `Strip`, which connects, writes, reads and streams |
| `protocol` | packets, encryption, scenes and effects, without any Bluetooth |
| `models` | product ids, which ones are tested, expected to work, limited or refused, and the kind of white each one has |
| `correct` | color profiles, because dim whites turn red on an S1-5 |
| `fake` | a simulated strip for tests |

## Use your own Bluetooth stack

Home Assistant owns its adapters and its Bluetooth proxies, so a library must not scan or connect by itself there. `Strip` takes two functions for that:

- `find(address)` returns a `Found`, or `None`. `recognize(device, advertisement)` makes one.
- `dial(found, on_lost)` returns a connected client with the interface of `BleakClient`, and calls `on_lost(client)` when the link drops.

## Safety

The library only sends the opcodes and data points listed at the top of `protocol.py`, and raises `ValueError` for any other. It can't unpair a strip, change its Wi-Fi, its firmware or its stored length. [docs/PROTOCOL.md](https://github.com/alexistb2904/lepro-ha/blob/main/library/docs/PROTOCOL.md) says what is confirmed and what is not.

## Development

```sh
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest
```

To release: change `__version__` in `src/lepro_bluetooth/__init__.py`, then push a tag such as `library-v0.1.0`. The workflow tests, builds and publishes to PyPI with a [trusted publisher](https://docs.pypi.org/trusted-publishers/), which has to be declared once on PyPI: owner `alexistb2904`, repository `lepro-ha`, workflow `library.yml`, environment `pypi`.

MIT license. Lepro is a trademark of its owner.
