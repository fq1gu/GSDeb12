#!/sbin/sh
set -eu
cd /tmp/gs12
export PATH=/tmp/gs12:/sbin:/system/bin
export LC_ALL=C MKE2FS_CONFIG=/tmp/gs12/mke2fs.conf
unset LD_PRELOAD
tool() {
 exe=$1
 shift
 /tmp/gs12/ld-linux-armhf.so.3 --library-path /tmp/gs12 "/tmp/gs12/$exe" "$@"
}
dev=/dev/block/mmcblk1p1
sd=/sys/class/block/mmcblk1
mountpoint=/tmp/gs12/card
check() {
 test "$(cat "$sd/device/type")" = SD
 test "$(cat "$sd/device/cid")" = "$2"
 test "$(cat "${sd}p1/dev")" = 179:97
 test "$(cat "${sd}p1/size")" = "$3"
 test "$(cat "${sd}p1/start")" = "$4"
 test -b "$dev"
 test ! -L "$dev"
 level=$(cat /sys/class/power_supply/battery/capacity)
 test "$level" -ge 50 && test "$level" -le 100 || exit 35
}
free_card() {
 if grep -q ' 179:97 ' /proc/self/mountinfo; then echo "Unmount Micro SD in TWRP first";exit 1;fi
}
format_ext() {
 tool mke2fs -t ext4 -F -b 4096 -i 32768 -m 1 -L GSDEB12 -E nodiscard,lazy_itable_init=1,lazy_journal_init=1 -O '^64bit,^metadata_csum,^metadata_csum_seed,^orphan_file,^fast_commit' "$1"
}
case "$1" in
test)
 chmod 755 ld-linux-armhf.so.3
 tool tar --version
 tool gzip --version
 dd if=/dev/zero of=test.img bs=1024 count=1 seek=24575
 format_ext test.img
 tool e2fsck -fn test.img
 rm test.img
 mkdir testroot
 tool gzip -nc probe.tar > test.gz
 tool gzip -dc test.gz | tool tar -xpf - --numeric-owner --same-owner -C testroot
 tool gzip -dc test.gz | tool tar --compare -f - --numeric-owner -C testroot
 echo TOOLS_OK
 ;;
format)
 check "$@"
 free_card
 test ! -e active
 mkdir card
 echo "$2" > active
 check "$@"
 free_card
 format_ext "$dev"
 sync
 mount -t ext4 -o nosuid,nodev,noexec "$dev" "$mountpoint"
 grep -q " 179:97 / $mountpoint rw," /proc/self/mountinfo
 mkdir card/root card/files
 chown 25002:25002 card/files
 echo FORMATTED
 ;;
unpack)
 trap 'echo FAILED >status' EXIT
 check "$@"
 test "$(cat active)" = "$2"
 grep -q " 179:97 / $mountpoint rw," /proc/self/mountinfo
 test "${#6}" -eq 64
 case "$6" in *[!0-9a-f]*) exit 37 ;; esac
 echo CHECKING >status
 sync
 test "$(sha256sum card/source.gz | cut -d" " -f1)" = "$5"
 echo EXTRACTING >status
 tool gzip -t card/source.gz
 tool gzip -dc card/source.gz | tool tar -xpf - --numeric-owner --same-owner -C card/root
 sync
 echo COMPARING >status
 tool gzip -dc card/source.gz | tool tar --compare -f - --numeric-owner -C card/root
 # noexec here. tar --compare checks modes; install.py verifies -x after remount.
 test -s card/root/usr/local/bin/gs-direct-start
 test -f card/root/etc/gsdeb/ota.pub
 test -u card/root/usr/bin/sudo
 # Personalize only after comparing the clean filesystem with the signed-off archive.
 test -s card/root/usr/local/bin/gs-usb.py
 test -s card/root/usr/local/bin/gs_keys.py
 pub=card/root/etc/gsdeb/usb-host.hex
 test ! -L "$pub" && test ! -e "$pub" || exit 38
 (umask 077; set -C; echo "$6" > "$pub")
 chown 0:0 "$pub"
 chmod 600 "$pub"
 test "$(cat "$pub")" = "$6"
 rm card/source.gz
 echo 120003 >card/gsdeb12-ready
 sync
 umount "$mountpoint"
 echo FILESYSTEM >status
 tool e2fsck -fn "$dev"
 trap - EXIT
 echo "$5" >archive.sha256
 echo READY >status
 ;;
*) exit 1;;
esac
