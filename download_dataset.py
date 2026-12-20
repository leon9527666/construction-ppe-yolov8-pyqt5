"""Download and validate the Roboflow Safety dataset for YOLO training."""

import argparse
import getpass
import json
import math
import os
import re
import shutil
import ssl
import stat
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path, PurePosixPath
from threading import Event, Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import BadZipFile, ZipFile

import yaml


API_PROJECT = "https://api.roboflow.com/sajan-suthar-wmpic/safety-ybv83"
DEFAULT_DESTINATION = Path(__file__).resolve().parent / "Dataset"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
EXPECTED_CLASSES = ("helmet", "nohelmet", "novest", "vest")
DATA_PATHS = {"train": "train/images", "val": "valid/images", "test": "test/images"}
DOWNLOAD_ATTEMPTS = 4
RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
NETWORK_ERRORS = (URLError, TimeoutError, ConnectionError, HTTPException, ssl.SSLError)
MAX_CONNECTIONS = 64
TRANSFER_BLOCK_SIZE = 1024 * 1024
RANGE_PROBE_ATTEMPTS = 3
RANGE_PROBE_TIMEOUT = 15
GOOGLE_STORAGE_HOST = "storage.googleapis.com"
GOOGLE_STORAGE_ALTERNATE = "content-storage.googleapis.com"


class HttpsRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("下载重定向地址必须使用 HTTPS。")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _GoogleStorageRedirect(Exception):
    def __init__(self, url: str):
        super().__init__()
        self.url = url


class _ResolveGoogleStorageRedirect(HttpsRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        request = super().redirect_request(req, fp, code, msg, headers, newurl)
        if request is not None and _is_google_storage(request.full_url):
            fp.close()
            raise _GoogleStorageRedirect(request.full_url)
        return request


class _RangeUnavailable(Exception):
    pass


@dataclass(frozen=True)
class DownloadRoute:
    url: str
    host: str | None = None

    def request(self, byte_range: str | None = None) -> Request:
        headers = {"Accept-Encoding": "identity"}
        if byte_range:
            headers["Range"] = byte_range
        request = Request(self.url, headers=headers)
        if self.host:
            request.add_unredirected_header("Host", self.host)
        return request


def _is_google_storage(url: str) -> bool:
    parsed = urlsplit(url)
    return parsed.scheme == "https" and parsed.netloc.lower() == GOOGLE_STORAGE_HOST


def get_export_link(api_key: str, version: int) -> str:
    request = Request(f"{API_PROJECT}/{version}/yolov8", headers={"Accept": "application/json"})
    request.add_unredirected_header("Authorization", f"Bearer {api_key}")
    opener = build_opener(HttpsRedirectHandler())
    deadline = time.monotonic() + 900
    connection_failures = 0
    while time.monotonic() < deadline:
        try:
            with opener.open(request, timeout=30) as response:
                payload = json.load(response)
        except HTTPError as error:
            if error.code in RETRYABLE_STATUS_CODES:
                print(f"Roboflow 暂时无法返回导出状态（HTTP {error.code}），正在重试。", flush=True)
                time.sleep(5)
                continue
            messages = {
                401: "Roboflow 未接受 API Key，请确认使用的是有效的私有 API Key。",
                403: "当前 API Key 没有权限导出该数据集。",
                404: f"Roboflow 找不到 Safety 第 {version} 版。",
            }
            raise ValueError(messages.get(error.code, f"Roboflow 导出请求失败（HTTP {error.code}）。")) from error
        except NETWORK_ERRORS:
            connection_failures += 1
            if connection_failures == DOWNLOAD_ATTEMPTS:
                raise ValueError("Roboflow API 连接多次中断，请检查服务器网络后重试。") from None
            print("Roboflow API 连接中断，正在重试。", flush=True)
            time.sleep(5)
            continue
        except (UnicodeError, json.JSONDecodeError):
            raise ValueError("Roboflow 没有返回有效的导出状态。") from None

        connection_failures = 0
        if not isinstance(payload, dict):
            raise ValueError("Roboflow 返回了无法识别的导出状态。")
        if payload.get("ready") is False:
            progress = payload.get("progress")
            status = f"，进度 {progress:.0%}" if isinstance(progress, (int, float)) and 0 <= progress <= 1 else ""
            print(f"Roboflow 正在导出 YOLOv8 格式{status}。", flush=True)
            time.sleep(5)
            continue
        export = payload.get("export")
        if isinstance(export, dict):
            link = export.get("link")
            if isinstance(link, str):
                url = urlsplit(link)
                if url.scheme == "https" and url.hostname and not url.username and not url.password:
                    print("导出已就绪，开始下载。", flush=True)
                    return link
        raise ValueError("Roboflow 没有返回可用的 HTTPS 下载链接。")
    raise ValueError("等待 Roboflow 导出超时，请稍后重试。")


def download_archive(
    link: str,
    archive_path: Path,
    *,
    connections: int = 1,
    require_parallel: bool = False,
    storage_host: str = "auto",
) -> None:
    opener = build_opener(HttpsRedirectHandler())
    route = DownloadRoute(link)
    if connections > 1 or storage_host == "alternate":
        try:
            route, total = _probe_range_download(link, storage_host)
        except _RangeUnavailable as error:
            if require_parallel or storage_host == "alternate":
                raise ValueError(f"无法建立分段下载。{error}") from None
            print(f"无法建立分段下载（{error}），改用单连接。", flush=True)
        else:
            if connections > 1:
                _download_archive_parallel(route, archive_path, total, connections)
                return

    for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
        try:
            _download_archive_once(opener, route, archive_path)
            return
        except HTTPError as error:
            if error.code not in RETRYABLE_STATUS_CODES or attempt == DOWNLOAD_ATTEMPTS:
                raise ValueError(f"数据集压缩包下载失败（HTTP {error.code}）。") from error
        except NETWORK_ERRORS:
            if attempt == DOWNLOAD_ATTEMPTS:
                raise ValueError("数据集压缩包传输中断，请检查服务器网络后重试。") from None
        print(f"下载连接中断，准备第 {attempt + 1} 次尝试。", flush=True)
        time.sleep(min(2 ** attempt, 10))


def _content_range(headers) -> tuple[int, int, int]:
    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", headers.get("Content-Range", ""))
    if match is None:
        raise ValueError("服务器返回的断点续传范围有误。")
    start, end, total = map(int, match.groups())
    if not start <= end < total:
        raise ValueError("服务器返回的断点续传范围有误。")
    return start, end, total


def _probe_range_download(link: str, storage_host: str) -> tuple[DownloadRoute, int]:
    if not _is_google_storage(link):
        try:
            entrance = build_opener(_ResolveGoogleStorageRedirect())
            resolved = _probe_range_with_retries(entrance, DownloadRoute(link), "下载入口")
        except _GoogleStorageRedirect as redirect:
            link = redirect.url
        else:
            if storage_host == "alternate":
                raise _RangeUnavailable("下载地址未指向可切换的 Google Storage 端点。")
            return resolved

    opener = build_opener(HttpsRedirectHandler())
    if storage_host in ("auto", "original"):
        try:
            result = _probe_range_with_retries(opener, DownloadRoute(link), "Google Storage 原始端点")
        except _RangeUnavailable as error:
            if storage_host == "original":
                raise
            print(f"Google Storage 原始端点不可用（{error}），正在尝试备用端点。", flush=True)
        else:
            print("使用 Google Storage 原始端点。", flush=True)
            return result

    original = urlsplit(link)
    alternate = urlunsplit((original.scheme, GOOGLE_STORAGE_ALTERNATE, original.path, original.query, original.fragment))
    result = _probe_range_with_retries(
        opener, DownloadRoute(alternate, GOOGLE_STORAGE_HOST), "Google Storage 备用端点"
    )
    print("使用 Google Storage 备用端点。", flush=True)
    return result


def _probe_range_with_retries(opener, route: DownloadRoute, label: str) -> tuple[DownloadRoute, int]:
    for attempt in range(1, RANGE_PROBE_ATTEMPTS + 1):
        try:
            with opener.open(route.request("bytes=0-0"), timeout=RANGE_PROBE_TIMEOUT) as response:
                if response.status != 206:
                    raise _RangeUnavailable(f"{label}返回 HTTP {response.status}，需要 HTTP 206。")
                start, end, total = _content_range(response.headers)
                resolved_url = response.geturl()
                if start != 0 or end != 0 or len(response.read(2)) != 1 or urlsplit(resolved_url).scheme != "https":
                    raise ValueError("服务器未返回有效的分段探测响应。")
                original_host = route.host if resolved_url == route.url else None
                return DownloadRoute(resolved_url, original_host), total
        except HTTPError as error:
            reason = f"HTTP {error.code}"
            if error.code not in RETRYABLE_STATUS_CODES:
                raise _RangeUnavailable(f"{label}探测失败（{reason}）。") from None
        except NETWORK_ERRORS as error:
            reason = f"网络错误 {type(error).__name__}"
        except ValueError:
            reason = "分段响应无效"
        if attempt < RANGE_PROBE_ATTEMPTS:
            print(f"{label}第 {attempt} 次分段探测失败（{reason}），正在重试。", flush=True)
            time.sleep(attempt)
    raise _RangeUnavailable(f"{label}连续 {RANGE_PROBE_ATTEMPTS} 次探测失败（{reason}）。")


def _download_archive_parallel(route: DownloadRoute, archive_path: Path, total: int, connections: int) -> None:
    connections = min(connections, total)
    stopped = Event()
    progress_lock = Lock()
    received = 0
    next_update = time.monotonic() + 5

    def update_progress(size: int) -> None:
        nonlocal received, next_update
        with progress_lock:
            received += size
            now = time.monotonic()
            if now >= next_update or received == total:
                print(f"已下载 {received / 2**20:.1f} / {total / 2**20:.1f} MiB（{received / total:.0%}）", flush=True)
                next_update = now + 5

    print(f"开始使用 {connections} 个连接下载，共 {total / 2**20:.1f} MiB。", flush=True)
    with tempfile.TemporaryDirectory(prefix="parts-", dir=archive_path.parent) as directory:
        parts = [Path(directory) / f"{index}.part" for index in range(connections)]
        with ThreadPoolExecutor(max_workers=connections) as pool:
            downloads = [
                pool.submit(
                    _download_archive_part, route, part, index * total // connections,
                    (index + 1) * total // connections - 1, total, stopped, update_progress,
                )
                for index, part in enumerate(parts)
            ]
            try:
                for completed in as_completed(downloads):
                    completed.result()
            finally:
                stopped.set()

        if received != total:
            raise ValueError("并行下载后的压缩包长度不符。")
        with archive_path.open("wb") as archive:
            for part in parts:
                with part.open("rb") as section:
                    shutil.copyfileobj(section, archive, length=TRANSFER_BLOCK_SIZE)
    print(f"下载完成，共 {total / 2**20:.1f} MiB。", flush=True)


def _download_archive_part(route, part, start, end, total, stopped, update_progress) -> None:
    opener = build_opener(HttpsRedirectHandler())
    for attempt in range(DOWNLOAD_ATTEMPTS):
        if stopped.is_set():
            return
        offset = start + (part.stat().st_size if part.exists() else 0)
        if offset == end + 1:
            return
        request = route.request(f"bytes={offset}-{end}")
        try:
            with opener.open(request, timeout=90) as response:
                if response.status != 206 or _content_range(response.headers) != (offset, end, total):
                    raise ValueError("服务器返回的并行下载范围与请求不一致。")
                expected = end - offset + 1
                length = response.headers.get("Content-Length")
                if length is not None and length != str(expected):
                    raise ValueError("服务器返回的并行下载长度与请求不一致。")
                with part.open("ab") as output:
                    while not stopped.is_set():
                        chunk = response.read(TRANSFER_BLOCK_SIZE)
                        if not chunk:
                            break
                        if len(chunk) > expected:
                            raise ValueError("服务器返回的分段内容超出请求长度。")
                        output.write(chunk)
                        expected -= len(chunk)
                        update_progress(len(chunk))
                if not expected or stopped.is_set():
                    return
                raise ConnectionError("分段响应提前结束。")
        except HTTPError as error:
            if error.code not in RETRYABLE_STATUS_CODES or attempt + 1 == DOWNLOAD_ATTEMPTS:
                raise ValueError(f"数据集分段下载失败（HTTP {error.code}）。") from None
        except NETWORK_ERRORS:
            if attempt + 1 == DOWNLOAD_ATTEMPTS:
                raise ValueError("数据集分段传输多次中断，请检查服务器网络后重试。") from None
        stopped.wait(min(2 ** (attempt + 1), 10))


def _download_archive_once(opener, route: DownloadRoute, archive_path: Path) -> None:
    offset = archive_path.stat().st_size if archive_path.is_file() else 0
    request = route.request(f"bytes={offset}-" if offset else None)
    with opener.open(request, timeout=90) as response:
        total = int(response.headers.get("Content-Length") or 0)
        if response.status == 206:
            start, end, total = _content_range(response.headers)
            if start != offset or end + 1 != total:
                raise ValueError("服务器返回的断点续传范围有误。")
        elif response.status == 200:
            offset = 0
        else:
            raise ValueError(f"压缩包下载返回了意外的 HTTP 状态 {response.status}。")
        received = next_update = offset
        with archive_path.open("ab" if offset else "wb") as archive:
            while chunk := response.read(TRANSFER_BLOCK_SIZE):
                archive.write(chunk)
                received += len(chunk)
                if received >= next_update:
                    ratio = f"（{received / total:.0%}）" if total else ""
                    print(f"已下载 {received / 2**20:.1f} MiB{ratio}", flush=True)
                    next_update = received + 64 * 2**20
        if total and received != total:
            raise ConnectionError("数据集压缩包下载不完整。")
        print(f"下载完成，共 {received / 2**20:.1f} MiB。", flush=True)


def extract_archive(archive_path: Path, target: Path) -> None:
    with ZipFile(archive_path) as archive:
        for entry in archive.infolist():
            name = PurePosixPath(entry.filename)
            if (
                not name.parts or name.is_absolute() or ".." in name.parts
                or "\\" in entry.filename or ":" in entry.filename
                or stat.S_ISLNK(entry.external_attr >> 16)
            ):
                raise ValueError("压缩包包含无法安全解压的路径。")
        archive.extractall(target)


def check_dataset(root: Path, *, version: int = 7) -> tuple[list[str], dict[str, int]]:
    config = _read_config(root)
    names = config.get("names")
    if isinstance(names, dict) and len(names) == len(EXPECTED_CLASSES):
        names = [names.get(index, names.get(str(index))) for index in range(len(EXPECTED_CLASSES))]
    if not isinstance(names, list) or len(names) != len(EXPECTED_CLASSES):
        raise ValueError("data.yaml 的类别数量不符合四类要求。")
    if tuple(re.sub(r"[^a-z]", "", str(name).lower()) for name in names) != EXPECTED_CLASSES:
        raise ValueError("data.yaml 的类别顺序与项目模型不一致。")

    source = config.get("roboflow")
    if not isinstance(source, dict) or (
        source.get("workspace"), source.get("project"), str(source.get("version"))
    ) != ("sajan-suthar-wmpic", "safety-ybv83", str(version)):
        raise ValueError(f"data.yaml 未标明目标数据集 Safety 第 {version} 版。")

    counts = {}
    all_classes = set()
    for split in ("train", "valid", "test"):
        images = root / split / "images"
        labels = root / split / "labels"
        if not images.is_dir() or not labels.is_dir():
            raise ValueError(f"导出包缺少 {split} 的图片或标注目录。")
        image_files = [file for file in images.iterdir() if file.is_file() and file.suffix.lower() in IMAGE_EXTENSIONS]
        label_files = [file for file in labels.glob("*.txt") if file.is_file()]
        image_stems = {file.stem for file in image_files}
        label_stems = {file.stem for file in label_files}
        if not image_files or len(image_files) != len(label_files) or image_stems != label_stems:
            raise ValueError(f"{split} 的图片与标注无法一一对应。")
        counts[split] = len(image_files)

        for file in label_files:
            for line in file.read_text(encoding="utf-8-sig").splitlines():
                if not line.strip():
                    continue
                try:
                    label, *box = line.split()
                    class_id = int(label)
                    coordinates = tuple(map(float, box))
                except ValueError:
                    raise ValueError(f"标注的数值格式无效：{split}/{file.name}") from None
                if (
                    not 0 <= class_id < len(names) or len(coordinates) != 4
                    or not all(math.isfinite(value) and 0 <= value <= 1 for value in coordinates)
                ):
                    raise ValueError(f"标注超出四类 YOLO 检测格式：{split}/{file.name}")
                all_classes.add(class_id)

    if sum(counts.values()) < 1500:
        raise ValueError("导出包的图片总数不足 1500 张。")
    if all_classes != set(range(len(names))):
        raise ValueError("标注未覆盖四个类别。")
    return names, counts


def _read_config(root: Path) -> dict:
    config = yaml.safe_load((root / "data.yaml").read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict):
        raise ValueError("data.yaml 内容不是有效的检测配置。")
    return config


def _write_relative_config(root: Path) -> None:
    config = _read_config(root)
    config.pop("path", None)
    config.update(DATA_PATHS)
    (root / "data.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def _check_existing_paths(root: Path) -> None:
    config = _read_config(root)
    configured_root = Path(config.get("path") or root)
    if not configured_root.is_absolute():
        raise ValueError("现有 data.yaml 的 path 请改为绝对路径，或移除 path 使用数据集目录。")
    for split, relative in DATA_PATHS.items():
        value = config.get(split)
        if not isinstance(value, str):
            raise ValueError(f"现有 data.yaml 的 {split} 路径无效。")
        configured = (configured_root / value).resolve()
        if not configured.exists() and value.startswith("../"):
            configured = (configured_root / value[3:]).resolve()
        if configured != (root / relative).resolve():
            raise ValueError(f"现有 data.yaml 的 {split} 路径没有指向目标数据集内的图片目录。")


def _api_key() -> str:
    key = os.environ.get("ROBOFLOW_API_KEY", "").strip()
    if not key and sys.stdin.isatty():
        key = getpass.getpass("Roboflow 私有 API Key（输入时不显示）：").strip()
    if not key:
        raise ValueError("请通过 ROBOFLOW_API_KEY 环境变量，或交互式终端的隐藏输入提供密钥。")
    return key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", type=int, default=7, help="Roboflow 数据集版本，默认 7")
    parser.add_argument("--destination", type=Path, default=DEFAULT_DESTINATION, help="导出后的数据集目录")
    parser.add_argument("--archive", type=Path, help="解压并验证已下载的 Safety YOLOv8 ZIP")
    parser.add_argument("--connections", type=int, default=1, help=f"HTTP 下载连接数，默认 1，最高 {MAX_CONNECTIONS}")
    parser.add_argument("--require-parallel", action="store_true", help="分段探测失败时退出，避免退回单连接")
    parser.add_argument(
        "--storage-host", "--google-storage-endpoint", choices=("auto", "original", "alternate"), default="auto",
        help="Google Storage 下载端点，默认 auto，原始端点探测失败后尝试备用端点",
    )
    args = parser.parse_args()
    if args.version < 1:
        parser.error("--version 必须为正整数")
    if not 1 <= args.connections <= MAX_CONNECTIONS:
        parser.error(f"--connections 必须是 1 到 {MAX_CONNECTIONS} 的整数")
    if args.require_parallel and args.connections < 2:
        parser.error("--require-parallel 需要 --connections 至少为 2")
    destination = args.destination.resolve()

    try:
        if destination.exists():
            names, counts = check_dataset(destination, version=args.version)
            _check_existing_paths(destination)
            print("复用已通过校验的数据集。", flush=True)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".roboflow-", dir=destination.parent) as directory:
                staging = Path(directory)
                archive = args.archive
                if archive is None:
                    archive = staging / "safety.zip"
                    download_archive(
                        get_export_link(_api_key(), args.version), archive, connections=args.connections,
                        require_parallel=args.require_parallel, storage_host=args.storage_host,
                    )
                extracted = staging / "extracted"
                extract_archive(archive, extracted)
                names, counts = check_dataset(extracted, version=args.version)
                _write_relative_config(extracted)
                if destination.exists():
                    raise ValueError("目标目录已由另一个任务创建，原内容已保留。")
                extracted.rename(destination)

        print(f"数据集已就绪，共 {sum(counts.values()):,} 张图片。")
        for split, title in (("train", "训练集"), ("valid", "验证集"), ("test", "测试集")):
            print(f"{title} {counts[split]:,} 张。")
        print(f"类别 {'、'.join(names)}")
        print(f"训练配置 {destination / 'data.yaml'}")
        return 0
    except (URLError, TimeoutError) as error:
        print(f"Roboflow API 连接失败（{type(error).__name__}），请重试。", file=sys.stderr)
    except (BadZipFile, yaml.YAMLError):
        print("下载内容不是有效的 YOLOv8 数据集压缩包。", file=sys.stderr)
    except (OSError, ValueError) as error:
        print(f"数据集准备失败。{error}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\n下载已取消。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
