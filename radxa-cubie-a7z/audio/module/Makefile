obj-m += i2s0_runtime.o

# Works both from DKMS and an unprivileged out-of-tree build.
$(obj)/overlay_blob.h: $(src)/i2s0-runtime-minimal.dts $(src)/embed_overlay.py
	dtc -@ -I dts -O dtb -o $(obj)/i2s0-runtime-minimal.dtbo $<
	python3 $(src)/embed_overlay.py $(obj)/i2s0-runtime-minimal.dtbo $@

$(obj)/i2s0_runtime.o: $(obj)/overlay_blob.h
