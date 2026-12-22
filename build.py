#!/usr/bin/env python3
"""Download the CANN toolkit and build the merged JSON and offline device browser."""

import argparse
import configparser
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
REPOSITORY = "https://ascend.devcloud.huaweicloud.com/cann/debian/software"
DEFAULT_VERSION = "9.3.0-beta.2"
TARGET = "linux-aarch64"
CONFIG_PATH = PurePosixPath("aarch64-linux/data/platform_config")


def drain(stream):
    while stream.read(1024 * 1024):
        pass


@contextmanager
def makeself_tar(stream):
    """Read the gzip payload of the vendor's Makeself format as data."""
    header_end = None
    for line_number in range(1, 4097):
        line = stream.readline(16384)
        if not line.endswith(b"\n"):
            raise ValueError("Unexpected Makeself header")
        match = re.fullmatch(rb'skip="([0-9]+)"\n', line)
        if match:
            header_end = int(match[1])
        if line_number == header_end:
            break
    else:
        raise ValueError("Makeself payload offset was not found")

    with gzip.GzipFile(fileobj=stream) as payload:
        with tarfile.open(fileobj=payload, mode="r|") as archive:
            yield archive
        drain(payload)


def read_config(stream, path):
    config = configparser.ConfigParser(
        interpolation=None, delimiters=("=",), default_section="",
        empty_lines_in_values=False,
    )
    config.optionxform = str
    config.read_string(stream.read().decode("utf-8-sig"), source=str(path))
    fields = {section: dict(config[section]) for section in config.sections()}
    name = fields.get("version", {}).get("SoC_version")
    if name != path.stem:
        raise ValueError(f"{path}: SoC_version does not match the filename")
    return {"id": name, "file": str(path), "sections": fields}


def read_runtime(stream):
    devices = {}
    with makeself_tar(stream) as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.parent != CONFIG_PATH or path.suffix != ".ini":
                continue
            if not member.isfile() or path.stem in devices:
                raise ValueError(f"Unexpected or duplicate platform config: {path}")
            with archive.extractfile(member) as config:
                devices[path.stem] = read_config(config, path)
    if not devices:
        raise ValueError(f"No platform INIs found at {CONFIG_PATH}")
    return [devices[name] for name in sorted(devices)]


def read_toolkit(stream, runtime_name):
    devices = None
    with makeself_tar(stream) as archive:
        for member in archive:
            if PurePosixPath(member.name) != PurePosixPath("run_package") / runtime_name:
                continue
            if not member.isfile() or devices is not None:
                raise ValueError(f"Unexpected or duplicate archive: {runtime_name}")
            with archive.extractfile(member) as runtime:
                devices = read_runtime(runtime)
    if devices is None:
        raise ValueError(f"Toolkit is missing run_package/{runtime_name}")
    return devices


def extract(package, toolkit_name, runtime_name):
    devices = None
    command = ["dpkg-deb", "--fsys-tarfile", str(package)]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        try:
            with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
                for member in archive:
                    if PurePosixPath(member.name) != PurePosixPath("usr/local/Ascend") / toolkit_name:
                        continue
                    if not member.isfile() or devices is not None:
                        raise ValueError(f"Unexpected or duplicate archive: {toolkit_name}")
                    with archive.extractfile(member) as toolkit:
                        devices = read_toolkit(toolkit, runtime_name)
            drain(process.stdout)
        except BaseException:
            process.kill()
            raise
        if process.wait():
            raise RuntimeError("dpkg-deb failed to read the toolkit package")
    if devices is None:
        raise ValueError(f"Debian package is missing usr/local/Ascend/{toolkit_name}")
    return devices


def write_site(dataset, json_name):
    template = (ROOT / "site.html.in").read_text(encoding="utf-8")
    payload = json.dumps(dataset, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    html = template.replace("__EMBEDDED_DATASET__", payload).replace("__DATASET_FILENAME__", json_name)
    (ROOT / "index.html").write_text(html, encoding="utf-8")


def build(version):
    filename = f"Ascend-cann-toolkit_{version}_{TARGET}"
    runtime_name = f"cann-npu-runtime_{version}_{TARGET}.run"
    index_url = f"{REPOSITORY}/{version}/aarch64/"
    package_url = f"{index_url}{filename}.deb"
    with tempfile.TemporaryDirectory(prefix="ascend-info-", dir="/tmp") as directory:
        package = Path(directory) / f"{filename}.deb"
        print(f"Downloading {package_url}", flush=True)
        subprocess.run([
            "curl", "--fail", "--location", "--silent", "--show-error", "--retry", "2",
            "--connect-timeout", "30", "--output", str(package), package_url,
        ], check=True)
        print("Reading toolkit and runtime archives", flush=True)
        devices = extract(package, f"{filename}.run", runtime_name)
        with package.open("rb") as source:
            package_sha256 = hashlib.file_digest(source, "sha256").hexdigest()

    extracted_at = datetime.now(timezone.utc)
    json_name = f"platform-config_{extracted_at.date()}_cann-{version}_{TARGET}.json"
    dataset = {
        "source": {
            "cann_version": version,
            "package_target": TARGET,
            "package_url": package_url,
            "index_url": index_url,
            "package_sha256": package_sha256,
            "runtime_archive": runtime_name,
            "config_path": str(CONFIG_PATH),
            "extracted_at_utc": extracted_at.isoformat(timespec="seconds"),
            "build_host": f"{platform.system()} {platform.machine()}",
        },
        "devices": devices,
    }
    (ROOT / json_name).write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_site(dataset, json_name)
    print(f"Wrote {json_name} and index.html with {len(devices)} device configurations")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=DEFAULT_VERSION, help="CANN package version")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9][0-9A-Za-z.-]*", args.version):
        parser.error("invalid version")
    try:
        build(args.version)
    except (OSError, ValueError, RuntimeError, configparser.Error, tarfile.TarError,
            subprocess.CalledProcessError) as error:
        parser.exit(1, f"ascend-info: {error}\n")


if __name__ == "__main__":
    main()
