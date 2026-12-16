"""Fill the main enclosures of single-symbol EasyEDA SchLibs in the merge stage."""
import re
import struct

import olefile
from catalog import codec


def records(data):
    pos = 0
    while pos < len(data):
        size = int.from_bytes(data[pos:pos+3], "little")
        end = pos + 4 + size
        if end > len(data):
            raise ValueError("SchLib record truncated")
        yield data[pos:end]
        pos = end


def outline(record):
    # Altium omits zero-valued coordinates. Keep fractional vertices as written.
    fields = dict(re.findall(rb"\|([A-Z0-9_.]+)=([^|\0]*)", record))
    def coord(key):
        return int(fields.get(key, b"0")) + int(fields.get(key + b"_FRAC", b"0")) / 100000

    if fields[b"RECORD"] == b"14":
        return [(coord(k+b".X"), coord(k+b".Y")) for k in (b"LOCATION", b"CORNER")]
    return [(coord(b"X"+str(i).encode()), coord(b"Y"+str(i).encode()))
            for i in range(1, int(fields[b"LOCATIONCOUNT"])+1)]


def fill_data(data):
    rows = list(records(data))
    if not rows[0][4:].startswith(b"|RECORD=1|") or b"|PARTCOUNT=2|" not in rows[0]:
        return data
    pins = [struct.unpack_from("<hh", r, 22) for r in rows if r[4:8] == b"\x02\0\0\0"]
    if not pins:
        return data
    shapes = {i: outline(r) for i, r in enumerate(rows)
              if r[4:].startswith((b"|RECORD=6|", b"|RECORD=14|", b"|RECORD=7|"))}
    candidates = []
    for i, points in shapes.items():
        r = rows[i][4:]
        if r.startswith(b"|RECORD=6|"):
            # A rounded rectangle, or an outline whose final side is a separate line.
            closed = points[0] == points[-1] or any(
                len(edge) == 2 and set(edge) == {points[0], points[-1]}
                and rows[j][4:].startswith(b"|RECORD=6|") for j, edge in shapes.items())
            if not closed or len(set(points)) < 4:
                continue
        elif r.startswith(b"|RECORD=7|") and len(set(points)) < 4:
            continue
        xs, ys = zip(*points)
        left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
        # Pin bases, unlike their outer electrical ends, are on or inside the body.
        if right > left and top > bottom and all(
                left-1 <= x <= right+1 and bottom-1 <= y <= top+1 for x, y in pins):
            candidates.append(((right-left)*(top-bottom), i))
    if not candidates:
        return data
    _, i = max(candidates)
    body = rows[i][4:]
    if b"|ISSOLID=T" in body and b"|AREACOLOR=11599871" in body:
        return data
    if b"|OWNERINDEX=" in body or any(b"|OWNERINDEX=" in r for r in rows[1:i]):
        return data
    body = body.replace(b"|RECORD=6|", b"|RECORD=7|", 1)
    body = re.sub(rb"\|(?:AREACOLOR|ISSOLID|TRANSPARENT)=[^|\0]*", b"", body)
    body = body.rstrip(b"\0") + b"|AREACOLOR=11599871|ISSOLID=T\0"
    # Paint behind pin names, pin-one marks and internal switch contacts.
    rows.pop(i)
    rows.insert(1, struct.pack("<I", len(body)) + body)
    return b"".join(rows)


def fill_symbol(path):
    with olefile.OleFileIO(path) as source:
        keys = [k for k in source.listdir() if len(k) == 2 and k[1] == "Data"]
        if len(keys) != 1:
            return False
        key, = keys
        data = source.openstream(key).read()
        updated = fill_data(data)
        if updated == data:
            return False
        writer = codec.AltiumOleWriter(clsid=bytes(16))
        writer.fromOleFile(source)
        writer.editEntry(key, data=updated)
    writer.write(path)
    with olefile.OleFileIO(path) as result:
        if result.openstream(key).read() != updated:
            raise ValueError(f"SchLib fill verification failed: {path.name}")
    return True
