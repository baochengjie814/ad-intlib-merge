from pathlib import Path
import hashlib
import os
import struct
import sys

RUNTIME = Path(os.environ["LOCALAPPDATA"]) / "Codex/ad-intlib-merge/runtime-2026.6.9"
sys.path.insert(0, str(RUNTIME))
from altium_monkey import edu_intlib as codec
from altium_monkey.altium_ole import AltiumOleFile

# Local AD 26 writes ANSI parameter records using the Chinese Windows code page.
codec._encode_ansi_exact = lambda text, label: text.encode("gbk")


def parameter_pairs(symbol):
    return tuple((p.name, p.text) for p in symbol.parameters
                 if not (p.name == "Comment" and p.text == symbol.name))


codec._component_parameter_pairs = parameter_pairs


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def model_status(path):
    with AltiumOleFile(str(path)) as lib:
        embedded = lib.exists("Library/Models/0")
        return embedded, lib.exists("Library/ModelsNoEmbed/Data")


def parameter_records(data):
    cursor = codec._BinaryCursor(data)
    while cursor.position < len(data):
        size = cursor.read_u32()
        yield struct.pack("<I", size) + cursor._read_bytes(size)


def build(formal, stage, names):
    with codec.AltiumIntLib(formal) as library:
        stream_names = library.stream_paths
        streams = {k: library.read_stream(k, decompress=False) for k in stream_names}
        raw = library.read_stream("LibCrossRef.Txt")
        cursor = codec._BinaryCursor(raw)
        count = cursor.read_u32()
        params = list(parameter_records(library.read_stream("Parameters   .bin")))
        if len(params) != 3 * count:
            raise ValueError("现有库参数表超出单符号、单封装格式")
        rows, footprints = {}, {}
        for i in range(count):
            start = cursor.position
            part = library._parse_component(cursor)
            if len(part.models) != 1 or part.models[0].name != part.name or part.name in rows:
                raise ValueError(f"现有器件索引不符合本库格式 {part.name}")
            rows[part.name] = (raw[start:cursor.position], params[2*i] + params[2*i+1])
            footprints[part.name] = params[2*count+i]
        if cursor.position != len(raw):
            raise ValueError("现有库索引包含未识别数据")

    for i, name in enumerate(names, count):
        if name.casefold() in {n.casefold() for n in rows}:
            raise ValueError(f"已收录同名器件 {name}，源文件保留待处理")
        sch = codec._capture_source(stage / (name + ".SchLib"), kind="SchLib", index=i)
        pcb = codec._capture_source(stage / (name + ".PcbLib"), kind="PCBLib", index=i)
        facts = codec._inspect_prepared_sources((sch,), (pcb,))
        component, = facts.components
        footprint, = facts.footprints
        if not (component.name == component.current_model == footprint.name == name):
            raise ValueError(f"封装关联与物料名不匹配 {name}")
        fields = dict(component.parameters)
        fields.update({"Comment": fields.get("Comment", name), "Component Kind": component.component_kind,
                       "Component Type": component.component_type, "Description": component.description,
                       "Designator": name, "Footprint": name, "Library Reference": name,
                       "Pin Count": str(component.pin_count)})
        fp_record = codec._footprint_parameter_record(footprint)
        row = codec._parameter_record(sorted(fields.items(), key=lambda item: item[0].lower()))
        rows[name] = (codec._build_crossref(facts)[4:], row + fp_record)
        footprints[name] = fp_record
        for source in (sch, pcb):
            if source.stream_path in streams:
                raise ValueError(f"内部编号冲突 {source.stream_path}")
            streams[source.stream_path] = codec._compress_intlib_stream(source.data)

    order = sorted(rows, key=codec.intlib_name_sort_key)
    streams["LibCrossRef.Txt"] = codec._compress_intlib_stream(
        struct.pack("<I", len(rows)) + b"".join(rows[n][0] for n in order))
    streams["Parameters   .bin"] = codec._compress_intlib_stream(
        b"".join(rows[n][1] for n in order) + b"".join(footprints[n] for n in order))
    writer = codec.AltiumOleWriter(clsid=bytes(16))
    for path, data in streams.items():
        writer.add_stream(path, data)
    ready = stage / "candidate.IntLib"
    writer.write(ready)
    with codec.AltiumIntLib(ready) as result:
        if [c.name for c in result.components] != order:
            raise ValueError("成品的器件索引与预期不符")
        for i, name in enumerate(names, count):
            if result.read_stream(f"PCBLib/{i}.pcblib") != (stage / (name + ".PcbLib")).read_bytes():
                raise ValueError(f"成品封装与已验证副本不一致 {name}")
    return ready, len(order)
