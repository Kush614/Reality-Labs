"""Read single members of a huge remote .zip with HTTP range requests (no full download)."""
import io
import requests


class HttpFile(io.RawIOBase):
    def __init__(self, url):
        self.url, self.pos = url, 0
        r = requests.head(url, timeout=30, allow_redirects=True)
        r.raise_for_status()
        self.size = int(r.headers["Content-Length"])

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos

    def readinto(self, b):
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        r = requests.get(self.url, headers={"Range": f"bytes={self.pos}-{self.pos + n - 1}"}, timeout=120)
        r.raise_for_status()
        b[:len(r.content)] = r.content
        self.pos += len(r.content)
        return len(r.content)


def open_zip(url):
    import zipfile
    return zipfile.ZipFile(io.BufferedReader(HttpFile(url), buffer_size=4 << 20))


def read_member(url, info):
    """Fetch one zip member directly with a single range request (thread-safe, unlike ZipFile.read)."""
    import struct
    import zlib
    start = info.header_offset
    end = start + 30 + len(info.filename.encode()) + 1024 + info.compress_size
    r = requests.get(url, headers={"Range": f"bytes={start}-{end}"}, timeout=120)
    r.raise_for_status()
    buf = r.content
    name_len, extra_len = struct.unpack("<HH", buf[26:30])
    data = buf[30 + name_len + extra_len: 30 + name_len + extra_len + info.compress_size]
    if info.compress_type == 8:
        return zlib.decompress(data, -15)
    if info.compress_type == 0:
        return data
    raise ValueError(f"unsupported compression {info.compress_type}")
