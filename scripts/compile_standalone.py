"""Compile a self-contained Altium library package to a standalone IntLib."""
import argparse
import configparser
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from catalog import codec, digest
from merge import pas_string


def stage_package(package, stage):
    raw = package.read_bytes()
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    try:
        contents = raw.decode(encoding)
    except UnicodeDecodeError:
        contents = raw.decode("mbcs")
    config = configparser.ConfigParser(interpolation=None, strict=False)
    config.read_file(io.StringIO(contents))
    files = {"schlib": [], "pcblib": []}
    for section in config.sections():
        if not (section.startswith("Document") and section[8:].isdigit()):
            continue
        path = Path(config[section]["DocumentPath"])
        if (path.anchor or ".." in path.parts or path.suffix[1:].lower() not in files):
            raise ValueError(f"独立打包入口需要项目内的相对 SchLib/PcbLib 路径，发现 {path}")
        copy = stage / path
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(package.parent / path, copy)
        files[path.suffix[1:].lower()].append(copy)
    if not files["schlib"]:
        raise ValueError("LibPkg 中没有 SchLib")
    (stage / package.name).write_bytes(raw)
    return files


def native_compile(stage, package, candidate, exe):
    project = stage / "Compile.PrjScr"
    marker = stage / "compiled"
    project.write_text("[Design]\nVersion=1.0\n[Document1]\nDocumentPath=Compile.pas\n", encoding="ascii")
    (stage / "Compile.pas").write_text(f"""procedure Main;
var Project : IProject; Log : TStringList;
begin
  Project := GetWorkspace.DM_OpenProject({pas_string(package)}, True);
  if Project = nil then Exit;
  Project.DM_Compile;
  IntegratedLibraryManager.CreateIntegratedLibrary(Project, {pas_string(candidate)}, False);
  Log := TStringList.Create;
  try
    Log.SaveToFile({pas_string(marker)});
  finally
    Log.Free;
  end;
end;
""", encoding="ascii")
    subprocess.Popen(
        [str(exe), f"-RScriptingSystem:RunScript(ProjectName={project}|ProcName=Compile.pas>Main)"],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    deadline = time.monotonic() + 60
    while not marker.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Altium 编译未返回，检查 AD 消息。临时工程在 {stage}")
        time.sleep(.25)


def verify(candidate, sources):
    snapshots = [
        tuple(codec._capture_source(path, kind=kind, index=index)
              for index, path in enumerate(sources[kind.lower()]))
        for kind in ("SchLib", "PCBLib")
    ]
    facts = codec._inspect_prepared_sources(*snapshots)
    with codec.AltiumIntLib(candidate) as library:
        actual = {
            part.name: (part.description, {model.name for model in part.models
                                           if model.model_type == "PCBLIB" and model.virtual_path})
            for part in library.components
        }
        expected = {part.name: (part.description, {model.name for model in part.models})
                    for part in facts.components}
        if not expected or library.component_parse_error or actual != expected:
            raise ValueError(f"成品器件索引或封装关联与源库不符，检查 {candidate}")
        embedded = {library.read_stream(entry.stream_path) for entry in library.get_source_entries()}
        required = {source.data for source in snapshots[0]}
        required.update(model.source.data for part in facts.components for model in part.models)
        if not required.issubset(embedded):
            raise ValueError(f"成品源库数据与工作副本不符，检查 {candidate}")
        comments = {}
        for record in codec._read_parameter_records(library.read_stream("Parameters   .bin")):
            fields = dict(field.split("=", 1) for field in record.split("|") if "=" in field)
            if "Library Reference" in fields:
                comments[fields["Library Reference"]] = fields.get("Comment")
    return facts.components, comments


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--exe", type=Path, default=Path(r"D:\AD26\X2.EXE"))
    args = parser.parse_args()
    package, output = args.package.resolve(), args.output.resolve()
    if package.suffix.lower() != ".libpkg" or output.suffix.lower() != ".intlib":
        parser.error("输入请用 .LibPkg，输出请用 .IntLib")
    before = digest(output) if output.exists() else None
    if before is not None and not args.replace:
        parser.error("输出已存在。已获替换授权时使用 --replace")
    stage = Path(tempfile.mkdtemp(prefix="Altium-standalone-"))
    sources = stage_package(package, stage)
    candidate = stage / "candidate.IntLib"
    native_compile(stage, stage / package.name, candidate, args.exe)
    parts, comments = verify(candidate, sources)
    pending = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix="~intlib-", delete=False) as handle:
            pending = Path(handle.name)
            with candidate.open("rb") as source:
                shutil.copyfileobj(source, handle)
        if before is None:
            pending.rename(output)  # Windows rename refuses to overwrite a newly created file.
        else:
            if digest(output) != before:
                raise ValueError(f"编译期间目标库已发生变化，候选库在 {candidate}")
            os.replace(pending, output)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
    print(f"{output} | {len(parts)} 个器件")
    for part in parts:
        footprint = ", ".join(model.name for model in part.models)
        print(f"{part.name} | Comment={comments.get(part.name)!r} | Description={part.description!r} | Footprint={footprint}")


if __name__ == "__main__":
    main()
