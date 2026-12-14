#!/usr/bin/env python3
"""Read or set the gas meter reading of a USE_GAS_METER firmware (command 0x40).

    gas_meter.py A4:C1:38:0B:F8:E1                      # print reading and litres per pulse
    gas_meter.py A4:C1:38:0B:F8:E1 --set 1234.567       # reading in m3 as shown on the meter
    gas_meter.py A4:C1:38:0B:F8:E1 --step 10            # litres per reed switch pulse

Requires `pip install bleak`. On macOS give the CoreBluetooth UUID instead of the MAC.
"""
import argparse
import asyncio
import struct
import sys

from ble_ota import CFG_CHAR, write

CMD_GAS = 0x40
GAS_FMT = "<IH"  # litres (0.001 m3), litres per pulse
LITRES_KEEP = 0xFFFFFFFF  # firmware keeps the current reading


def encode(litres=None, step=None):
    """None keeps the device's value; nothing is read first, so no pulse is overwritten."""
    if litres is not None and not 0 <= litres < LITRES_KEEP:
        raise ValueError("reading must be 0..4294967.294 m3")
    if step is not None and not 1 <= step <= 0xFFFF:
        raise ValueError("step must be 1..65535 litres")
    out = bytes([CMD_GAS]) + struct.pack("<I", LITRES_KEEP if litres is None else litres)
    return out if step is None else out + struct.pack("<H", step)


def decode(r):
    if len(r) < 2 or r[0] != CMD_GAS:
        raise RuntimeError(f"unexpected reply {r.hex()}")
    if len(r) == 2:
        errors = {0xFE: "firmware rejected the value", 0xFD: "flash write failed, value not changed"}
        raise RuntimeError(errors.get(r[1], "firmware built without USE_GAS_METER"))
    return struct.unpack_from(GAS_FMT, r, 1)


async def run(mac, reading, step):
    from bleak import BleakClient, BleakScanner
    dev = await BleakScanner.find_device_by_address(mac, timeout=60)
    if not dev:
        raise TimeoutError("not heard in 60s")
    async with BleakClient(dev, timeout=30) as c:
        replies = asyncio.Queue()
        await c.start_notify(CFG_CHAR, lambda _, d: d[:1] == bytes([CMD_GAS]) and replies.put_nowait(bytes(d)))

        async def ask(data):
            for _ in range(3):  # macOS drops a write sent right after connecting: wait, retry
                await asyncio.sleep(1)
                while not replies.empty():  # drop late replies to an earlier write
                    replies.get_nowait()
                await write(c, CFG_CHAR, data)
                try:
                    return decode(await asyncio.wait_for(replies.get(), 3))
                except asyncio.TimeoutError:
                    continue
            raise TimeoutError("no reply")

        if reading is None and step is None:
            litres, cur_step = await ask(bytes([CMD_GAS]))
        else:
            litres, cur_step = await ask(encode(reading, step))
        print(f"  reading {litres / 1000:.3f} m3, {cur_step} litres per pulse")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mac")
    ap.add_argument("--set", type=float, metavar="M3", help="meter reading in m3")
    ap.add_argument("--step", type=int, metavar="LITRES", help="litres per pulse (default in firmware: 10)")
    a = ap.parse_args()
    reading = None if a.set is None else round(a.set * 1000)
    try:
        if reading is not None or a.step is not None:
            encode(reading, a.step)  # validate before connecting
        asyncio.run(run(a.mac, reading, a.step))
    except Exception as e:
        sys.exit(f"{a.mac}: {e.__class__.__name__}: {e}")


def selftest():
    assert encode(1234567, 10) == bytes.fromhex("40 87d61200 0a00")
    assert encode(1234567) == bytes.fromhex("40 87d61200")
    assert encode(step=1) == bytes.fromhex("40 ffffffff 0100")
    assert decode(bytes.fromhex("40 87d61200 0a00")) == (1234567, 10)
    for bad, msg in ((b"\x40\xfe", "rejected"), (b"\x40\xff", "USE_GAS_METER"), (b"\x40\xfd", "flash write")):
        try:
            decode(bad)
            assert False
        except RuntimeError as e:
            assert msg in str(e)
    for args in ((-1, 10), (0, 0), (LITRES_KEEP, 10)):
        try:
            encode(*args)
            assert False
        except ValueError:
            pass


if __name__ == "__main__":
    selftest()
    main()
