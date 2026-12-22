"""Checks the root file system of the image.

The environment gives ROOTFS (the root file system archive), TUPLE (the
Debian multiarch tuple) and LOADER (the path of the dynamic loader).

The test checks that:

- each file that the image must have is there;
- each ELF file finds its program interpreter and the shared libraries that it
  needs, in the image only;
- the programs run, if the machine that runs the test has the architecture of
  the image. They run with the dynamic loader of the image and its libraries.
"""

import os
import platform
import posixpath
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOTFS = os.path.join(os.environ["TEST_SRCDIR"], os.environ["TEST_WORKSPACE"], os.environ["ROOTFS"])
TUPLE = os.environ["TUPLE"]
LOADER = os.environ["LOADER"]

# Paths that remote actions use directly, through a #! line, Bazel's test
# runner or a hard-coded path in a Bazel rule.
REQUIRED = [
    "/bin/bash",
    "/bin/sh",
    "/usr/bin/env",
    "/etc/passwd",
    "/etc/group",
    "/etc/nsswitch.conf",
    "/etc/hosts",
    LOADER,
]

# Programs to run, with arguments that make them exit 0 without input.
PROGRAMS = [
    ["/bin/bash", "-c", "true"],
    ["/bin/sh", "-c", "true"],
    ["/usr/bin/awk", "-W", "version"],
    ["/usr/bin/cat", "--version"],
    ["/usr/bin/cmp", "--version"],
    ["/usr/bin/date", "--version"],
    ["/usr/bin/dmesg", "--version"],
    ["/usr/bin/diff", "--version"],
    ["/usr/bin/env", "--version"],
    ["/usr/bin/find", "--version"],
    ["/usr/bin/grep", "--version"],
    ["/usr/bin/gzip", "--version"],
    ["/usr/bin/hostname", "--version"],
    ["/usr/bin/ls", "--version"],
    ["/usr/bin/sed", "--version"],
    ["/usr/bin/sha256sum", "--version"],
    ["/usr/bin/sort", "--version"],
    ["/usr/bin/tar", "--version"],
    ["/usr/bin/xargs", "--version"],
]


def load_tree(path):
    """Returns the entries of the archive, by absolute path. Later entries
    replace earlier ones, as when a runtime unpacks the archive."""
    tree = {}
    with tarfile.open(path) as tar:
        for member in tar.getmembers():
            name = "/" + posixpath.normpath(member.name).lstrip("/")
            if name == "/.":
                name = "/"
            tree[name] = member
    return tree


def resolve(tree, path, depth=0):
    """Resolves symbolic links in path, within the tree. Returns the resolved
    path, or None if it does not exist."""
    if depth > 40:
        return None
    parts = [p for p in path.split("/") if p]
    current = "/"
    for i, part in enumerate(parts):
        candidate = posixpath.join(current, part)
        member = tree.get(candidate)
        if member is None:
            return None
        if member.issym():
            target = member.linkname
            if not target.startswith("/"):
                target = posixpath.join(current, target)
            rest = "/".join(parts[i + 1 :])
            return resolve(
                tree, posixpath.normpath(posixpath.join(target, rest)), depth + 1
            )
        if member.islnk():
            candidate = "/" + posixpath.normpath(member.linkname).lstrip("/")
        current = candidate
    return current


def elf_info(data):
    """Returns (interpreter, needed, runpath) of a 64-bit little-endian ELF
    file, or None if data is not such a file."""
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return None
    (e_phoff,) = struct.unpack_from("<Q", data, 0x20)
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 0x36)
    interp = None
    dynamic = None
    loads = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type, _, p_offset, p_vaddr, _, p_filesz = struct.unpack_from(
            "<IIQQQQ", data, off
        )
        if p_type == 3:  # PT_INTERP
            interp = data[p_offset : p_offset + p_filesz].rstrip(b"\0").decode()
        elif p_type == 2:  # PT_DYNAMIC
            dynamic = (p_offset, p_filesz)
        elif p_type == 1:  # PT_LOAD
            loads.append((p_vaddr, p_offset, p_filesz))
    if dynamic is None:
        return interp, [], []

    def vaddr_to_offset(vaddr):
        for v, o, size in loads:
            if v <= vaddr < v + size:
                return vaddr - v + o
        raise ValueError("address %#x is not in a PT_LOAD segment" % vaddr)

    entries = []
    off, size = dynamic
    for i in range(0, size, 16):
        tag, val = struct.unpack_from("<qQ", data, off + i)
        if tag == 0:
            break
        entries.append((tag, val))
    strtab = [v for t, v in entries if t == 5]  # DT_STRTAB
    if not strtab:
        return interp, [], []
    strtab_off = vaddr_to_offset(strtab[0])

    def string(index):
        start = strtab_off + index
        return data[start : data.index(b"\0", start)].decode()

    needed = [string(v) for t, v in entries if t == 1]  # DT_NEEDED
    runpath = []
    for t, v in entries:
        if t in (15, 29):  # DT_RPATH, DT_RUNPATH
            runpath.extend(string(v).split(":"))
    return interp, needed, runpath


class ImageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = load_tree(ROOTFS)
        with tarfile.open(ROOTFS) as tar:
            cls.files = {}
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                name = "/" + posixpath.normpath(member.name).lstrip("/")
                cls.files[name] = tar.extractfile(member).read()

    def test_required_paths(self):
        for path in REQUIRED:
            with self.subTest(path=path):
                self.assertIsNotNone(resolve(self.tree, path), path)

    def test_tmp(self):
        member = self.tree.get("/tmp")
        self.assertIsNotNone(member)
        self.assertTrue(member.isdir())
        self.assertEqual(stat.S_IMODE(member.mode), 0o1777)

    def test_usr_merge(self):
        # Merged /usr: the top-level directories are symbolic links into
        # /usr, and no package puts files under them.
        for top in ("/bin", "/lib", "/sbin", "/lib64"):
            member = self.tree.get(top)
            if top == "/lib64" and member is None:
                continue  # Only some architectures have /lib64.
            self.assertIsNotNone(member, top)
            self.assertTrue(member.issym(), top)
        for name in self.tree:
            for top in ("/bin/", "/lib/", "/sbin/", "/lib64/"):
                self.assertFalse(name.startswith(top), name)

    def test_shared_libraries(self):
        search = ["/lib/" + TUPLE, "/usr/lib/" + TUPLE, "/lib", "/usr/lib"]
        missing = []
        for name, data in sorted(self.files.items()):
            info = elf_info(data)
            if info is None:
                continue
            interp, needed, runpath = info
            if interp and resolve(self.tree, interp) is None:
                missing.append("%s: interpreter %s" % (name, interp))
            origin = posixpath.dirname(name)
            dirs = [d.replace("$ORIGIN", origin) for d in runpath] + search
            for lib in needed:
                if not any(resolve(self.tree, posixpath.join(d, lib)) for d in dirs):
                    missing.append("%s: %s" % (name, lib))
        self.assertEqual(missing, [], "\n".join(missing))

    def test_programs_run(self):
        machine = {"x86_64": "x86_64-linux-gnu", "aarch64": "aarch64-linux-gnu"}
        if machine.get(platform.machine()) != TUPLE:
            self.skipTest(
                "this %s machine cannot run %s programs" % (platform.machine(), TUPLE)
            )
        print("running programs on %s" % platform.machine(), file=sys.stderr)
        root = tempfile.mkdtemp(dir=os.environ.get("TEST_TMPDIR"))
        with tarfile.open(ROOTFS) as tar:
            tar.extractall(root, filter="fully_trusted")
        libs = ":".join(root + d for d in ("/usr/lib/" + TUPLE, "/usr/lib"))
        for argv in PROGRAMS:
            with self.subTest(argv=argv):
                program = root + resolve(self.tree, argv[0])
                result = subprocess.run(
                    [root + resolve(self.tree, LOADER), "--library-path", libs,
                     "--argv0", argv[0], program] + argv[1:],
                    capture_output=True,
                    env={"LC_ALL": "C"},
                )
                self.assertEqual(
                    result.returncode, 0, result.stderr.decode(errors="replace")
                )


if __name__ == "__main__":
    unittest.main()
