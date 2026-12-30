#!/usr/bin/env python3
"""Downloads what QR and Data Matrix need: segno (BSD) and ppf.datamatrix (MIT), in pure Python.

    python3 install_packages.py [FOLDER]

install.sh runs it. The default folder is "vendor", beside this file, where litho_menu.py looks.
Nothing is run from the files, and they are only unpacked if they have the hashes below.
"""
import hashlib
import io
import os
import sys
import urllib.request
import zipfile

PACKAGES = {
    "segno-1.6.6-py3-none-any.whl": (
        "https://files.pythonhosted.org/packages/d6/02/12c73fd423eb9577b97fc1924966b929eff7074ae6b2e15dd3d30cb9e4ae/segno-1.6.6-py3-none-any.whl",
        "28c7d081ed0cf935e0411293a465efd4d500704072cdb039778a2ab8736190c7"),
    "ppf_datamatrix-0.2-py3-none-any.whl": (
        "https://files.pythonhosted.org/packages/85/2a/2545197c1d19c645afa24a8aa144f21b889a0ad70743c35dcd1672393805/ppf_datamatrix-0.2-py3-none-any.whl",
        "819be65eae444b760e178d5761853f78f8e5fca14fec2809b5e3369978fa9244"),
}


def install(folder):
    for name, (url, digest) in PACKAGES.items():
        with urllib.request.urlopen(url, timeout=30) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"{name}: wrong hash")
        with zipfile.ZipFile(io.BytesIO(data)) as wheel:
            wheel.extractall(folder)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
    try:
        install(target)
    except (OSError, ValueError) as error:
        sys.exit(f"Os pacotes de QR e Data Matrix não foram instalados: {error}")
