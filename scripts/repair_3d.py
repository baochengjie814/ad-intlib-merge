"""Recover centred, board-facing SMD STEP models in staged copies only."""
import hashlib
import json
import struct
import zlib

import geometer
from altium_monkey.altium_pcblib import AltiumPcbLib

MM = 0.0254 / 10000  # mm per Altium coordinate unit
REPAIR_ERRORS = (ValueError, KeyError, IndexError, FileNotFoundError, struct.error,
                 geometer.GeometerError, zlib.error)


def bottom_faces(step):
    # Pass bytes, as the bundled CAD reader can fail on non-ASCII paths.
    bounds = geometer.model_bounds(step).data
    if bounds["units"] != "mm":
        raise ValueError("STEP 单位未知")
    box = bounds["bounds"]
    z = box["min"][2]
    glb = geometer.step_to_glb(step)
    end = 20 + struct.unpack_from("<I", glb, 12)[0]
    doc = json.loads(glb[20:end])
    node, = doc["nodes"]
    mesh, = doc["meshes"]
    if node["mesh"] != 0 or set(node) - {"name", "mesh"}:
        raise ValueError("含装配变换，不能直接使用模型坐标")

    # This geometer version exports untransformed, Z-up vertices in metres.
    def read(index):
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        fmt = {(5126, "VEC3"): "<3f", (5123, "SCALAR"): "<H",
               (5125, "SCALAR"): "<I"}[acc["componentType"], acc["type"]]
        start = end + 8 + view["byteOffset"] + acc["byteOffset"]
        size = struct.calcsize(fmt)
        if view.get("byteStride", size) != size:
            raise ValueError("不支持交错网格")
        return list(struct.iter_unpack(fmt, glb[start:start + size * acc["count"]]))

    faces = []
    for part in mesh["primitives"]:
        pos = part["attributes"]["POSITION"]
        if abs(doc["accessors"][pos]["min"][2] * 1000 - z) > 0.001:
            continue
        vertices = read(pos)
        indices = read(part["indices"])
        if part["mode"] != 4 or len(indices) % 3:
            raise ValueError("非三角面网格")
        for i in range(0, len(indices), 3):
            tri = [vertices[j] for j, in indices[i:i+3]]
            if all(abs(c * 1000 - z) < 0.001 for _, _, c in tri):
                faces.append([(x * 1000, y * 1000) for x, y, _ in tri])
    if not faces:
        raise ValueError("没有可核对的平面接触区")
    return box, faces


def inside(x, y, tri):
    a, b, c = tri
    signs = [(u-x)*(t-y) - (v-y)*(s-x) for (u,v),(s,t) in ((a,b),(b,c),(c,a))]
    return min(signs) >= 0 and max(signs) > 0 or max(signs) <= 0 and min(signs) < 0


def check_alignment(pads, faces):
    # Require significant contact on every pad and near-full coverage on
    # the large thermal pad. Test all four rotations to reject ambiguity.
    if len(pads) < 3 or any(p.layer != 1 or p.shape != 2 or p.hole_size or
                            p.rotation % 90 for p in pads):
        raise ValueError("仅支持顶层直角矩形贴片焊盘")
    ordered = sorted(pads, key=lambda p: p.width*p.height, reverse=True)
    if ordered[0].width*ordered[0].height < 2*ordered[1].width*ordered[1].height:
        raise ValueError("缺少可辨别方向的大焊盘")

    def matches(angle):
        for i, pad in enumerate(ordered):
            w, h = pad.width, pad.height
            if pad.rotation % 180:
                w, h = h, w
            hits = 0
            for u in range(-4, 5):
                for v in range(-4, 5):
                    x, y = (pad.x + u*w/9)*MM, (pad.y + v*h/9)*MM
                    x, y = ((x,y), (-y,x), (-x,-y), (y,-x))[angle]
                    hits += any(inside(x, y, tri) for tri in faces)
            if hits / 81 < (0.80 if i == 0 else 0.25):
                return False
        return True

    if not matches(0) or any(matches(angle) for angle in (1, 2, 3)):
        raise ValueError("焊盘与底面不吻合或方向不唯一")


def pad_signature(fp):
    return sorted((p.designator, p.x, p.y, p.width, p.height, p.rotation % 360,
                   p.layer, p.shape, p.hole_size) for p in fp.pads)


def repair(pcb, inbox, normalize):
    name = pcb.stem
    step = (inbox / (name + "_cleaned.step")).read_bytes()
    meta = json.loads((inbox / (name + "_cleaned.json")).read_bytes())
    report = json.loads((inbox / (name + "_libraries.json")).read_bytes())
    if (any(m["lcsc"] + "_" + m["model"] != name for m in (meta, report))
            or hashlib.sha256(step).hexdigest() != meta["output_sha256"]
            or hashlib.sha256(pcb.read_bytes()).hexdigest() != report["validation"]["pcblib"]["sha256"]):
        raise ValueError("型号或文件校验值不匹配")
    lib = AltiumPcbLib.from_file(pcb)
    fp, = lib.footprints
    if fp.name != name or fp.component_bodies or lib.models_3d:
        raise ValueError("封装名称不符或已有模型关联")
    pads = pad_signature(fp)
    box, faces = bottom_faces(step)
    check_alignment(fp.pads, faces)
    left, bottom, z = box["min"]
    right, top, highest = box["max"]
    height = highest - z
    # Use the default authoring profile for converted libraries with legacy headers.
    lib.filepath = None
    model = lib.add_embedded_model(name=name + ".step", model_data=step, z_offset_mils=-z/0.0254)
    lib._authoring_builder.add_component_body_rectangle(
        fp, left_mil=left/0.0254, bottom_mil=bottom/0.0254, right_mil=right/0.0254,
        top_mil=top/0.0254, overall_height_mil=height/0.0254, standoff_height_mil=0,
        model=model, model_3d_dz_mil=-z/0.0254)
    lib.save(pcb)
    normalize(pcb)
    result = AltiumPcbLib.from_file(pcb)
    final, = result.footprints
    body, = final.component_bodies
    (entry, compressed), = result.get_embedded_model_entries()
    if (final.name != name or pad_signature(final) != pads or not body.model_is_embedded
            or not entry.is_embedded or body.model_id != entry.id or zlib.decompress(compressed) != step
            or any((body.model_2d_x, body.model_2d_y, body.model_2d_rotation,
                    body.model_3d_rotx, body.model_3d_roty, body.model_3d_rotz))
            or abs(body.model_3d_dz*MM + z) > MM or abs(entry.z_offset*MM + z) > MM
            or abs(body.overall_height*MM - height) > MM):
        raise ValueError("AD 重存后的焊盘、模型或定位校验失败")
    return f"{name} 自动修复 3D，Z 补偿 {-z:+.4f} mm，高度 {height:.4f} mm"
