obj-m += hat_twi7_runtime.o

# Works both from DKMS and an unprivileged out-of-tree build.
$(obj)/overlay_blob.h: $(src)/hat_twi7.dts $(src)/embed_overlay.py
	dtc -@ -I dts -O dtb -o $(obj)/hat_twi7.dtbo $<
	python3 $(src)/embed_overlay.py $(obj)/hat_twi7.dtbo $@

$(obj)/hat_twi7_runtime.o: $(obj)/overlay_blob.h
