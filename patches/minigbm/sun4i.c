/*
 * Copyright 2026 The LineageOS RG34XXSP port.
 *
 * Use of this source code is governed by a BSD-style license that can be
 * found in the LICENSE file.
 */

/*
 * Allwinner sun4i/sun8i/sun50i display engine ("sun4i-drm").
 *
 * This backend exists because the display controller is the only DRM device on
 * this SoC that owns memory the display engine can scan out: it is a
 * DRM_GEM_DMA driver, so DRM_IOCTL_MODE_CREATE_DUMB hands back a physically
 * contiguous buffer that can be exported as a dma-buf and imported by anyone
 * else on the system.  The Mali GPU (panfrost) is a render-only node with
 * shmem-backed objects and no dumb buffer support.
 */

#include <errno.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <xf86drm.h>

#include "drv_priv.h"
#include "helpers.h"
#include "util.h"

/*
 * The display engine handles the usual RGB formats; the frontend/backend pair
 * additionally does YUV, which is what the video decoder hands to the composer.
 */
static const uint32_t scanout_render_formats[] = {
	DRM_FORMAT_ARGB8888, DRM_FORMAT_XRGB8888, DRM_FORMAT_ABGR8888,
	DRM_FORMAT_XBGR8888, DRM_FORMAT_RGB565,   DRM_FORMAT_BGR565,
};

static const uint32_t texture_only_formats[] = {
	DRM_FORMAT_R8, DRM_FORMAT_NV12, DRM_FORMAT_NV21, DRM_FORMAT_YVU420,
	DRM_FORMAT_YVU420_ANDROID,
};

static int sun4i_init(struct driver *drv)
{
	drv_add_combinations(drv, scanout_render_formats, ARRAY_SIZE(scanout_render_formats),
			     &LINEAR_METADATA, BO_USE_RENDER_MASK | BO_USE_SCANOUT);

	drv_add_combinations(drv, texture_only_formats, ARRAY_SIZE(texture_only_formats),
			     &LINEAR_METADATA, BO_USE_TEXTURE_MASK);

	return drv_modify_linear_combinations(drv);
}

static uint32_t sun4i_resolve_format(struct driver *drv, uint32_t format, uint64_t flags)
{
	switch (format) {
	case DRM_FORMAT_FLEX_IMPLEMENTATION_DEFINED:
		/* Same workaround the other software-ish backends carry. */
		return DRM_FORMAT_XBGR8888;
	case DRM_FORMAT_FLEX_YCbCr_420_888:
		return DRM_FORMAT_YVU420;
	default:
		return format;
	}
}

/*
 * drv_dumb_bo_create() asks the kernel for a dumb buffer, which for this driver
 * is drm_sun4i_gem_dumb_create(): it aligns the pitch to 2 (the frontend only
 * takes even pitches for YUV) and allocates a contiguous DMA object.
 *
 * BUT the Mali-G31 panfrost driver (arch >= 7) refuses to import a dma-buf
 * whose row stride is not aligned to format_minimum_alignment(), which is 64
 * bytes for RGB (see mesa src/panfrost/lib/pan_layout.c).  A 2-aligned dumb
 * pitch fails that check for any width that is not a multiple of 16 px (32bpp)
 * or 32 px (16bpp), producing:
 *     MESA: panfrost: rejecting image due to unsupported offset or stride alignment
 * and every HWUI/RenderEngine EGLImage import of such a layer fails (black
 * dialogs, Apps crash, GPU composition falls back).  So allocate the dumb
 * buffer wide enough that the kernel-computed pitch is 64-byte aligned, while
 * leaving bo->meta.width at the requested width (drv.c already set it); only
 * the stride/pitch grows.
 */
static int sun4i_bo_create(struct bo *bo, uint32_t width, uint32_t height,
			   uint32_t format, uint64_t use_flags)
{
	uint32_t aligned_width = width;

	switch (format) {
	case DRM_FORMAT_ARGB8888:
	case DRM_FORMAT_XRGB8888:
	case DRM_FORMAT_ABGR8888:
	case DRM_FORMAT_XBGR8888:
	case DRM_FORMAT_RGBA8888:
	case DRM_FORMAT_BGRA8888:
		/* 32 bpp: pitch = width*4 must be 64B aligned -> width % 16 == 0 */
		aligned_width = ALIGN(width, 16);
		break;
	case DRM_FORMAT_RGB565:
	case DRM_FORMAT_BGR565:
		/* 16 bpp: pitch = width*2 must be 64B aligned -> width % 32 == 0 */
		aligned_width = ALIGN(width, 32);
		break;
	default:
		break;
	}

	return drv_dumb_bo_create(bo, aligned_width, height, format, use_flags);
}

const struct backend backend_sun4i = {
	.name = "sun4i-drm",
	.init = sun4i_init,
	.bo_create = sun4i_bo_create,
	.bo_destroy = drv_dumb_bo_destroy,
	.bo_import = drv_prime_bo_import,
	.bo_map = drv_dumb_bo_map,
	.bo_unmap = drv_bo_munmap,
	.resolve_format = sun4i_resolve_format,
};
