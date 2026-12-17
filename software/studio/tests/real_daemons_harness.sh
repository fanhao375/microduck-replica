#!/bin/sh
# Run the companion-driver installer's daemon messages against the REAL robotd / padd / mediad programs.
#
# WSL (or any x86-64 Linux) as root, with qemu-aarch64 (user mode). The public 1104 card image is the root
# filesystem: loop-mounted read-only (noload), every write goes to a throw-away overlay under /tmp, so the
# image file is never modified. The chroot gets a private /dev (no host /dev/ttyS2: WSL has its own, which
# must never stand in for the servo bus); "pty" runs symlink a silent pseudo-terminal as /dev/ttyS2.
#
# usage: sh real_daemons_harness.sh <image.img> <studio dir> <programs file> <log file>
#   <studio dir>      a root-owned copy of software/studio (the code under test: tests/test_real_daemons.py
#                     loads deploy/microduck-helper, deploy/native_update.py, deploy/controller_bundle.py)
#   <programs file>   one program per line, '#' comments allowed:
#                       robotd <label> <api> <path|image> <padd label|->
#                       padd   <label> -     <path|image>
#                       mediad <label> <api> <path|image>   (a label containing "green": a mediad that accepts
#                                                             media.laser's `color`, control.66 on)
#                     "image" = the copy already on the 1104 image. A robotd line naming a padd label runs that
#                     padd next to the robotd in motion mode and probes its mapping socket (a padd label containing
#                     "keys": the padd that reads pad-keys.json (control.68 on) — its key settings are exercised too).
#
# What is real: the programs, their IPC sockets, the request bytes (sent by the installer's own functions),
# `robotd deployment-info` (run inside the image with the helper's minimal environment).
# What is not: no servos and no IMU, so robotd stays in waiting_for_bus and the motion / commissioning gate can
# only be shown to read the real report and refuse at its first check; systemd units and /proc process identity
# (under qemu /proc/<pid>/exe is qemu itself) are stubbed in the test; Studio's update.sock and duck-echo's
# control.sock are our own Python services and are not started here.
set -u
IMG=$1; STUDIO=$2; PROGRAMS=$3; LOG=$4
exec > "$LOG" 2>&1
PY=${PY:-/opt/microduck-test-python313-20261104/bin/python3.13}
R=/mnt/real-daemons-root
LOW=/mnt/real-daemons-image
OV=/tmp/real-daemons-overlay
BINFMT=/proc/sys/fs/binfmt_misc/microduck-real-aarch64
OWN_BINFMT=0
LOOP=
D=/opt/robot/feetech-ft5-r5
ORT=$D/onnxruntime/libonnxruntime.so.1.28.0
FAILED=0
cd /

kill_inside() {
  for sig in TERM KILL; do
    for p in /proc/[0-9]*; do
      case "$(readlink "$p/root" 2>/dev/null)" in "$R"*) kill -$sig "${p#/proc/}" 2>/dev/null;; esac
    done
    sleep 1
  done
}
cleanup() {
  echo "===== cleanup"
  kill_inside
  for m in "$R/run" "$R/dev/pts" "$R/dev" "$R/proc" "$R/sys" "$R/usr/lib/x86_64-linux-gnu" "$R/lib64"; do
    mountpoint -q "$m" 2>/dev/null && { umount "$m" || umount -l "$m"; }
  done
  mountpoint -q "$R" 2>/dev/null && umount "$R"
  mountpoint -q "$LOW" 2>/dev/null && umount "$LOW"
  [ -n "$LOOP" ] && losetup -d "$LOOP" 2>/dev/null
  [ "$OWN_BINFMT" = 1 ] && [ -e "$BINFMT" ] && echo -1 > "$BINFMT"
  rm -rf "$OV"
  echo "loops on the image left: $(losetup -a | grep -c "$(basename "$IMG")")"
  echo "mounts left: $(mount | grep -c -e real-daemons-root -e real-daemons-image)"
  echo "RESULT: $([ "$FAILED" = 0 ] && echo ALL-PASSED || echo "FAILED=$FAILED")"
}
trap cleanup EXIT

setup() {
  [ -f "$IMG" ] || { echo "image missing: $IMG"; return 1; }
  LOOP=$(losetup -f --show -r -P "$IMG") || return 1
  sleep 1
  mkdir -p "$LOW" "$R" "$OV/up" "$OV/work"
  mount -o ro,noload "${LOOP}p1" "$LOW" || return 1
  mount -t overlay overlay -o "lowerdir=$LOW,upperdir=$OV/up,workdir=$OV/work" "$R" || return 1
  # qemu-aarch64 from the distribution is dynamically linked: binfmt's F flag opens it at registration, but its
  # x86-64 loader and libraries must still be found inside the chroot.
  mkdir -p "$R/usr/lib/x86_64-linux-gnu" "$R/lib64"
  mount --bind /usr/lib/x86_64-linux-gnu "$R/usr/lib/x86_64-linux-gnu" || return 1
  mount --bind /usr/lib64 "$R/lib64" || return 1
  mount -t proc proc "$R/proc" || return 1
  mount -t sysfs -o ro sysfs "$R/sys" || return 1
  mount -t tmpfs -o mode=755 devtmp "$R/dev" || return 1
  for n in "null 1 3" "zero 1 5" "random 1 8" "urandom 1 9" "tty 5 0"; do
    set -- $n; mknod -m 666 "$R/dev/$1" c "$2" "$3"
  done
  mkdir -p "$R/dev/pts" "$R/dev/shm"
  mount -t devpts -o newinstance,ptmxmode=0666,mode=620 devpts "$R/dev/pts" || return 1
  ln -s pts/ptmx "$R/dev/ptmx"
  mount -t tmpfs tmpfs "$R/run" || return 1
  mkdir -p "$R/run/padd" "$R/run/mediad" "$R/run/lock"
  if [ ! -e "$BINFMT" ]; then
    printf '%s' ':microduck-real-aarch64:M::\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x02\x00\xb7\x00:\xff\xff\xff\xff\xff\xff\xff\x00\xff\xff\xff\xff\xff\xff\xff\xff\xfe\xff\xff\xff:/usr/bin/qemu-aarch64:F' \
      > /proc/sys/fs/binfmt_misc/register || return 1
    OWN_BINFMT=1
  fi
  cat > "$R/root/ptyhold.py" <<'EOF'
"""A pseudo-terminal as /dev/ttyS2 that never answers like a servo; drains what the daemon writes."""
import os, select
master, slave = os.openpty()
try: os.unlink("/dev/ttyS2")
except FileNotFoundError: pass
os.symlink(os.ttyname(slave), "/dev/ttyS2")
open("/run/pty-ready", "w").write(os.ttyname(slave) + "\n")
total = 0
while True:
    r, _, _ = select.select([master], [], [], 1.0)
    if r:
        try: total += len(os.read(master, 65536))
        except OSError: pass
        open("/run/pty-bytes", "w").write("%d\n" % total)
EOF
  return 0
}

ENVI="/usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 HOME=/root"
sec() { echo; echo "===== $*"; }
wait_for() { i=0; while [ $i -lt "$2" ]; do [ -e "$R$1" ] && return 0; sleep 1; i=$((i+1)); done; return 1; }
stop() { [ -n "$1" ] && kill -TERM "$1" 2>/dev/null; sleep 3; kill -KILL "$1" 2>/dev/null; wait "$1" 2>/dev/null; }
place() { # source(path|image) destination-on-card
  if [ "$1" = image ]; then cp -a "$LOW$2" "$R$2"; else install -m 0755 "$1" "$R$2"; fi
  echo "$2 <- $1 ($(sha256sum < "$R$2" | cut -c1-64))"
}
run_tests() { # env assignments...
  echo "--- tests.test_real_daemons ($*)"
  ( cd "$STUDIO" && env MICRODUCK_REAL_ROOT="$R" PYTHONDONTWRITEBYTECODE=1 "$@" timeout -k 5 600 "$PY" -m unittest -v tests.test_real_daemons 2>&1 )
  rc=$?
  echo "--- unittest exit $rc"
  [ $rc = 0 ] || FAILED=$((FAILED+1))
}

PTY=
pty_on() { rm -f "$R/run/pty-ready" "$R/run/pty-bytes"; chroot "$R" $ENVI /usr/bin/python3 -I /root/ptyhold.py & PTY=$!
  wait_for /run/pty-ready 30 && echo "silent pty as /dev/ttyS2 -> $(readlink "$R/dev/ttyS2")" || echo "PTY HELPER DID NOT COME UP"; }
pty_off() { [ -f "$R/run/pty-bytes" ] && echo "bytes robotd wrote to the silent bus: $(cat "$R/run/pty-bytes")"; stop "$PTY"; PTY=; rm -f "$R/dev/ttyS2"; }

RD=
robotd_up() { # log-tag extra-args...
  tag=$1; shift
  rm -f "$R/run/robotd.sock"
  chroot "$R" $ENVI ORT_DYLIB_PATH=$ORT RUST_LOG=info $D/robotd --socket /run/robotd.sock \
    --params /etc/robot/feetech-ft5/robotd.toml --port /dev/ttyS2 "$@" > "$OV/robotd-$tag.log" 2>&1 &
  RD=$!
  if wait_for /run/robotd.sock 120; then echo "robotd socket up ($tag)"; else echo "NO robotd SOCKET within 120 s ($tag)"; fi
  sleep 6
}
robotd_down() {
  kill -0 "$RD" 2>/dev/null && echo "robotd still running before stop: yes" || echo "robotd still running before stop: NO (exited)"
  stop "$RD"; RD=
  echo "--- robotd log ($1): $(wc -l < "$OV/robotd-$1.log") lines; first 12 and last 8 (colour codes stripped)"
  sed 's/\x1b\[[0-9;]*m//g' "$OV/robotd-$1.log" | head -12; echo "  ..."; sed 's/\x1b\[[0-9;]*m//g' "$OV/robotd-$1.log" | tail -8
}

padd_source() { awk -v l="$1" '$1=="padd" && $2==l {print $4}' "$PROGRAMS" | tr -d '\r'; }

setup || { echo "SETUP FAILED"; FAILED=1; exit 1; }
echo "image $IMG (loop $LOOP, read-only, noload); overlay $OV; python $($PY --version 2>&1); qemu $(qemu-aarch64 --version | head -1)"
echo "programs on the image: $(cd "$LOW$D" && sha256sum robotd padd mediad | cut -c1-16 | tr '\n' ' ')"

# (not a pipeline: the loop must run in this shell so FAILED counts reach the summary)
grep -v '^[[:space:]]*#' "$PROGRAMS" | tr -d '\r' > "$OV/programs"
while read -r kind label api source padd <&3; do
  [ -n "$kind" ] || continue
  case "$kind" in
  robotd)
    sec "robotd $label (api $api)"
    kill_inside
    place "$source" "$D/robotd"
    sha=$(sha256sum < "$R$D/robotd" | cut -c1-64)
    echo "\$ robotd --version: $(chroot "$R" $ENVI $D/robotd --version 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | tail -1)"
    robotd_up "$label-commissioning" --commissioning
    run_tests REAL_ROBOTD_LABEL="$label" REAL_ROBOTD_SHA="$sha" REAL_ROBOTD_API="$api" REAL_MODE=commissioning
    robotd_down "$label-commissioning"
    pty_on
    robotd_up "$label-motion"
    PADD_ENV=
    PD=
    if [ "${padd:--}" != "-" ]; then
      place "$(padd_source "$padd")" "$D/padd"
      rm -f "$R/run/padd/"*
      chroot "$R" $ENVI RUST_LOG=info $D/padd --socket /run/robotd.sock --config /etc/robot/feetech-ft5/robotd.toml \
        --max-head 2.5 --input-settings /etc/robot/feetech-ft5/pad-settings.json > "$OV/padd-$label.log" 2>&1 &
      PD=$!
      KEYS=0; case "$padd" in *keys*) KEYS=1;; esac      # a padd label with "keys" = the padd with key settings (control.68 on)
      if wait_for /run/padd/mapping.sock 90; then echo "padd $padd mapping.sock up"; sleep 4; PADD_ENV="REAL_PADD=1 REAL_PADD_KEYS=$KEYS"
      else echo "NO padd mapping.sock within 90 s"; FAILED=$((FAILED+1)); fi
    fi
    run_tests REAL_ROBOTD_LABEL="$label" REAL_ROBOTD_SHA="$sha" REAL_ROBOTD_API="$api" REAL_MODE=motion $PADD_ENV
    if [ -n "$PD" ]; then
      stop "$PD"; echo "--- padd log ($padd next to $label), last 10 lines"; sed 's/\x1b\[[0-9;]*m//g' "$OV/padd-$label.log" | tail -10
    fi
    robotd_down "$label-motion"
    pty_off
    ;;
  mediad)
    sec "mediad $label (api $api)"
    kill_inside
    place "$source" "$D/mediad"
    rm -f "$R/run/mediad/"*
    before=$(ss -ltnH 2>/dev/null | grep -c ':8443 ')
    chroot "$R" $ENVI GST_PLUGIN_PATH=/usr/local/lib/gstreamer-1.0 ORT_DYLIB_PATH=$ORT RUST_LOG=info $D/mediad \
      > "$OV/mediad-$label.log" 2>&1 &
    MD=$!
    if wait_for /run/mediad/media.sock 120; then echo "media.sock up"; else echo "NO media.sock within 120 s"; FAILED=$((FAILED+1)); fi
    sleep 8
    after=$(ss -ltnH 2>/dev/null | grep -c ':8443 ')
    echo "port 8443 listeners before/after start: $before/$after"
    SIG=0; [ "$before" = 0 ] && [ "$after" != 0 ] && SIG=1
    GREEN=0; case "$label" in *green*) GREEN=1;; esac      # a label with "green" = a mediad that knows [laser] color
    run_tests REAL_ROBOTD_LABEL="$label" REAL_MODE=media REAL_MEDIA_API="$api" REAL_MEDIA_SIGNALING=$SIG REAL_MEDIA_GREEN=$GREEN
    kill -0 "$MD" 2>/dev/null && echo "mediad still running before stop: yes" || echo "mediad still running before stop: NO (exited)"
    stop "$MD"
    echo "--- mediad log ($label), last 12 lines"; sed 's/\x1b\[[0-9;]*m//g' "$OV/mediad-$label.log" | tail -12
    ;;
  padd) ;;
  *) echo "unknown line: $kind $label";;
  esac
done 3< "$OV/programs"
