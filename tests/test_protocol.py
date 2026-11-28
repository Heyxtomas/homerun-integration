"""Offline testy protokolu a dekodéru mapy — spouští se bez Home Assistant.

    python3 tests/test_protocol.py
"""

from __future__ import annotations

import base64
import importlib.util
import struct
import sys
import types
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "philips_homerun"
sys.path.insert(0, str(PACKAGE_DIR))


class _Package(types.ModuleType):
    """Aby šly relativní importy v modulech integrace i mimo Home Assistant."""


def _load(name: str):
    if "homerun_test" not in sys.modules:
        package = _Package("homerun_test")
        package.__path__ = [str(PACKAGE_DIR)]
        sys.modules["homerun_test"] = package
    full_name = f"homerun_test.{name}"
    if full_name in sys.modules:
        return sys.modules[full_name]
    spec = importlib.util.spec_from_file_location(full_name, PACKAGE_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = module
    spec.loader.exec_module(module)
    return module


protocol = _load("protocol")


def test_frame_checksum() -> None:
    frame = protocol.frame(0x27, [0x01, 0x02, 0x00, 0x03])
    assert frame[0] == 0xAA
    assert frame[-1] == sum(frame[3:-1]) & 0xFF
    assert protocol.iter_frames(frame * 2).__next__()[0] == 0x27


def test_extract_0x53() -> None:
    blocks = bytes([0]) + bytes([0x05, 0x00, 0x11, 0x22, 0x01, 0x03, 0x02, 0xFF, 0x00, 0xFF, 0x01])
    blocks += bytes([3]) + bytes([0x05, 0x00, 0x33, 0x44, 0x02, 0x02, 0x01, 0xFF, 0x00, 0xFF, 0x01])
    frame = protocol.frame(0x53, [0x01, 0x02] + list(blocks))
    templates = protocol.extract_templates(frame)
    assert sorted(templates) == ["0", "3"], templates
    raw = bytes.fromhex(templates["3"])
    assert raw[3] == 0x51
    assert raw[-1] == sum(raw[3:-1]) & 0xFF


def test_extract_0x51() -> None:
    first = bytes([1]) + bytes([0x05, 0x00, 0xAA, 0xBB, 0x01, 0x03, 0x02, 0x01, 0x00])
    second = bytes([2]) + bytes([0x05, 0x00, 0xCC, 0xDD, 0x01, 0x02, 0x00, 0x01, 0x00])
    frame = protocol.frame(0x51, [0x01, 0x02] + list(first) + list(second))
    templates = protocol.extract_templates(frame)
    assert sorted(templates) == ["1", "2"], templates


def test_build_room_frame() -> None:
    block = bytes([1]) + bytes([0x05, 0x00, 0xAA, 0xBB, 0x01, 0x03, 0x02, 0x01, 0x00])
    templates = protocol.extract_templates(protocol.frame(0x51, [0x01, 0x01] + list(block)))
    built = protocol.build_room_frame(templates["1"], passes=2, suction=4, water=0)
    index = built.index(b"\x05\x00", 3)
    assert (built[index + 4], built[index + 5], built[index + 6]) == (2, 4, 0)
    assert built[-1] == sum(built[3:-1]) & 0xFF
    assert built[3] == 0x51


def test_room_sequence() -> None:
    block = bytes([0]) + bytes([0x05, 0x00, 0x01, 0x02, 0x01, 0x02, 0x01, 0x01, 0x00])
    templates = protocol.extract_templates(protocol.frame(0x51, [0x01, 0x01] + list(block)))
    payloads = protocol.build_room_sequence([0], templates, suction=3, water=0)
    assert payloads[0] == protocol.WAKE and payloads[1] == protocol.SYNC
    room_frame = base64.b64decode(payloads[2])
    assert room_frame[3] == 0x51
    assert base64.b64decode(payloads[3]).hex() == protocol.order_frame([0]).hex()
    try:
        protocol.build_room_sequence([4], templates)
    except ValueError as err:
        assert "Chybí šablona" in str(err)
    else:
        raise AssertionError("chybějící šablona měla vyhodit ValueError")


def test_decode_dp15_variants() -> None:
    frame = protocol.frame(0x53, [0x01, 0x00])
    assert protocol.decode_dp15(base64.b64encode(frame).decode()) == frame
    assert protocol.decode_dp15(frame.hex()) == frame
    assert protocol.decode_dp15(frame) == frame
    assert protocol.decode_dp15(None) == b""


def test_map_decode_and_render() -> None:
    import io

    import lz4.block
    from PIL import Image

    _load("const")
    map_helper = _load("map")

    width, height = 4, 3
    grid = bytes([0xFF, 0xF9, 0x00, 0x00, 0xF4, 0xF4, 0x04, 0x04, 0xFF, 0xFF, 0xFF, 0xFF])
    room_section = bytes([6]) + b"Kuchyn"
    payload = grid + room_section
    compressed = lz4.block.compress(payload, store_size=False)
    header = [0, 0, width, height, 0, 0, 5, 0, 0, 0, len(payload), len(compressed)]
    raw = b"".join(struct.pack(">H", value) for value in header) + compressed

    decoded_grid, decoded_w, decoded_h, section = map_helper.decode(raw)
    assert (decoded_w, decoded_h) == (width, height), (decoded_w, decoded_h)
    assert decoded_grid == grid, decoded_grid.hex()
    assert map_helper.room_names(section) == {0: "Kuchyn"}, map_helper.room_names(section)

    png = map_helper.render_map(raw, scale=4)
    assert png and png[:4] == b"\x89PNG"
    image = Image.open(io.BytesIO(png))
    assert image.size == (width * 4, height * 4)


def test_lz4_block_decoder_overlap() -> None:
    """Pure-Python dekodér musí zvládnout i překrývající se match."""
    _load("const")
    map_helper = _load("map")

    # literál "abc", pak match s offsetem 3 a délkou 4 (překryv) → "abcabca"
    block = bytes([0x30]) + b"abc" + bytes([0x03, 0x00])
    assert map_helper.lz4_block_decompress(block, 7) == b"abcabca"


def test_lz4_block_matches_library() -> None:
    """Fallback musí dát stejný výsledek jako knihovna lz4."""
    import importlib.util

    if importlib.util.find_spec("lz4") is None:
        print("     (lz4 není nainstalované, přeskakuji srovnání)")
        return

    import lz4.block

    _load("const")
    map_helper = _load("map")

    payload = bytes(range(256)) * 40 + b"konec" * 100
    compressed = lz4.block.compress(payload, store_size=False)
    assert map_helper.lz4_block_decompress(compressed, len(payload)) == payload


def test_decode_without_lz4_library() -> None:
    """Mapa se musí dekódovat i v prostředí bez knihovny lz4 (HA na Pythonu 3.14)."""
    import struct

    _load("const")
    map_helper = _load("map")

    width, height = 2, 2
    payload = bytes([0xFF, 0xF4, 0x00, 0x00])
    block = bytes([len(payload) << 4]) + payload
    header = [0, 0, width, height, 0, 0, 5, 0, 0, 0, len(payload), len(block)]
    raw = b"".join(struct.pack(">H", value) for value in header) + block

    saved = sys.modules.get("lz4")
    sys.modules["lz4"] = None  # donutí import lz4.block selhat
    try:
        grid, decoded_w, decoded_h, _section = map_helper.decode(raw)
    finally:
        if saved is None:
            sys.modules.pop("lz4", None)
        else:
            sys.modules["lz4"] = saved

    assert (decoded_w, decoded_h) == (width, height)
    assert grid == payload


def test_map_info_and_room_geometry() -> None:
    """Z hlavičky a gridu musí jít spočítat plochy a středy místností."""
    _load("const")
    map_helper = _load("map")

    width, height = 4, 3
    grid = bytes([0xFF, 0xF4, 0x00, 0x00, 0xF4, 0xF4, 0x04, 0x04, 0xFF, 0xFF, 0xFF, 0xFF])
    payload = grid + bytes([6]) + b"Kuchyn"
    # literál delší než 15 bajtů: token 0xF0 + (délka - 15) + data
    block = bytes([0xF0, len(payload) - 15]) + payload
    header = [0, 0, width, height, 0, 0, 50, 0, 0, 0, len(payload), len(block)]
    raw = b"".join(struct.pack(">H", value) for value in header) + block

    info = map_helper.map_info(raw)
    assert (info["width"], info["height"], info["cell_cm"]) == (4, 3, 50), info

    rooms = map_helper.room_geometry(raw)
    assert sorted(rooms) == [0, 1], sorted(rooms)
    first = rooms[0]
    assert first["cells"] == 2, first
    assert first["area_m2"] == 0.5, first  # 2 buňky po 50 cm = 0,5 m²
    assert first["bbox_cells"] == {"x": 2, "y": 0, "w": 2, "h": 1}, first
    assert first["center_pct"] == {"x": 62.5, "y": 0.0}, first
    assert first["name"] == "Kuchyn", first


def test_decode_ignores_bogus_size_field() -> None:
    """Pole [10] hlavičky bývá menší než grid — decode ho nesmí použít jako limit."""
    _load("const")
    map_helper = _load("map")

    width, height = 2, 2
    payload = bytes([0xFF, 0xF4, 0x00, 0x00]) + bytes([5]) + b"Kuchy"
    block = bytes([len(payload) << 4]) + payload
    header = [0, 0, width, height, 0, 0, 5, 0, 0, 0, 10, len(block)]
    raw = b"".join(struct.pack(">H", value) for value in header) + block

    grid, decoded_w, decoded_h, section = map_helper.decode(raw)
    assert (decoded_w, decoded_h) == (width, height)
    assert grid == payload[:4], grid.hex()
    assert section == payload[4:], section


def test_device_merges_partial_status_packets() -> None:
    """Během úklidu robot posílá jen změněné DP — HomerunDevice je musí slévat."""
    _load("const")

    replies = [
        {"dps": {"5": "charging", "8": 80}},
        {"dps": {"8": 79}},
        {"dps": {"5": "smart", "8": 78}},
    ]

    class _FakeDevice:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def set_version(self, version):
            pass

        def set_socketTimeout(self, timeout):
            pass

        def set_socketPersistent(self, persistent):
            pass

        def status(self):
            return replies.pop(0) if replies else {"dps": {}}

        def close(self):
            pass

    fake = types.ModuleType("tinytuya")
    fake.OutletDevice = _FakeDevice
    saved = sys.modules.get("tinytuya")
    sys.modules["tinytuya"] = fake
    try:
        device_module = _load("device")
        device = device_module.HomerunDevice("192.0.2.1", "device", "key")
        first = device.status()
        second = device.status()
    finally:
        if saved is None:
            sys.modules.pop("tinytuya", None)
        else:
            sys.modules["tinytuya"] = saved

    assert first == {"5": "charging", "8": 79}, first
    assert second == {"5": "smart", "8": 78}, second


def test_capture_survives_bad_payload() -> None:
    """Err 904 ('Unexpected Payload') nesmí ukončit naslouchání před rámcem."""
    _load("const")

    block = bytes([1]) + bytes([0x05, 0x00, 0xAA, 0xBB, 0x01, 0x03, 0x02, 0x01, 0x00])
    frame = protocol.frame(0x51, [0x01, 0x01] + list(block))
    good = base64.b64encode(frame).decode()

    class _FakeDevice:
        queue = [
            {"Error": "Unexpected Payload from Device", "Err": "904"},
            {"dps": {"15": good}},
        ]

        def __init__(self, *args, **kwargs) -> None:
            pass

        def set_version(self, version):
            pass

        def set_socketTimeout(self, timeout):
            pass

        def set_socketPersistent(self, persistent):
            pass

        def status(self):
            return {"dps": {"5": "charging"}}

        def set_value(self, dp, value):
            return {"dps": {"15": value}}

        def receive(self):
            return _FakeDevice.queue.pop(0) if _FakeDevice.queue else None

        def close(self):
            pass

    fake = types.ModuleType("tinytuya")
    fake.OutletDevice = _FakeDevice
    saved = sys.modules.get("tinytuya")
    sys.modules["tinytuya"] = fake
    try:
        device_module = _load("device")
        device = device_module.HomerunDevice("192.0.2.1", "device", "key")
        templates = device.capture_templates(0.5)
        stats = device.last_capture or {}
    finally:
        if saved is None:
            sys.modules.pop("tinytuya", None)
        else:
            sys.modules["tinytuya"] = saved
        sys.modules.pop("homerun_test.device", None)

    assert sorted(templates) == ["1"], templates
    assert stats.get("errors") == 1, stats
    assert stats.get("reconnects") == 1, stats
    assert stats.get("packets") == 1, stats


def test_dp_registry_covers_constants() -> None:
    """Každý DP z const.py musí být v registry — jinak o něm nikdo nic neví."""
    const = _load("const")
    registry = _load("dp_registry")

    constants = {
        value
        for name, value in vars(const).items()
        if name.startswith("DP_") and isinstance(value, int)
    }
    documented = set(registry.DP_REGISTRY)
    assert constants == documented, sorted(constants ^ documented)
    for entry in registry.DP_REGISTRY.values():
        assert entry.name, entry
        assert entry.note, entry
        assert entry.access in ("r", "rw"), entry
        assert entry.verification in registry.VERIFICATIONS, entry


def test_dp_registry_flags_undocumented() -> None:
    """DP, který registry nezná, se musí objevit v diagnostice."""
    registry = _load("dp_registry")
    assert registry.unknown_dps({"5": "charging", "99": 1}) == [99]
    assert registry.unknown_dps({"5": "charging", "8": 90}) == []
    assert registry.get(5).verification is registry.Verification.VERIFIED
    assert registry.get(41).verification is registry.Verification.UNKNOWN
    counts = registry.summary()
    assert sum(counts.values()) == len(registry.DP_REGISTRY), counts


def test_capture_does_not_block_polling() -> None:
    """Naslouchání na DP 15 nesmí držet zámek — jinak by zamrzl celý polling."""
    import threading
    import time

    _load("const")
    listening = threading.Event()
    release = threading.Event()

    class _FakeDevice:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def set_version(self, version):
            pass

        def set_socketTimeout(self, timeout):
            pass

        def set_socketPersistent(self, persistent):
            pass

        def status(self):
            return {"dps": {"5": "charging"}}

        def set_value(self, dp, value):
            return {"dps": {"15": value}}

        def receive(self):
            listening.set()
            release.wait(0.05)
            return None

        def close(self):
            pass

    fake = types.ModuleType("tinytuya")
    fake.OutletDevice = _FakeDevice
    saved = sys.modules.get("tinytuya")
    sys.modules["tinytuya"] = fake
    finished = threading.Event()
    try:
        device_module = _load("device")
        device = device_module.HomerunDevice("192.0.2.1", "device", "key")

        def _capture() -> None:
            try:
                device.capture_frames(0.6)
            finally:
                finished.set()

        worker = threading.Thread(target=_capture, daemon=True)
        worker.start()
        assert listening.wait(1.0), "naslouchání vůbec nezačalo"

        started = time.time()
        dps = device.status()
        elapsed = time.time() - started

        release.set()
        worker.join(3)
    finally:
        if saved is None:
            sys.modules.pop("tinytuya", None)
        else:
            sys.modules["tinytuya"] = saved
        # Modul device.py se načetl s falešným tinytuya; další test si musí
        # načíst vlastní, jinak by dědil tuhle atrapu.
        sys.modules.pop("homerun_test.device", None)

    assert dps == {"5": "charging"}, dps
    assert elapsed < 0.3, f"status() se zablokoval na {elapsed:.2f} s"
    assert finished.is_set(), "naslouchání neskončilo"


def main() -> int:
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    failures = 0
    for test in tests:
        try:
            test()
        except Exception as err:  # noqa: BLE001
            failures += 1
            print(f"FAIL {test.__name__}: {type(err).__name__}: {err}")
        else:
            print(f"ok   {test.__name__}")
    print(f"\n{len(tests) - failures}/{len(tests)} prošlo")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
