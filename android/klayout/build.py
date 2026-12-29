#!/usr/bin/env python3
"""Builds the "klayout" wheels for Android (only what the app needs; see CMakeLists.txt).

    ANDROID_HOME=/path/to/sdk python3 build.py [--abi arm64-v8a] [--work DIR] [--out DIR]

Needs cmake, ninja, patch and the NDK in $ANDROID_HOME/ndk. The sources are downloaded and
checked against the hashes below. Building one ABI takes several minutes.
"""
import argparse
import base64
import hashlib
import os
import pathlib
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
KLAYOUT = "0.30.14"
EXPAT = "2.11.0"
PYTHON = "3.13.16-0"  # Chaquopy's build of Python: must be the version used by the app
MIN_API = 26

SOURCES = {
    f"klayout-{KLAYOUT}.tar.gz": (
        f"https://files.pythonhosted.org/packages/source/k/klayout/klayout-{KLAYOUT}.tar.gz",
        "b081efe837dd0533f66bf37545405890b8562bede83ef70ddd968f282910cddd"),
    f"expat-{EXPAT}.tar.gz": (
        f"https://github.com/libexpat/libexpat/releases/download/R_{EXPAT.replace('.', '_')}/expat-{EXPAT}.tar.gz",
        "b3e3fcbb629e4d357a9cc0af5b146b85959bcf1cefe87e529d2c0a9234be737f"),
}
# Bar codes, in pure Python: ready to use in the app
PURE = {
    "segno-1.6.6-py3-none-any.whl": (
        "https://files.pythonhosted.org/packages/d6/02/12c73fd423eb9577b97fc1924966b929eff7074ae6b2e15dd3d30cb9e4ae/segno-1.6.6-py3-none-any.whl",
        "28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7"),
    "ppf_datamatrix-0.2-py3-none-any.whl": (
        "https://files.pythonhosted.org/packages/85/2a/2545197c1d19c645afa24a8aa144f21b889a0ad70743c35dcd1672393805/ppf_datamatrix-0.2-py3-none-any.whl",
        "819be65eae444b760e178d5761853f78f8e5fca14fec2809b5e3369978fa9244"),
}
ABIS = {  # ABI: (Python platform, hash of Chaquopy's Python)
    "arm64-v8a": ("aarch64-linux-android", "fae8cfd4d3910b6f978b22279fe820c0c6ba49d0ea20f7b106aa6130f1c8f355"),
    "x86_64": ("x86_64-linux-android", "77a6a3325aff0a171c36c11c8c3b2204a53783a3d42c29cff10a5ddecee5bfb6"),
}


def download(url, digest, path):
    if not path.exists():
        print("Downloading", url)
        with urllib.request.urlopen(url) as response:
            data = response.read()
        path.write_bytes(data)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != digest:
        raise SystemExit(f"{path}: wrong hash {actual}")


def prepare(work):
    """Downloads, unpacks and patches the sources."""
    for name, (url, digest) in SOURCES.items():
        folder = work / name.removesuffix(".tar.gz")
        download(url, digest, work / name)
        if folder.exists():
            continue
        with tarfile.open(work / name) as tar:
            tar.extractall(work, filter="data")
        if name.startswith("klayout"):
            subprocess.run(["patch", "-p1", "-i", HERE / "android.patch"], cwd=folder, check=True)


def find_ndk():
    ndks = sorted((pathlib.Path(os.environ["ANDROID_HOME"]) / "ndk").iterdir(),
                  key=lambda p: [int(n) for n in p.name.split(".")])
    return ndks[-1]


def build(abi, work, out):
    platform, digest = ABIS[abi]
    name = f"target-{PYTHON}-{abi}.zip"
    download(f"https://repo1.maven.org/maven2/com/chaquo/python/target/{PYTHON}/{name}", digest, work / name)
    python = work / f"python-{abi}"
    if not python.exists():
        with zipfile.ZipFile(work / name) as z:
            z.extractall(python)

    version = PYTHON.rsplit(".", 1)[0]
    ndk = find_ndk()
    folder = work / f"build-{abi}"
    subprocess.run([
        "cmake", "-G", "Ninja", "-S", HERE, "-B", folder,
        f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake",
        f"-DANDROID_ABI={abi}", f"-DANDROID_PLATFORM=android-{MIN_API}",
        "-DANDROID_STL=c++_static", "-DCMAKE_BUILD_TYPE=Release",
        f"-DKLAYOUT_SRC={work}/klayout-{KLAYOUT}", f"-DEXPAT_SRC={work}/expat-{EXPAT}",
        f"-DKLAYOUT_VERSION={KLAYOUT}",
        f"-DPYTHON_INCLUDE={python}/include/python{version}",
        f"-DPYTHON_LIB={python}/jniLibs/{abi}/libpython{version}.so",
    ], check=True)
    subprocess.run(["cmake", "--build", folder], check=True)
    library = folder / "tlcore.stripped.so"
    strip = next(ndk.glob("toolchains/llvm/prebuilt/*/bin/llvm-strip"))
    subprocess.run([strip, "--strip-unneeded", "-o", library, folder / "tlcore.so"], check=True)
    return make_wheel(abi, platform, version, library, work, out)


def make_wheel(abi, platform, version, library, work, out):
    source = work / f"klayout-{KLAYOUT}"
    modules = source / "src/pymod/distutils_src/klayout"
    files = {
        "klayout/__init__.py": HERE / "package/klayout_init.py",
        "pya/__init__.py": HERE / "package/pya/__init__.py",
        "klayout/db/pcell_declaration_helper.py": modules / "db/pcell_declaration_helper.py",
        f"klayout/tlcore.cpython-{version.replace('.', '')}-{platform}.so": library,
        f"klayout-{KLAYOUT}.dist-info/licenses/LICENSE": source / "LICENSE",
    }
    for module in ("tl", "db", "lib", "rdb", "lay"):
        files[f"klayout/{module}/__init__.py"] = modules / module / "__init__.py"
    content = {name: path.read_bytes() for name, path in files.items()}

    info = f"klayout-{KLAYOUT}.dist-info"
    tag = f"cp{version.replace('.', '')}"
    wheel_tag = f"{tag}-{tag}-android_{MIN_API}_{abi.replace('-', '_')}"
    content[f"{info}/METADATA"] = (
        f"Metadata-Version: 2.1\nName: klayout\nVersion: {KLAYOUT}\n"
        "Summary: KLayout database engine for Android (unofficial, reduced build)\n"
        "License: GPL-3.0-or-later\n").encode()
    content[f"{info}/WHEEL"] = (
        f"Wheel-Version: 1.0\nGenerator: build.py\nRoot-Is-Purelib: false\nTag: {wheel_tag}\n").encode()
    record = "".join(
        f"{name},sha256={base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()},{len(data)}\n"
        for name, data in content.items())
    content[f"{info}/RECORD"] = f"{record}{info}/RECORD,,\n".encode()

    out.mkdir(parents=True, exist_ok=True)
    wheel = out / f"klayout-{KLAYOUT}-{wheel_tag}.whl"
    with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in content.items():
            z.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    print(f"{wheel} ({wheel.stat().st_size / 1e6:.1f} MB)")
    return wheel


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--abi", action="append", choices=ABIS, help="default: all")
    parser.add_argument("--work", type=pathlib.Path, default=HERE / "work")
    parser.add_argument("--out", type=pathlib.Path, default=HERE / "wheels")
    parser.add_argument("--pure", action="store_true", help="only download the packages in pure Python, in seconds")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in PURE.items():
        download(url, digest, args.out / name)
    if args.pure:
        return
    for tool in ("cmake", "ninja", "patch"):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} not found")
    work, out = args.work.resolve(), args.out.resolve()
    work.mkdir(parents=True, exist_ok=True)
    prepare(work)
    for abi in args.abi or ABIS:
        build(abi, work, out)


if __name__ == "__main__":
    main()
