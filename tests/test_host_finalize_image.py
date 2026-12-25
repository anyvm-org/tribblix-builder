"""hooks/host_finalizeImage.sh against a fake helper VM.

The hook types shell commands into a live ISO over VNC. Here `vncdotool` runs
each typed line in a sandbox directory instead, so the tests see what the hook
leaves in the image and what exit status build.py gets.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK = REPO_ROOT / "hooks" / "host_finalizeImage.sh"

OLD = b"libc built for the build host's CPU"
NEW = b"generic libc"

# Typed text collects in $BOX/line; Enter runs it. The guest paths move into the
# sandbox, variables and functions survive from one line to the next.
VNCDOTOOL = r'''#!/bin/bash
while [ "$#" -gt 0 ]; do
  case "$1" in
    -s) shift 2 ;;
    --force-caps) shift ;;
    capture) echo frame >"$2"; exit 0 ;;
    type) printf '%s' "$2" >"$BOX/line"; exit 0 ;;
    key) break ;;
    *) echo "unexpected: $*" >&2; exit 1 ;;
  esac
done
if [ "$2" = ctrl-c ]; then echo x >>"$BOX/ctrl-c"; : >"$BOX/hung"; exit 0; fi
[ -s "$BOX/hung" ] && exit 0
[ -e "$BOX/line" ] || exit 0
sed -e "s#/var/zap/cache#$BOX/cache#g" -e "s#/dev/term/a#$BOX/com1#g" \
    -e "s#/a/#$BOX/a/#g" "$BOX/line" >>"$BOX/input"
echo >>"$BOX/input"
: >"$BOX/line"
bash -n "$BOX/input" 2>/dev/null || exit 0     # a function still being typed
. "$BOX/guest"
[ -e "$BOX/state" ] && . "$BOX/state"
. "$BOX/input" >>"$BOX/screen" 2>&1
: >"$BOX/input"
[ -s "$BOX/hung" ] && exit 0                   # the line never got to its end
{ declare -f; declare -p BE FZ 2>/dev/null; } >"$BOX/state"
cat "$BOX/com1" >>"$(cat "$BOX/serial")"
: >"$BOX/com1"
'''

# What the live ISO has. $BOX/zap lists one result per download attempt.
GUEST = r'''
rm() { local p; for p; do case "$p" in -*) ;; *) if [ -e "$p" ] || [ -L "$p" ]; then command mv "$p" "$BOX/trash/$RANDOM$RANDOM"; fi ;; esac; done; }
# $BOX/broken names the step that is to fail
works() { [ "$1" != "$(cat "$BOX/broken")" ]; }
cp() { works cp && command cp "$@"; }
mv() { works mv && command mv "$@"; }
chmod() { works chmod && command chmod "$@"; }
chown() { works chown; }
cmp() { works cmp && command cmp "$@"; }
unzip() { works unzip && command unzip "$@"; }
su() { :; }
jack() { :; }
tribblix() { :; }
uname() { :; }
digest() { cksum "$3"; }
poweroff() { :; }
zfs() { [ "$1" = mount ] || echo rpool/ROOT/tribblix; }
zpool() { works "zpool $1"; }
zap() {
  local r; r=$(head -1 "$BOX/zap"); sed -i 1d "$BOX/zap"; echo x >>"$BOX/attempts"
  echo "Fetching TRIBsys-library.0.zap"
  case "$r" in
    ok) command cp "$BOX/good.zap" "$BOX/cache/TRIBsys-library.0.zap"
        echo "Download TRIBsys-library.0.zap checksum verified" ;;
    damaged) command cp "$BOX/damaged.zap" "$BOX/cache/TRIBsys-library.0.zap"
        echo "Download TRIBsys-library.0.zap has wrong checksum" ;;
    hang) echo 1 >"$BOX/hung"; exit 0 ;;
  esac
}
'''

QEMU = r'''#!/bin/bash
[ "$(cat "$BOX/broken")" = qemu ] && exit 1
while [ "$#" -gt 0 ]; do
  [ "$1" = -serial ] && { echo "${2#file:}" >"$BOX/serial"; : >"${2#file:}"; }
  shift
done
'''


class HostFinalizeImageTest(unittest.TestCase):
    def finalize(self, *downloads, broken="", mounted=True, missing=""):
        """Run the hook; `downloads` are the results of the zap attempts."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        box = Path(tmp.name)
        for name in ("bin", "a", "trash"):
            (box / name).mkdir()
        self.libc = box / "a" / "lib" / "libc.so.1"
        if mounted:
            self.libc.parent.mkdir()
            self.libc.write_bytes(OLD)
        for name, data in (("good.zap", NEW), ("damaged.zap", b"half a libc")):
            with zipfile.ZipFile(box / name, "w") as z:
                z.writestr("TRIBsys-library/reloc/lib/libc.so.1", data)
        (box / "guest").write_text(GUEST)
        (box / "zap").write_text("".join(d + "\n" for d in downloads))
        (box / "broken").write_text(broken)
        for name in ("com1", "hung", "attempts", "ctrl-c", "screen", "input"):
            (box / name).write_text("")
        noop = "#!/bin/sh\nexit 0\n"
        for name, text in {
            "vncdotool": VNCDOTOOL,
            "qemu-system-x86_64": QEMU,
            "tesseract": "#!/bin/sh\necho 'keyboard layout, login:'\n",
            "sleep": noop, "pkill": noop, "sudo": noop,
            "pgrep": "#!/bin/sh\nexit 1\n",
        }.items():
            if name != missing:
                (box / "bin" / name).write_text(text)
                (box / "bin" / name).chmod(0o755)
        for name in ("x.iso", "x.qcow2"):
            if name != missing:
                (box / name).write_text("")
        env = os.environ.copy()
        path = str(box / "bin")
        if not missing:         # else a real qemu or vncdotool would be found
            path += ":" + env["PATH"]
        env.update({
            "BOX": str(box),
            "PATH": path,
            "FZ_ISO": str(box / "x.iso"),
            "FZ_QCOW": str(box / "x.qcow2"),
            "VM_OS_NAME": box.name,
        })
        r = subprocess.run([shutil.which("bash"), str(HOOK)], env=env,
                           capture_output=True, text=True, timeout=120)
        self.attempts = len((box / "attempts").read_text().split())
        self.interrupts = len((box / "ctrl-c").read_text().split())
        self.out = "%s%s\n--- guest screen\n%s" % (
            r.stdout, r.stderr, (box / "screen").read_text())
        return r.returncode

    def assert_swapped(self, rc):
        self.assertEqual(0, rc, self.out)
        self.assertEqual(NEW, self.libc.read_bytes(), self.out)
        self.assertEqual(0o755, self.libc.stat().st_mode & 0o777)
        self.assertEqual(["libc.so.1"], os.listdir(self.libc.parent))

    def assert_build_fails_with_old_libc(self, rc):
        self.assertTrue(self.libc.exists(), "no libc left\n" + self.out)
        self.assertEqual(OLD, self.libc.read_bytes(), self.out)
        self.assertNotEqual(0, rc, self.out)

    def test_download_works(self):
        self.assert_swapped(self.finalize("ok"))
        self.assertEqual(1, self.attempts)

    def test_download_works_on_the_third_attempt(self):
        self.assert_swapped(self.finalize("nothing", "damaged", "ok"))
        self.assertEqual(3, self.attempts)

    def test_hanging_download_is_interrupted_and_repeated(self):
        self.assert_swapped(self.finalize("hang", "ok"))
        self.assertEqual(1, self.interrupts)

    def test_download_never_works(self):
        rc = self.finalize("nothing", "nothing", "nothing")
        self.assert_build_fails_with_old_libc(rc)
        self.assertEqual(3, self.attempts)

    def test_wrong_checksum_is_not_installed(self):
        rc = self.finalize("damaged", "damaged", "damaged")
        self.assert_build_fails_with_old_libc(rc)

    def test_image_not_mounted(self):
        self.assertNotEqual(0, self.finalize("ok", mounted=False), self.out)

    def test_pool_not_exported(self):
        self.assertNotEqual(0, self.finalize("ok", broken="zpool export"), self.out)

    def test_install_step_fails(self):
        for step in ("unzip", "cp", "cmp", "chmod", "chown", "mv"):
            with self.subTest(step):
                rc = self.finalize("ok", "ok", "ok", broken=step)
                self.assert_build_fails_with_old_libc(rc)

    def test_qemu_does_not_start(self):
        self.assertEqual(1, self.finalize("ok", broken="qemu"), self.out)
        self.assertNotIn("attempt 1", self.out)

    def test_iso_image_or_tool_missing(self):
        for name in ("x.iso", "x.qcow2", "qemu-system-x86_64", "vncdotool"):
            with self.subTest(name):
                self.assertEqual(1, self.finalize("ok", missing=name), self.out)
                self.assertEqual(0, self.attempts)


if __name__ == "__main__":
    unittest.main()
