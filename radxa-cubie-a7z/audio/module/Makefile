# Each DKMS package stages one *_runtime.c and its device tree.
obj-m := $(patsubst %.c,%.o,$(notdir $(wildcard $(src)/*_runtime.c)))

$(obj)/overlay_blob.h: $(src)/overlay.dts $(src)/embed_overlay.py
	dtc -@ -I dts -O dtb -o $(obj)/overlay.dtbo $<
	python3 $(src)/embed_overlay.py $(obj)/overlay.dtbo $@

$(addprefix $(obj)/,$(obj-m)): $(obj)/overlay_blob.h
