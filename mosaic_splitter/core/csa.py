"""Siemens CSA 私有头解析（CSA1 / CSA2 "SV10"）。"""
from __future__ import annotations

import struct

TAG_CSA_IMAGE_HEADER = (0x0029, 0x1010)
TAG_CSA_SERIES_HEADER = (0x0029, 0x1020)


def parse_csa(raw: bytes) -> dict:
    """返回 {name: [values]}；无法解析时返回空字典。"""
    if not raw or len(raw) < 16:
        return {}
    ptr = 0
    if raw[:4] == b"SV10":
        csa_type, ptr = 2, 8
    else:
        csa_type = 1
    n_tags, _ = struct.unpack_from("<2I", raw, ptr)
    ptr += 8
    if not 0 < n_tags <= 128:
        return {}
    result: dict = {}
    tag0_n_items = None
    for tag_no in range(n_tags):
        if ptr + 84 > len(raw):
            break
        name = raw[ptr:ptr + 64].split(b"\x00", 1)[0].decode("latin-1")
        vm, = struct.unpack_from("<i", raw, ptr + 64)
        vr = raw[ptr + 68:ptr + 72].split(b"\x00", 1)[0].decode("latin-1").strip()
        _syngodt, n_items, _xx = struct.unpack_from("<3i", raw, ptr + 72)
        ptr += 84
        if tag_no == 0:
            tag0_n_items = n_items
        items = []
        for item_no in range(n_items):
            if ptr + 16 > len(raw):
                break
            x0, x1, _x2, _x3 = struct.unpack_from("<4i", raw, ptr)
            ptr += 16
            if csa_type == 1:
                item_len = x0 - (tag0_n_items or 0)
                if item_len < 0 or ptr + item_len > len(raw):
                    break
            else:
                item_len = x1
                if ptr + item_len > len(raw):
                    break
            if item_len > 0:
                if vm == 0 or item_no < vm:
                    items.append(_value(raw[ptr:ptr + item_len], vr))
                ptr += item_len
                ptr += (4 - item_len % 4) % 4
        result[name] = items
    return result


def _value(b: bytes, vr: str):
    s = b.split(b"\x00", 1)[0].decode("latin-1").strip()
    if s == "":
        return None
    try:
        if vr in ("FL", "FD", "DS"):
            return float(s)
        if vr in ("IS", "SL", "SS", "UL", "US"):
            return int(float(s))
    except ValueError:
        pass
    return s


def read_csa_image(ds) -> dict:
    if TAG_CSA_IMAGE_HEADER not in ds:
        return {}
    v = ds[TAG_CSA_IMAGE_HEADER].value
    if isinstance(v, (bytes, bytearray)):
        return parse_csa(bytes(v))
    return {}
