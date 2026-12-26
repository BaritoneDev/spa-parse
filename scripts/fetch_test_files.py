"""
Download public OMNIC .SPA sample files into test_files/ (ignored by git).

    python scripts/fetch_test_files.py               # one pinned file per source, plus small single files (~4 MB)
    python scripts/fetch_test_files.py --all         # every unique .SPA in every source (~106 MB + ~143 MB archives)
    python scripts/fetch_test_files.py --no-download # only unpack local archives

OMNIC group (SPG) and series (SRS) files go to test_files/omnic_groups/, apart
from the SPA files: by default wodger.spg, CO@Mo_Al2O3.SPG and GC_Demo.srs
(~7.6 MB), with --all also the other SpectroChemPy SPG/SRS files (~86 MB more) and two
SPG files from Zenodo (3 MB).

With --all, the archive sources (ARCHIVE_SOURCES) are also fetched: each
archive is downloaded once to test_files/downloads/, checked, and only its
.SPA files are unpacked.  RAR archives need bsdtar (libarchive), and zip
members compressed with Deflate64 need Info-ZIP unzip; without them those
archives fail.  Of very large zips (REMOTE_ZIP_SOURCES) only the .SPA members
are fetched, with HTTP range requests (39 MB of a 2 GB zip), each checked
against its CRC32.

Local archives: every *.zip placed directly in test_files/ is unpacked to
test_files/<zip name>/, keeping only its .SPA files (with the SPA signature)
and skipping files identical to one already present.  Use this for private
files that cannot be downloaded.

Files that are already present with the expected checksum are skipped, so the
script can be re-run at any time. Only .SPA files are fetched, and files whose
content is identical to another file of the same source are fetched once. Only
the standard library is used.

The data is not ours: see SOURCES below for licenses, and cite the Zenodo
records when using the files in anything that is published.
"""

import argparse
import hashlib
import io
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEST = REPO_ROOT / "test_files"

SPA_MAGIC = b"Spectral Data File\r\n"   # SPA and SPG
SRS_MAGIC = b"Spectral Exte File"       # SRS (series)

SPECTROCHEMPY_COMMIT = "08bb9b0cbff8f4363c48b6bff7ccb743f8140e0a"
SPECTROCHEMPY_URL = (
    "https://raw.githubusercontent.com/spectrochempy/spectrochempy_data/"
    f"{SPECTROCHEMPY_COMMIT}/testdata/irdata/interferogram/"
)

# github.com/spectrochempy/spectrochempy_data (no license declared).
# (filename, md5)
SPECTROCHEMPY_FILES = [
    ("interfero.SPA", "9ddcdd0cd8fdead6bc0f92722e61843f"),
    ("spectre.SPA", "46eea9fa3df4f81af5d70119a811c588"),
]

# OMNIC group (SPG) and series (SRS) files, kept apart from the SPA files in
# test_files/omnic_groups/ (the SPA tests only collect *.spa).  From the same
# spectrochempy_data commit: (path in the repository, git blob sha1, in the
# default selection).  The name of TGAIR-unreadable.srs is SpectroChemPy's; it is a valid file.
GROUPS_DIR = "omnic_groups"
SPECTROCHEMPY_RAW = (
    "https://raw.githubusercontent.com/spectrochempy/spectrochempy_data/"
    f"{SPECTROCHEMPY_COMMIT}/"
)
GROUP_FILES = [
    ("testdata/wodger.spg", "22e95d670378bbf5bb226fd675c2ffced4d5cdec", True),
    ("testdata/irdata/CO@Mo_Al2O3.SPG", "bf448041b4d0993526feaf376f38189a6b67c7e0", True),
    ("testdata/irdata/nh4y-activation.spg", "ae79d7ac59fa569e94496a2f2ef5e271f8b7f0a4", False),
    ("testdata/irdata/omnic_series/GC_Demo.srs", "b1c7046eca998833c544a4195f93d39c7e89c160", True),
    ("testdata/irdata/omnic_series/TGA_demo.srs", "3ac48707a1342e4535408622e71c89a29afddede", False),
    ("testdata/irdata/omnic_series/rapid_scan.srs", "64db18af37679643526dff9b973f26e10e4df830", False),
    ("testdata/irdata/omnic_series/rapid_scan_reprocessed.srs", "912e0bc884feec22d71251e092663e974fbe25ae", False),
    ("testdata/irdata/omnic_series/high_speed.srs", "caa540febbc2db0318d1da7e8ef051e5d65959d4", False),
    ("testdata/irdata/subdir/TGAIR-unreadable.srs", "a940cc5e9a33cf48dcff756e73dd20b889ff1387", False),
]

# SPG files on Zenodo: (record id, license, filename, md5), fetched with --all.
# Written by a newer OMNIC than the SpectroChemPy ones (a 0x180 block per
# member), with both interferograms.
ZENODO_GROUP_FILES = [
    (7777291, "cc-by-4.0", "d-BAX to 9_1 POPC_TOCL_ATR_FTIR_Data.SPG", "d0291cf643687197594b8fba52930575"),
    (7777291, "cc-by-4.0", "h-BAX to 9_1 POPC_TOCL_ATR_FTIR_Data.SPG", "6b735bda263c8853e2c78f2dd92840a5"),
]

# Zenodo records with loose .SPA files. Record ids are version-specific, so
# the contents do not change. (record id, license, sample filename, sample md5)
ZENODO_RECORDS = [
    (5788945, "cc-by-4.0", "(Cot)HoI(thf)2_IR_original_omnic_file.SPA", "68d4bf18da7b83f3406e41daceb21f4e"),
    (5789186, "cc-by-4.0", "(Cot)Lu(BH4)(thf)_dimer_IR.SPA", "0535755ad4bc42ac9c4ab07d2fe3ac91"),
    (5789207, "cc-by-4.0", "(Cot)TbI(thf)2_IR.SPA", "6b0cb94e29fffe665e27e858c2dd4e61"),
    (5789220, "cc-by-4.0", "1_IR.SPA", "9aaee167b13985a0eb7d2596a40c0f58"),
    (5789228, "cc-by-4.0", "2_IR.SPA", "3533426fe3e9cd596e84e4b1f371dfbf"),
    (5789240, "cc-by-4.0", "3_IR.SPA", "50f3abfcded9bac9cda715076801c040"),
    (5789246, "cc-by-4.0", "4_IR.SPA", "693a0233f69b9000440ebfb0aa8730cf"),
    (5789252, "cc-by-4.0", "5_IR.SPA", "4c46aaeaa4368408f07b93551e67dcc2"),
    (5789256, "cc-by-4.0", "6_IR.SPA", "f6cdb7de9d41952c01b1e2e82503d91b"),
    (6422486, "cc0-1.0", "FTIR_PAA-g-DA.SPA", "eaeed30381b93c35b3c382b07dd49e76"),
    (8268790, "cc-by-4.0", "F23278.SPA", "46bc3f2c1d9ae991bb44df4420b5aebb"),
    (10885924, "cc-by-4.0", "Raman Spectroscopy 4.SPA", "c85eba2ed15e401f89ca75fe1b810833"),
    (11071240, "cc-by-sa-4.0", "SF_6%_pre-sonication_04.SPA", "2ddc5f2a4c5a08c83517795e41bd25c9"),
    (16108826, "cc-by-4.0", "sample 30 (1).SPA", "cbd6a3cf45b24ae1945ad86fde72f84f"),
    (17528768, "cc-by-4.0", "Longan.SPA", "e202ddb97a17b043e8f98a63e7fffe41"),
    (17691644, "cc-by-4.0", "TA Black Spandex Fabric -1.SPA", "1ec12a0a7aa720e2a26b383209d0dc63"),
    (21396092, "cc-by-4.0", "sample_a_8e10.SPA", "69fdd8f58f5fa7e70ecd48d8a9ccde46"),
]

ZENODO_API = "https://zenodo.org/api/records/"

# Archives that contain .SPA files among other data, fetched with --all.
# (folder below test_files, url, archive name, md5, license)
# Checked: every .SPA member has the OMNIC signature.
# RepOD (Dataverse) file download by datafile id; ids from
# https://repod.icm.edu.pl/api/datasets/:persistentId/?persistentId=doi:<doi>
REPOD_FILE = "https://repod.icm.edu.pl/api/access/datafile/"

ARCHIVE_SOURCES = [
    # FTIR spectral library of the major components of archaeological
    # sediments (Toffolo), 148 SPA, 23 MB.
    (
        "zenodo/14170891",
        ZENODO_API + "14170891/files/FTIR%20spectral%20library%20of%20archaeological%20sediments_Michael%20Toffolo.zip/content",
        "FTIR spectral library of archaeological sediments_Michael Toffolo.zip",
        "5a960635930a2169838f06b196dd1793",
        "cc-by-4.0",
    ),
    # FTIR spectra of enamel from African ungulates, 225 SPA, 36 MB.
    (
        "zenodo/12626814",
        ZENODO_API + "12626814/files/Enamel_African_ungulates_v2.zip/content",
        "Enamel_African_ungulates_v2.zip",
        "20a79cbaa0531f18178cdf444a1b91eb",
        "cc-by-4.0",
    ),
    # Degradation of silk fibroin, 279 SPA (241 unique), 20 MB, RAR.
    (
        "zenodo/7921117",
        ZENODO_API + "7921117/files/All%20the%20FTIR%20Samples.rar/content",
        "All the FTIR Samples.rar",
        "76fe0059ab3b9269edf0473a401f6928",
        "cc-by-4.0",
    ),
    # RepOD doi:10.18150/UBHXDG, PS surface modification by peracetic acid
    # (ATR), 8 SPA, 1 MB.  License stated in the dataset readme.
    (
        "repod/UBHXDG",
        REPOD_FILE + "100286",
        "FT_IR.zip",
        "c48587ba1e73dc89a9cf22002e01e807",
        "cc-by",
    ),
    # RepOD doi:10.18150/IPYGOD, EPS surface modification using sodium
    # percarbonate, 13 SPA (10 unique), Nicolet 6700, 1.4 MB.
    (
        "repod/IPYGOD",
        REPOD_FILE + "99920",
        "IPYGOD_FT_IR.zip",
        "e77ae972aa8ffbe4d009f615e5b5218c",
        "cc-by-4.0",
    ),
    # RepOD doi:10.18150/MXFV2V, EPS from microalgal cultures, 102 SPA
    # (101 unique), Nicolet 6700, 18 MB.  A_1.zip of the same dataset has no SPA.
    (
        "repod/MXFV2V",
        REPOD_FILE + "67868",
        "MXFV2V_A_2.zip",
        "b5754d30cccfca530cb007cab8c2bc7e",
        "cc-by-4.0",
    ),
    # RepOD doi:10.18150/0D2C0O, ZrO2-SiO2 monolithic catalysts, 4 SPA
    # (%reflectance), Nicolet 6700, 0.5 MB.
    (
        "repod/0D2C0O",
        REPOD_FILE + "33032",
        "0D2C0O_FTIR.zip",
        "9243411b3f6f3c8520982e0633317006",
        "cc0-1.0",
    ),
    # RepOD doi:10.18150/K7WUSF, pDAP-silicon nanocantilevers, 18 SPA (%T),
    # Nicolet 6700, 1.5 MB.
    (
        "repod/K7WUSF",
        REPOD_FILE + "102029",
        "K7WUSF_2-FTIR.zip",
        "b1a4c63bcad7c4a16207bbd247a8617d",
        "cc0-1.0",
    ),
    # Nanosecond carrier lifetime of hexagonal Ge, 24 SPA (step-scan
    # photoluminescence, iS50 + MCT), 45 MB.  The SPA members are Deflate64,
    # which zipfile cannot unpack: they are read with Info-ZIP unzip.
    (
        "zenodo/13358746",
        ZENODO_API + "13358746/files/_Data.zip/content",
        "13358746_Data.zip",
        "8cb278e64bb6901c973e16b8db839ff3",
        "cc-by-4.0",
    ),
    # Not included: Dryad doi:10.5061/dryad.vmcvdnd28 (DATA.zip, CC0) refuses
    # unauthenticated downloads (API 401, web link 403).
]

# Large zips of which only the .SPA members are fetched, with HTTP range
# requests (--all).  Each member is checked against the CRC32 of the zip
# directory; the archive itself is pinned by its size, since its md5 needs
# the whole file.  (folder below test_files, url, archive name, size, license)
REMOTE_ZIP_SOURCES = [
    # Direct bandgap quantum wells in hexagonal SiGe, 1740 SPA (483 unique,
    # step-scan photoluminescence, iS50), 39 MB of a 2.06 GB zip.
    (
        "zenodo/10839570",
        ZENODO_API + "10839570/files/_Data_QW_Paper.zip/content",
        "_Data_QW_Paper.zip",
        2058026352,
        "cc-by-4.0",
    ),
]

# Single SPA files, fetched in every run (folder, url, name, md5, license).
SPA_FILE_SOURCES = [
    # RepOD doi:10.18150/AN0AV8, iron sites in zeolites, Nexus 870.  The
    # dataset's 10min_1.SPA is a byte-identical copy of 10min.SPA.
    (
        "repod/AN0AV8",
        REPOD_FILE + "99091",
        "10min.SPA",
        "b3126777b28db9f3a165999c10a4ab1d",
        "cc0-1.0",
    ),
    # Stored without extension ("FTIR_ FeFER") in the dataset.
    (
        "repod/AN0AV8",
        REPOD_FILE + "99097",
        "FTIR_FeFER.SPA",
        "2a3c243e5a4c1c8ce7b266351a05add4",
        "cc0-1.0",
    ),
]

# github.com/pricebenjamin/SPA-file-reader (no license declared). FTIR series
# at several temperatures; --all lists the folder through the GitHub tree API,
# which gives git blob hashes instead of md5. Several upstream files are exact
# copies of each other and are fetched once.
PRICEBENJAMIN_COMMIT = "8b19ea1781cbc3fb2808f5859e99fb8e22e87f2d"
PRICEBENJAMIN_FOLDER = "SPA-Files/"
PRICEBENJAMIN_URL = (
    "https://raw.githubusercontent.com/pricebenjamin/SPA-file-reader/"
    f"{PRICEBENJAMIN_COMMIT}/"
)
PRICEBENJAMIN_TREE = (
    "https://api.github.com/repos/pricebenjamin/SPA-file-reader/git/trees/"
    f"{PRICEBENJAMIN_COMMIT}?recursive=1"
)
# (path below PRICEBENJAMIN_FOLDER, md5)
PRICEBENJAMIN_SAMPLE = ("97-degC/9701_3-1.SPA", "69b3f2415114b02bdcaff38ecbb9d0a5")


def md5_of(path):
    digest = hashlib.md5()

    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            digest.update(chunk)

    return digest.hexdigest()


def git_blob_sha1_of(path):
    """The hash git (and the GitHub tree API) uses for a file's contents."""
    digest = hashlib.sha1(b"blob %d\x00" % path.stat().st_size)

    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            digest.update(chunk)

    return digest.hexdigest()


def safe_name(name):
    """Reduce a remote filename to a plain basename, refusing anything odd."""
    base = Path(name).name

    if not base or base.startswith(".") or base != name.split("/")[-1]:
        raise ValueError(f"refusing suspicious filename: {name!r}")

    return base


def safe_relpath(path):
    """A relative remote path whose every part passes safe_name()."""
    parts = path.split("/")

    for part in parts:
        if not part or part.startswith(".") or Path(part).name != part:
            raise ValueError(f"refusing suspicious path: {path!r}")

    return Path(*parts)


def download(url, target, digest, hasher=md5_of, magic=SPA_MAGIC):
    """
    Fetch url to target unless it already exists with the right digest.

    The file must also start with magic (SPA_MAGIC by default; a tuple
    allows several; None skips the check).
    """
    if target.exists() and hasher(target) == digest:
        return "present"

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")

    try:
        with urllib.request.urlopen(url, timeout=60) as response, open(partial, "wb") as f:
            while chunk := response.read(1 << 16):
                f.write(chunk)

        if hasher(partial) != digest:
            raise ValueError(f"checksum mismatch for {url}")

        if magic is not None:
            expected = magic if isinstance(magic, tuple) else (magic,)

            with open(partial, "rb") as f:
                head = f.read(max(len(m) for m in expected))

            if not any(head.startswith(m) for m in expected):
                raise ValueError(f"not an OMNIC file of the expected kind: {url}")

        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)

    return "downloaded"


def zenodo_files(record_id):
    """All .SPA files of a Zenodo record as (name, url, md5)."""
    with urllib.request.urlopen(ZENODO_API + str(record_id), timeout=60) as response:
        record = json.load(response)

    files = []

    for entry in record["files"]:
        if not entry["key"].lower().endswith(".spa"):
            continue

        algorithm, _, md5 = entry["checksum"].partition(":")
        if algorithm != "md5":
            raise ValueError(f"unexpected checksum type in record {record_id}")

        files.append((entry["key"], entry["links"]["self"], md5))

    return files


def zenodo_sample_url(record_id, name):
    return (
        f"{ZENODO_API}{record_id}/files/"
        f"{urllib.parse.quote(name)}/content"
    )


def pricebenjamin_files():
    """Unique .SPA files of the pinned commit as (path, git blob sha1).

    When several paths share one blob, the deepest path is kept, since its
    folders say more about the sample.
    """
    with urllib.request.urlopen(PRICEBENJAMIN_TREE, timeout=60) as response:
        tree = json.load(response)

    if tree["truncated"]:
        raise ValueError("GitHub returned a truncated tree")

    blobs = sorted(
        (
            entry for entry in tree["tree"]
            if entry["type"] == "blob"
            and entry["path"].startswith(PRICEBENJAMIN_FOLDER)
            and entry["path"].lower().endswith(".spa")
        ),
        key=lambda entry: (-entry["path"].count("/"), entry["path"]),
    )

    files = {}

    for entry in blobs:
        files.setdefault(
            entry["sha"],
            entry["path"][len(PRICEBENJAMIN_FOLDER):],
        )

    return sorted((path, sha) for sha, path in files.items())


def known_spa_files(dest):
    """md5 -> path of every .SPA file already in dest."""
    known = {}

    for path in dest.rglob("*"):
        if path.is_file() and path.suffix.lower() == ".spa":
            known.setdefault(md5_of(path), path)

    return known


def crc32_of(path):
    crc = 0

    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            crc = zlib.crc32(chunk, crc)

    return crc


ZIP_METHODS = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA}


def unzip_read(archive, member):
    """One zip member via Info-ZIP unzip, for methods zipfile lacks (Deflate64)."""
    unzip = shutil.which("unzip")

    if unzip is None:
        raise RuntimeError(f"unzip (Info-ZIP) is needed for compression method {member.compress_type}")

    # unzip treats member names as wildcard patterns.
    pattern = re.sub(r"([\[\]*?\\])", r"\\\1", member.filename)
    data = subprocess.run([unzip, "-p", str(archive), pattern], check=True, capture_output=True).stdout

    if zlib.crc32(data) != member.CRC:
        raise ValueError(f"CRC mismatch for {member.filename}")

    return data


def zip_members(archive):
    """(name, read) for the .SPA members of a zip archive."""
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            if not member.is_dir() and member.filename.lower().endswith(".spa"):
                if member.compress_type in ZIP_METHODS:
                    yield member.filename, lambda member=member: zf.read(member)
                else:
                    yield member.filename, lambda member=member: unzip_read(archive, member)


def http_range(url, start, end, attempts=6):
    """Bytes start..end (inclusive) of url; retries on rate limits and server errors."""
    request = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}"})

    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                if response.status != 206:
                    raise ValueError(f"server ignored the range request for {url}")
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500 or attempt == attempts - 1:
                raise
            time.sleep(float(exc.headers.get("Retry-After") or 2 ** attempt))


class RemoteFile(io.RawIOBase):
    """A read-only file over HTTP range requests, enough for zipfile's directory."""

    def __init__(self, url):
        self.url = url
        self.pos = 0
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as response:
            self.size = int(response.headers["Content-Length"])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        self.pos = {io.SEEK_SET: 0, io.SEEK_CUR: self.pos, io.SEEK_END: self.size}[whence] + offset
        return self.pos

    def readinto(self, buffer):
        n = min(len(buffer), self.size - self.pos)

        if n <= 0:
            return 0

        data = http_range(self.url, self.pos, self.pos + n - 1)
        buffer[:len(data)] = data
        self.pos += len(data)
        return len(data)


def read_local_member(buffer, offset, member):
    """Decompress member from buffer, whose byte offset is that of its local header."""
    if buffer[offset:offset + 4] != b"PK\x03\x04":
        raise ValueError(f"no local header for {member.filename}")

    name_length, extra_length = struct.unpack_from("<HH", buffer, offset + 26)
    start = offset + 30 + name_length + extra_length
    raw = buffer[start:start + member.compress_size]

    if member.compress_type == zipfile.ZIP_STORED:
        data = raw
    elif member.compress_type == zipfile.ZIP_DEFLATED:
        data = zlib.decompress(raw, -15)
    else:
        raise ValueError(f"compression method {member.compress_type} of {member.filename}")

    if zlib.crc32(data) != member.CRC:
        raise ValueError(f"CRC mismatch for {member.filename}")

    return data


def remote_zip_members(url, size, folder, known_crc, counts, gap=1 << 20, span_limit=32 << 20):
    """
    (name, read) for the .SPA members of a remote zip that are still needed.

    Members already at their target, or identical (CRC32 and size) to a file
    in known_crc or to an earlier member, are counted and not fetched.  The
    others are fetched in a few large range requests: members less than gap
    bytes apart share one request of at most span_limit bytes.
    """
    remote = RemoteFile(url)

    if remote.size != size:
        raise ValueError(f"archive is {remote.size} bytes, expected {size}")

    with zipfile.ZipFile(io.BufferedReader(remote, 1 << 16)) as zf:
        infos = zf.infolist()
        directory = zf.start_dir

    # A member's data ends where the next member (or the directory) starts.
    offsets = sorted({m.header_offset for m in infos} | {directory})
    end_of = dict(zip(offsets, offsets[1:]))

    wanted, seen = [], set()

    for member in sorted(infos, key=lambda m: m.header_offset):
        if member.is_dir() or not member.filename.lower().endswith(".spa"):
            continue

        key = (member.CRC, member.file_size)

        try:
            target = folder / safe_relpath(member.filename)
        except ValueError:
            wanted.append(member)  # rejected by unpack_spa
            continue

        if target.exists() and target.stat().st_size == member.file_size and crc32_of(target) == member.CRC:
            counts["present"] += 1
        elif key in seen or key in known_crc:
            counts["duplicate"] += 1
        else:
            wanted.append(member)

        seen.add(key)

    spans = []

    for member in wanted:
        start, end = member.header_offset, end_of[member.header_offset]

        if spans and start - spans[-1][1] < gap and end - spans[-1][0] < span_limit:
            spans[-1][1] = end
            spans[-1][2].append(member)
        else:
            spans.append([start, end, [member]])

    for start, end, members in spans:
        buffer = http_range(url, start, end - 1)

        for member in members:
            yield member.filename, lambda member=member: read_local_member(buffer, member.header_offset - start, member)


def rar_members(archive):
    """(name, read) for the .SPA members of a RAR archive, via bsdtar."""
    bsdtar = shutil.which("bsdtar")

    if bsdtar is None:
        raise RuntimeError("bsdtar (libarchive) is needed to read RAR archives")

    with tempfile.TemporaryDirectory() as tmp:
        # bsdtar refuses absolute paths and ".." components by default.
        subprocess.run(
            [bsdtar, "-xf", str(archive), "-C", tmp, "--include", "*.[sS][pP][aA]"],
            check=True,
        )
        root = Path(tmp)

        for path in sorted(root.rglob("*")):
            if path.is_file() and path.suffix.lower() == ".spa":
                yield path.relative_to(root).as_posix(), path.read_bytes


def archive_members(archive):
    if archive.suffix.lower() == ".rar":
        return rar_members(archive)

    return zip_members(archive)


def unpack_spa(archive, folder, known, dest, counts, show_duplicates=True, members=None):
    """
    Write the .SPA members of archive below folder.

    members: (name, read) pairs to use instead of reading archive (whose
    name then only labels the messages).

    Members already present (same content, same path) are left alone,
    members identical to another file in dest are skipped, and members
    without the SPA signature or with an odd path are rejected.
    """
    for name, read in archive_members(archive) if members is None else members:
        label = f"{archive.name}:{name}"

        try:
            target = folder / safe_relpath(name)
        except ValueError as exc:
            counts["rejected"] += 1
            print(f"  rejected    {label}: {exc}", file=sys.stderr)
            continue

        data = read()
        digest = hashlib.md5(data).hexdigest()

        if target.exists() and md5_of(target) == digest:
            counts["present"] += 1
            known.setdefault(digest, target)
            continue

        if digest in known:
            counts["duplicate"] += 1
            if show_duplicates:
                print(f"  duplicate   {label} == {known[digest].relative_to(dest)}")
            continue

        if not data.startswith(SPA_MAGIC):
            counts["rejected"] += 1
            print(f"  rejected    {label}: not an OMNIC SPA file", file=sys.stderr)
            continue

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        known[digest] = target
        counts["extracted"] += 1


def new_counts():
    return {"extracted": 0, "present": 0, "duplicate": 0, "rejected": 0}


def extract_local_archives(dest):
    """
    Unpack the .SPA files of every *.zip in dest to dest/<zip stem>/.

    Returns counts of extracted, present (same content at the same path),
    duplicate (same content elsewhere, skipped) and rejected members.
    """
    counts = new_counts()
    archives = sorted(p for p in dest.glob("*") if p.suffix.lower() == ".zip")

    if archives:
        known = known_spa_files(dest)

        for archive in archives:
            unpack_spa(archive, dest / archive.stem, known, dest, counts)

    return counts


def fetch_archive_sources(dest):
    """
    Download ARCHIVE_SOURCES to dest/downloads/ and unpack their .SPA files,
    then fetch the .SPA members of REMOTE_ZIP_SOURCES.
    """
    counts = new_counts()
    counts["failed"] = 0
    known = known_spa_files(dest)

    for folder, url, name, md5, license_id in ARCHIVE_SOURCES:
        archive = dest / "downloads" / safe_name(name)

        try:
            status = download(url, archive, md5, magic=None)
            if status == "downloaded":
                print(f"  downloaded  {archive.relative_to(dest)}  [{license_id}]")

            before = counts["extracted"]
            unpack_spa(archive, dest / safe_relpath(folder), known, dest, counts, show_duplicates=False)

            if counts["extracted"] > before:
                print(f"  unpacked    {counts['extracted'] - before} SPA files to {folder}/  [{license_id}]")
        except Exception as exc:
            counts["failed"] += 1
            print(f"  failed      {name}: {exc}", file=sys.stderr)

    if REMOTE_ZIP_SOURCES:
        known_crc = {(crc32_of(path), path.stat().st_size) for path in known.values()}

    for folder, url, name, size, license_id in REMOTE_ZIP_SOURCES:
        try:
            before = counts["extracted"]
            target = dest / safe_relpath(folder)
            members = remote_zip_members(url, size, target, known_crc, counts)
            unpack_spa(Path(name), target, known, dest, counts, show_duplicates=False, members=members)

            if counts["extracted"] > before:
                print(f"  fetched     {counts['extracted'] - before} SPA files from {name} to {folder}/  [{license_id}]")
        except Exception as exc:
            counts["failed"] += 1
            print(f"  failed      {name}: {exc}", file=sys.stderr)

    return counts


def group_jobs(dest, everything):
    """Yield (url, target, digest, hasher, license) for the SPG/SRS files."""
    for path, sha, default in GROUP_FILES:
        if everything or default:
            yield (
                SPECTROCHEMPY_RAW + urllib.parse.quote(path),
                dest / GROUPS_DIR / "spectrochempy" / safe_relpath(path.removeprefix("testdata/")),
                sha,
                git_blob_sha1_of,
                "unlicensed",
            )

    if everything:
        for record_id, license_id, name, md5 in ZENODO_GROUP_FILES:
            yield (
                zenodo_sample_url(record_id, name),
                dest / GROUPS_DIR / "zenodo" / str(record_id) / safe_name(name),
                md5,
                md5_of,
                license_id,
            )


def omnic_group_kind(path):
    """'SPG' or 'SRS' for an OMNIC group or series file, else None."""
    with open(path, "rb") as f:
        head = f.read(304)

        if head.startswith(SRS_MAGIC):
            return "SRS"

        if not head.startswith(SPA_MAGIC) or len(head) < 304:
            return None

        count = int.from_bytes(head[294:296], "little")
        table = f.read(16 * min(count, 4096))

    # More than one data header (key 0x02): several spectra, i.e. a group.
    spectra = sum(1 for i in range(0, len(table), 16) if table[i] == 0x02)
    return "SPG" if spectra > 1 else None


def jobs(dest, everything):
    """Yield (url, target, digest, hasher, license) for each file to fetch."""
    for name, md5 in SPECTROCHEMPY_FILES:
        yield (
            SPECTROCHEMPY_URL + name,
            dest / "spectrochempy" / name,
            md5,
            md5_of,
            "unlicensed",
        )

    folder = dest / "pricebenjamin"

    if everything:
        for path, sha in pricebenjamin_files():
            yield (
                PRICEBENJAMIN_URL + urllib.parse.quote(PRICEBENJAMIN_FOLDER + path),
                folder / safe_relpath(path),
                sha,
                git_blob_sha1_of,
                "unlicensed",
            )
    else:
        path, md5 = PRICEBENJAMIN_SAMPLE
        yield (
            PRICEBENJAMIN_URL + urllib.parse.quote(PRICEBENJAMIN_FOLDER + path),
            folder / safe_relpath(path),
            md5,
            md5_of,
            "unlicensed",
        )

    for folder, url, name, md5, license_id in SPA_FILE_SOURCES:
        yield url, dest / safe_relpath(folder) / safe_name(name), md5, md5_of, license_id

    for record_id, license_id, sample, sample_md5 in ZENODO_RECORDS:
        folder = dest / "zenodo" / str(record_id)

        if everything:
            for name, url, md5 in zenodo_files(record_id):
                yield url, folder / safe_name(name), md5, md5_of, license_id
        else:
            yield (
                zenodo_sample_url(record_id, sample),
                folder / safe_name(sample),
                sample_md5,
                md5_of,
                license_id,
            )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--all",
        action="store_true",
        help="download every .SPA file of every source instead of one sample each",
    )
    parser.add_argument(
        "--dest",
        type=Path,
        default=DEFAULT_DEST,
        help=f"target directory (default: {DEFAULT_DEST})",
    )
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="only unpack local archives in the target directory",
    )
    args = parser.parse_args(argv)

    local = extract_local_archives(args.dest)

    if any(local.values()):
        print(
            f"local archives: {local['extracted']} extracted, "
            f"{local['present']} already present, "
            f"{local['duplicate']} duplicates skipped, "
            f"{local['rejected']} rejected"
        )

    if args.no_download:
        return 1 if local["rejected"] else 0

    counts = {"present": 0, "downloaded": 0, "failed": 0}

    downloads = [(job, SPA_MAGIC) for job in jobs(args.dest, args.all)]
    downloads += [(job, (SPA_MAGIC, SRS_MAGIC)) for job in group_jobs(args.dest, args.all)]

    for (url, target, digest, hasher, license_id), magic in downloads:
        label = target.relative_to(args.dest)

        try:
            status = download(url, target, digest, hasher, magic=magic)
        except Exception as exc:
            status = "failed"
            print(f"  failed      {label}: {exc}", file=sys.stderr)
        else:
            if status == "downloaded":
                print(f"  downloaded  {label}  [{license_id}]")

        counts[status] += 1

    print(
        f"{counts['downloaded']} downloaded, "
        f"{counts['present']} already present, "
        f"{counts['failed']} failed -> {args.dest}"
    )

    failed = counts["failed"]

    if args.all:
        archives = fetch_archive_sources(args.dest)
        failed += archives["failed"]
        print(
            f"archive sources: {archives['extracted']} SPA unpacked, "
            f"{archives['present']} already present, "
            f"{archives['duplicate']} duplicates skipped, "
            f"{archives['rejected']} rejected, "
            f"{archives['failed']} failed"
        )

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
