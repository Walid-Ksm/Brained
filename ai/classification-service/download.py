"""Verify and resume downloads from the original Cheng Figshare v8 release."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen

RECORD = "https://api.figshare.com/v2/articles/1512427/versions/8"
CHUNK_BYTES = 8 * 1024 * 1024


def matches(path, record):
    if not path.is_file() or path.stat().st_size != record["size"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "md5").hexdigest() == record["computed_md5"]


def fetch_part(file, start, end, destination):
    expected = end - start + 1
    if destination.is_file() and destination.stat().st_size == expected:
        return
    url = f'{file["download_url"]}?download=1&part={start}'
    request = Request(url, headers={"Range": f"bytes={start}-{end}"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=25) as response:
                if response.status != 206 or response.headers["Content-Range"] != f'bytes {start}-{end}/{file["size"]}':
                    raise OSError(f"Unexpected range response {response.status} {response.headers.get('Content-Range')}")
                payload = response.read(expected + 1)
            if len(payload) != expected:
                raise OSError(f"Received {len(payload)} of {expected} requested bytes")
            destination.write_bytes(payload)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/cheng"))
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    metadata = args.data / "figshare-v8.json"
    if not metadata.exists():
        with urlopen(RECORD, timeout=25) as response:
            metadata.write_bytes(response.read())
    manifest = json.loads(metadata.read_text(encoding="utf-8-sig"))
    if manifest["version"] != 8:
        raise ValueError("Expected the Figshare v8 record")

    with ThreadPoolExecutor(args.workers) as executor:
        pending = {}
        for file in manifest["files"]:
            name = file["name"]
            if not name.endswith(".zip") and not name.startswith("README"):
                continue
            destination = args.data / name
            if matches(destination, file):
                print(f"Verified {name}", flush=True)
                continue
            parts = args.data / f'{file["id"]}-parts'
            parts.mkdir(exist_ok=True)
            ranges = []
            for start in range(0, file["size"], CHUNK_BYTES):
                end = min(start + CHUNK_BYTES, file["size"]) - 1
                part = parts / str(start)
                future = executor.submit(fetch_part, file, start, end, part)
                ranges.append((future, part))
            pending[name] = (file, ranges)

        for name, (record, ranges) in pending.items():
            destination = args.data / name
            temporary = destination.with_suffix(destination.suffix + ".partial")
            with temporary.open("wb") as output:
                for future, part in ranges:
                    future.result()
                    output.write(part.read_bytes())
            if not matches(temporary, record):
                raise OSError(f"Figshare size or MD5 did not match for {name}")
            temporary.replace(destination)
            for _, part in ranges:
                part.unlink()
            print(f"Downloaded and verified {name}", flush=True)


if __name__ == "__main__":
    main()
