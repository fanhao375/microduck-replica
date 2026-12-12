#include <linux/module.h>
#include <linux/init.h>
#include <linux/of.h>
#include "overlay_blob.h"
static int overlay_id = -1;
static int __init hat_twi7_runtime_init(void)
{
    int ret = of_overlay_fdt_apply(overlay_blob, sizeof(overlay_blob), &overlay_id);
    if (ret) {
        pr_err("hat_twi7_runtime: overlay application failed: %d (id %d)\n", ret, overlay_id);
        return ret;
    }
    pr_info("hat_twi7_runtime: applied TWI7 overlay id %d; reboot to restore original tree\n", overlay_id);
    return 0;
}
/* Intentionally no module_exit: avoid live teardown of vendor audio drivers.
 * Reboot restores the original tree; no boot files are changed. */
module_init(hat_twi7_runtime_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Temporary TWI7 overlay diagnostic; persists only until reboot");
