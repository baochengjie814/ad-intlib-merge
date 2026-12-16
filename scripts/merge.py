"""Incrementally publish one desktop edu_ad library on Windows."""
import argparse
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from datetime import date

from catalog import build, codec, digest, model_status
from repair_3d import REPAIR_ERRORS, repair
from symbol_fill import fill_symbol


def pas_string(path):
    data = str(path).encode("utf-16-le")
    return "".join("#" + str(int.from_bytes(data[i:i+2], "little")) for i in range(0, len(data), 2))


def ad_script(stage, action, folder, paths):
    # A unique project avoids AD reusing a previously loaded .pas from its cache.
    work = Path(tempfile.mkdtemp(prefix=action, dir=stage))
    marker = work / "complete"
    code = []
    for path in paths:
        literal = pas_string(path)
        if action == "normalize":
            code += [f"D := Client.OpenDocument('PCBLIB', {literal});",
                     "if D = nil then exit;", "Client.ShowDocument(D);", "D.Modified := True;",
                     "if not D.DoFileSave('PCB Library File') then exit;", "Client.CloseDocument(D);"]
        else:
            code.append(f"IntegratedLibraryManager.{action}({literal});")
    code += ["L := TStringList.Create;", f"L.SaveToFile({pas_string(marker)});", "L.Free;"]
    (work / "Task.pas").write_text("\n".join(["procedure Main;", "var D : IServerDocument; L : TStringList;",
                                              "begin", *code, "end;"]), encoding="ascii")
    project = work / "Task.PrjScr"
    project.write_text("[Design]\nVersion=1.0\n[Document1]\nDocumentPath=Task.pas\n", encoding="ascii")
    subprocess.Popen([str(folder), f"-RScriptingSystem:RunScript(ProjectName={project}|ProcName=Task.pas>Main)"])
    deadline = time.monotonic() + 60
    while not marker.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError(f"AD 脚本未返回完成标记 {work}")
        time.sleep(.25)


def gather(inbox, archive, known, only):
    names = sorted({p.stem for p in inbox.iterdir() if p.suffix.lower() in {".schlib", ".pcblib"}})
    batches = {}
    for name in names:
        if only and name not in only:
            continue
        pair = [inbox / (name + ext) for ext in (".SchLib", ".PcbLib")]
        if name.casefold() in known or any(not p.is_file() for p in pair):
            print("留在转换文件（已收录或缺少配对库）", name)
            continue
        sidecars = [inbox / (name + ext) for ext in ("_cleaned.step", "_cleaned.json", "_libraries.json")]
        sidecars.append(inbox / "originals" / (name + ".step"))
        batch = {}
        for path in pair + [p for p in sidecars if p.is_file()]:
            rel = path.relative_to(inbox)
            dest = archive / rel
            if not path.resolve().is_relative_to(inbox.resolve()) or not dest.resolve().is_relative_to(archive.resolve()):
                raise ValueError(f"归档路径超出目录 {rel}")
            if dest.exists():
                raise FileExistsError(f"归档中已有 {rel}，请先核对")
            batch[str(rel)] = digest(path)
        batches[name] = batch
    return batches


def record(journal, data):
    tmp = journal.with_suffix(".new")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, journal)


def finish(root, journal, data, exe):
    stage = Path(data["stage"])
    library = root / "合成库/edu_ad.IntLib"
    candidate = stage / "candidate.IntLib"
    current = digest(library)
    if current not in (data["before"], data["after"]):
        raise RuntimeError("正式库已被其他程序更新，已保留事务及源文件")
    inbox = root / "转换文件"
    archive = library.parent / "已合成转化文件"
    for rel, expected in data["files"].items():
        src, dst = inbox / rel, archive / rel
        if not src.exists() and not dst.exists():
            raise FileNotFoundError(rel)
        if dst.exists() and (src.exists() or digest(dst) != expected):
            raise FileExistsError(f"归档冲突 {dst}")
        if src.exists() and digest(src) != expected:
            raise ValueError(f"源文件已变化 {src}")
    if current == data["before"]:
        if digest(candidate) != data["after"]:
            raise ValueError("候选库发生变化")
        ad_script(stage, "UnInstallLibrary", exe, [library])
        try:
            deadline = time.monotonic() + 18
            while True:
                try:
                    if digest(library) != data["before"]:
                        raise RuntimeError("正式库已变化，停止替换")
                    os.replace(candidate, library)
                    break
                except PermissionError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(.4)
        finally:
            ad_script(stage, "InstallLibrary", exe, [library])
    elif not data.get("loaded"):
        ad_script(stage, "InstallLibrary", exe, [library])
    data["loaded"] = True
    record(journal, data)
    for rel in data["files"]:
        src, dst = inbox / rel, archive / rel
        if src.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dst)
    log = library.parent / "合成流程与3D问题记录.md"
    entry = f"{date.today()} 合入 {', '.join(data['names'])}，库内共 {data['count']} 个器件，归档 {len(data['files'])} 个文件。"
    if "repairs" in data:
        entry += "\n" + "\n".join(data["repairs"])
    if log.is_file() and entry not in log.read_text(encoding="utf-8-sig"):
        with log.open("a", encoding="utf-8") as stream:
            stream.write("\n" + entry + "\n")
    journal.unlink()
    print(entry)


def run(root, state, only, exe):
    journal = state / "pending.json"
    if journal.exists():
        finish(root, journal, json.loads(journal.read_text(encoding="utf-8")), exe)
    library = root / "合成库/edu_ad.IntLib"
    inbox = root / "转换文件"
    if not any(inbox.iterdir()):
        print("无待合成器件")
        return
    before = digest(library)
    with codec.AltiumIntLib(library) as old:
        if old.component_parse_error:
            raise ValueError(old.component_parse_error)
        known = {c.name.casefold() for c in old.components}
    batches = gather(inbox, library.parent / "已合成转化文件", known, only)
    if not batches:
        print("无新的完整库对")
        return
    # Same volume as the library for atomic replace. Temporary projects never get installed.
    stage = Path(tempfile.mkdtemp(prefix=".ad-merge-", dir=library.parent))
    try:
        normalize, repairs, names, files = [], [], [], {}
        for name, batch in batches.items():
            for ext in (".SchLib", ".PcbLib"):
                path = stage / (name + ext)
                shutil.copyfile(inbox / path.name, path)
                if digest(path) != batch[path.name]:
                    raise ValueError(f"复制时源文件发生变化 {path.name}")
            if fill_symbol(stage / (name + ".SchLib")):
                print("主体外框已填充浅黄色", name)
            pcb = stage / (name + ".PcbLib")
            embedded, indexed = model_status(pcb)
            if not embedded and name + "_cleaned.step" in batch:
                print("尝试修复缺失的 3D", name)
                try:
                    message = repair(pcb, inbox, lambda path: ad_script(stage, "normalize", exe, [path]))
                    if not all(model_status(pcb)):
                        raise ValueError("AD 重存后模型索引仍不完整")
                except REPAIR_ERRORS as exc:
                    print(f"未合入，源文件保留 {name}，{exc}")
                    continue
                repairs.append(message)
            elif embedded and not indexed:
                normalize.append(pcb)
            names.append(name)
            files.update(batch)
        if not names:
            print("本次没有可安全合入的器件")
            return
        if normalize:
            ad_script(stage, "normalize", exe, normalize)
            for pcb in normalize:
                if not all(model_status(pcb)):
                    raise ValueError(f"AD 重存后模型索引仍不完整 {pcb.name}")
        ready, count = build(library, stage, names)
        if digest(library) != before:
            raise RuntimeError("处理期间正式库已变化")
        data = dict(before=before, after=digest(ready), stage=str(stage), names=names, files=files, count=count)
        if repairs:
            data["repairs"] = repairs
        record(journal, data)
        finish(root, journal, data, exe)
    finally:
        if not journal.exists():
            shutil.rmtree(stage, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.home() / "Desktop/edu_ad")
    parser.add_argument("--only", action="append")
    parser.add_argument("--ad", type=Path, default=Path("D:/AD26/X2.EXE"))
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    key = hashlib.sha256(str(root).casefold().encode()).hexdigest()[:20]
    state = Path(os.environ["LOCALAPPDATA"]) / "Codex/ad-intlib-merge/jobs" / key
    state.mkdir(parents=True, exist_ok=True)
    with (state / "lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        run(root, state, args.only, args.ad)


if __name__ == "__main__":
    main()
