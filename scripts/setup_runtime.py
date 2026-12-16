"""Install the private Python runtime used by catalog.py, or check an existing one."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen

BASE = Path(os.environ["LOCALAPPDATA"]) / "Codex/ad-intlib-merge"
RUNTIME = BASE / "runtime-2026.6.9"
HERE = Path(__file__).resolve().parent
REV = "da6f072e4c92589f9e803525fb05b81b466c94e8"
FILES = {
    "altium_cp1252_best_fit_data": "7013aec013c9329b4f8e9035a91291f9e85fac6d2f2a977af1779805e4dcc183",
    "altium_intlib": "39bc5e2ded1041c0fa1ce63a3745f23c3a3acbf1ba7de9cc8103bda7eee6a0f7",
    "_intlib_collation": "dc2df126429f6c7164e42a624a82009b5a6f93a00f315d949a22346d65a12fb6",
    "_safe_artifact_name": "917aee32c0f666f1bddb4923e5834844cdcc57281200d7906b6980257a15c45b",
    "altium_text_codec": "464b9f937d4a1fcae6331db87a623f0949d7f8aef42c485239ca8b78c47a4037",
}


def check(directory):
    if not directory.is_dir():
        raise SystemExit(f"尚未安装依赖：{directory}")
    for name, expected in FILES.items():
        target = "edu_intlib" if name == "altium_intlib" else name
        data = (directory / "altium_monkey" / (target + ".py")).read_bytes()
        if hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() != expected:
            raise ValueError(f"模块校验失败：{target}")
    subprocess.run([sys.executable, "-B", "-X", "utf8", "-c",
                    "import sys; sys.path[:0] = sys.argv[1:]; "
                    "import merge, compile_standalone, symbol_fill, repair_3d; "
                    "from catalog import codec; print(codec.__file__)",
                    str(HERE), str(directory)], check=True)
    print("Python 依赖和两个命令入口加载成功。未操作 AD 或器件库。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="仅检查现有依赖")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 11) or sys.maxsize <= 2**32:
        parser.error("请使用 Windows x64 的 Python 3.11")
    if args.check or RUNTIME.exists():
        check(RUNTIME)
        return
    BASE.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="setup-", dir=BASE))
    try:
        subprocess.run([sys.executable, "-X", "utf8", "-m", "pip", "install", "--disable-pip-version-check",
                        "--no-compile", "--target", str(stage), "-r", str(HERE.parent / "requirements.txt")],
                       check=True)
        for name, expected in FILES.items():
            url = f"https://raw.githubusercontent.com/wavenumber-eng/altium_monkey/{REV}/src/py/altium_monkey/{name}.py"
            with urlopen(url, timeout=45) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"上游文件 SHA-256 不匹配：{name}")
            target = "edu_intlib" if name == "altium_intlib" else name
            (stage / "altium_monkey" / (target + ".py")).write_bytes(data)
        check(stage)
        stage.rename(RUNTIME)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print(f"已安装到 {RUNTIME}")


if __name__ == "__main__":
    main()
