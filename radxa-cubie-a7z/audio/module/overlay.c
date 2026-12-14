#define pr_fmt(fmt) KBUILD_MODNAME ": " fmt
#include <linux/init.h>
#include <linux/module.h>
#include <linux/of.h>
#include "overlay_blob.h"

static int __init apply_overlay(void)
{
    static int id = -1;
    int ret = of_overlay_fdt_apply(overlay_blob, sizeof(overlay_blob), &id);

    if (ret)
        pr_err("overlay application failed: %d (id %d)\n", ret, id);
    else
        pr_info("applied overlay id %d; reboot to restore original tree\n", id);
    return ret;
}

/* No live teardown of the vendor drivers. Reboot restores the original tree. */
module_init(apply_overlay);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Cubie A7Z runtime device tree overlay");
