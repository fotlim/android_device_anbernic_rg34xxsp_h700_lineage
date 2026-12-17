/*
 * sd171: RG34XX-SP primary Audio HAL -- a REAL tinyalsa output, not the
 * hardware/libhardware/modules/audio stub (which only sleeps in out_write()).
 *
 * android.hardware.audio@5.0-impl calls hw_get_module_by_class("audio",
 * "primary").  ro.hardware.audio.primary=rg34xxsp makes it prefer
 *   /vendor/lib/hw/audio.primary.rg34xxsp.so       (32-bit; the service is 32-bit)
 *   /vendor/lib64/hw/audio.primary.rg34xxsp.so     (64-bit)
 * This module implements the legacy audio_hw_device_t interface and its
 * audio_stream_out.  out_write() sends every caller frame to tinyalsa:
 *   pcm_open(0, 0, PCM_OUT, &cfg) -> pcm_write(pcm, buffer, bytes)
 * with 48 kHz / PCM_16_BIT / 2 channels on card 0, device 0.
 */

#define LOG_TAG "audio_hw_rg34xxsp"

#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <log/log.h>

#include <hardware/audio.h>
#include <hardware/hardware.h>
#include <system/audio.h>
#include <tinyalsa/asoundlib.h>

#define RG_PCM_CARD 0
#define RG_PCM_DEVICE 0
#define RG_SAMPLE_RATE 48000
#define RG_CHANNELS 2
#define RG_PERIOD_SIZE 960 /* 20 ms at 48 kHz */
#define RG_PERIOD_COUNT 4

struct rg_audio_device {
    struct audio_hw_device device;
};

struct rg_stream_out {
    struct audio_stream_out stream;
    pthread_mutex_t lock;
    struct pcm *pcm;
    uint32_t sample_rate;
    audio_channel_mask_t channel_mask;
    audio_format_t format;
    size_t frame_count;
    uint64_t frames_written;
};

/* sd177: headphone route.  WiredAccessoryManager (after
 * config_useDevInputEventForAudioJack=true) turns the H616 codec jack's
 * SW_HEADPHONE_INSERT switch into setDeviceConnectionState; AudioFlinger
 * forwards it as set_parameters("routing=<audio_devices_t>").  The codec has
 * one LINEOUT shared by Speaker (via the PI5 PA) and Headphone; the switch is
 * just Speaker Switch.  No GPIO polling: the kernel jack reports by evdev. */
static pthread_mutex_t rg_route_lock = PTHREAD_MUTEX_INITIALIZER;

static int rg_is_headphone_device(audio_devices_t device)
{
    return (device & (AUDIO_DEVICE_OUT_WIRED_HEADSET |
                      AUDIO_DEVICE_OUT_WIRED_HEADPHONE)) != 0;
}

static void rg_apply_route(int headphone)
{
    struct mixer *mixer;
    struct mixer_ctl *ctl;
    int rc;

    pthread_mutex_lock(&rg_route_lock);
    mixer = mixer_open(RG_PCM_CARD);
    if (mixer == NULL) {
        ALOGE("route: mixer_open failed");
        pthread_mutex_unlock(&rg_route_lock);
        return;
    }
    ctl = mixer_get_ctl_by_name(mixer, "Speaker Switch");
    if (ctl == NULL) {
        ALOGE("route: Speaker Switch control not found");
        mixer_close(mixer);
        pthread_mutex_unlock(&rg_route_lock);
        return;
    }
    rc = mixer_ctl_set_value(ctl, 0, headphone ? 0 : 1);
    ALOGI("route: headphone=%d Speaker Switch=%d rc=%d", headphone, headphone ? 0 : 1, rc);
    mixer_close(mixer);
    pthread_mutex_unlock(&rg_route_lock);
}

static void rg_handle_routing_string(const char *kv_pairs)
{
    const char *p;

    if (kv_pairs == NULL) return;
    p = strstr(kv_pairs, "routing=");
    if (p != NULL) {
        rg_apply_route(rg_is_headphone_device((audio_devices_t)atoi(p + 8)));
    }
}

static uint32_t out_get_sample_rate(const struct audio_stream *stream)
{
    const struct rg_stream_out *out = (const struct rg_stream_out *)stream;
    return out->sample_rate;
}

static int out_set_sample_rate(struct audio_stream *stream, uint32_t rate)
{
    struct rg_stream_out *out = (struct rg_stream_out *)stream;
    if (rate != RG_SAMPLE_RATE) return -EINVAL;
    out->sample_rate = rate;
    return 0;
}

static size_t out_get_buffer_size(const struct audio_stream *stream)
{
    const struct rg_stream_out *out = (const struct rg_stream_out *)stream;
    return out->frame_count * audio_stream_out_frame_size(&out->stream);
}

static audio_channel_mask_t out_get_channels(const struct audio_stream *stream)
{
    const struct rg_stream_out *out = (const struct rg_stream_out *)stream;
    return out->channel_mask;
}

static audio_format_t out_get_format(const struct audio_stream *stream)
{
    const struct rg_stream_out *out = (const struct rg_stream_out *)stream;
    return out->format;
}

static int out_set_format(struct audio_stream *stream, audio_format_t format)
{
    struct rg_stream_out *out = (struct rg_stream_out *)stream;
    if (format != AUDIO_FORMAT_PCM_16_BIT) return -EINVAL;
    out->format = format;
    return 0;
}

static int out_standby(struct audio_stream *stream)
{
    struct rg_stream_out *out = (struct rg_stream_out *)stream;
    pthread_mutex_lock(&out->lock);
    if (out->pcm != NULL) {
        pcm_close(out->pcm);
        out->pcm = NULL;
    }
    pthread_mutex_unlock(&out->lock);
    return 0;
}

static int out_dump(const struct audio_stream *stream, int fd)
{
    const struct rg_stream_out *out = (const struct rg_stream_out *)stream;
    dprintf(fd, "rg34xxsp out: rate=%u channels=%08x format=%d frames=%llu\n",
            out->sample_rate, out->channel_mask, out->format,
            (unsigned long long)out->frames_written);
    return 0;
}

static int out_set_parameters(struct audio_stream *stream, const char *kv_pairs)
{
    (void)stream;
    rg_handle_routing_string(kv_pairs);
    return 0;
}

static char *out_get_parameters(const struct audio_stream *stream, const char *keys)
{
    (void)stream;
    (void)keys;
    return strdup("");
}

static uint32_t out_get_latency(const struct audio_stream_out *stream)
{
    (void)stream;
    return (uint32_t)(RG_PERIOD_SIZE * 1000u / RG_SAMPLE_RATE);
}

static int out_set_volume(struct audio_stream_out *stream, float left, float right)
{
    (void)stream;
    (void)left;
    (void)right;
    return 0;
}

static int rg_setup_pcm(struct rg_stream_out *out)
{
    struct pcm_config config;

    if (out->pcm != NULL) return 0;

    memset(&config, 0, sizeof(config));
    config.channels = RG_CHANNELS;
    config.rate = RG_SAMPLE_RATE;
    config.period_size = RG_PERIOD_SIZE;
    config.period_count = RG_PERIOD_COUNT;
    config.format = PCM_FORMAT_S16_LE;
    config.start_threshold = 0;
    config.stop_threshold = 0;
    config.silence_threshold = 0;

    out->pcm = pcm_open(RG_PCM_CARD, RG_PCM_DEVICE, PCM_OUT | PCM_MONOTONIC, &config);
    if (out->pcm == NULL) {
        ALOGE("out_write: pcm_open(%d,%d,PCM_OUT) returned NULL", RG_PCM_CARD, RG_PCM_DEVICE);
        return -ENOMEM;
    }
    if (!pcm_is_ready(out->pcm)) {
        ALOGE("out_write: pcm_open(%d,%d,PCM_OUT) failed: %s", RG_PCM_CARD, RG_PCM_DEVICE,
              pcm_get_error(out->pcm));
        pcm_close(out->pcm);
        out->pcm = NULL;
        return -ENODEV;
    }
    ALOGI("pcm_open(%d,%d,PCM_OUT) ok: %u Hz %u ch, period %u x %u", RG_PCM_CARD,
          RG_PCM_DEVICE, RG_SAMPLE_RATE, RG_CHANNELS, RG_PERIOD_SIZE, RG_PERIOD_COUNT);
    return 0;
}

static ssize_t out_write(struct audio_stream_out *stream, const void *buffer, size_t bytes)
{
    struct rg_stream_out *out = (struct rg_stream_out *)stream;
    int rc;

    if (stream == NULL || buffer == NULL) return -EINVAL;
    if (bytes == 0) return 0;

    pthread_mutex_lock(&out->lock);
    rc = rg_setup_pcm(out);
    if (rc == 0) rc = pcm_write(out->pcm, buffer, (unsigned int)bytes);
    if (rc == 0) out->frames_written += bytes / audio_stream_out_frame_size(stream);
    pthread_mutex_unlock(&out->lock);

    if (rc != 0) {
        ALOGE("out_write: pcm_write failed: %d (%s)", rc,
              out->pcm != NULL ? pcm_get_error(out->pcm) : "pcm is NULL");
        return rc < 0 ? rc : -EIO;
    }
    return (ssize_t)bytes;
}

static int out_get_render_position(const struct audio_stream_out *stream,
                                   uint32_t *dsp_frames)
{
    const struct rg_stream_out *out = (const struct rg_stream_out *)stream;
    if (dsp_frames == NULL) return -EINVAL;
    *dsp_frames = (uint32_t)out->frames_written;
    return 0;
}

static int out_get_next_write_timestamp(const struct audio_stream_out *stream,
                                        int64_t *timestamp)
{
    (void)stream;
    if (timestamp == NULL) return -EINVAL;
    *timestamp = 0;
    return 0;
}

static int out_add_audio_effect(const struct audio_stream *stream, effect_handle_t effect)
{
    (void)stream;
    (void)effect;
    return 0;
}

static int out_remove_audio_effect(const struct audio_stream *stream, effect_handle_t effect)
{
    (void)stream;
    (void)effect;
    return 0;
}

static audio_devices_t out_get_device(const struct audio_stream *stream)
{
    (void)stream;
    return AUDIO_DEVICE_OUT_SPEAKER;
}

static int out_set_device(struct audio_stream *stream, audio_devices_t device)
{
    (void)stream;
    rg_apply_route(rg_is_headphone_device(device));
    return 0;
}

static int adev_open_output_stream(struct audio_hw_device *dev, audio_io_handle_t handle,
                                   audio_devices_t devices, audio_output_flags_t flags,
                                   struct audio_config *config,
                                   struct audio_stream_out **stream_out, const char *address)
{
    struct rg_stream_out *out;

    (void)dev;
    (void)handle;
    (void)devices;
    (void)flags;
    (void)address;

    if (stream_out == NULL) return -EINVAL;
    *stream_out = NULL;
    if (config == NULL) return -EINVAL;

    if (config->sample_rate == 0) config->sample_rate = RG_SAMPLE_RATE;
    if (config->channel_mask == AUDIO_CHANNEL_NONE) config->channel_mask = AUDIO_CHANNEL_OUT_STEREO;
    if (config->format == AUDIO_FORMAT_DEFAULT) config->format = AUDIO_FORMAT_PCM_16_BIT;
    if (config->sample_rate != RG_SAMPLE_RATE ||
        config->channel_mask != AUDIO_CHANNEL_OUT_STEREO ||
        config->format != AUDIO_FORMAT_PCM_16_BIT) {
        ALOGE("open_output_stream: unsupported config %u Hz mask %08x fmt %d", config->sample_rate,
              config->channel_mask, config->format);
        config->sample_rate = RG_SAMPLE_RATE;
        config->channel_mask = AUDIO_CHANNEL_OUT_STEREO;
        config->format = AUDIO_FORMAT_PCM_16_BIT;
        return -EINVAL;
    }
    if (config->frame_count == 0) config->frame_count = RG_PERIOD_SIZE;

    out = (struct rg_stream_out *)calloc(1, sizeof(*out));
    if (out == NULL) return -ENOMEM;
    pthread_mutex_init(&out->lock, NULL);
    out->sample_rate = config->sample_rate;
    out->channel_mask = config->channel_mask;
    out->format = config->format;
    out->frame_count = config->frame_count;

    out->stream.common.get_sample_rate = out_get_sample_rate;
    out->stream.common.set_sample_rate = out_set_sample_rate;
    out->stream.common.get_buffer_size = out_get_buffer_size;
    out->stream.common.get_channels = out_get_channels;
    out->stream.common.get_format = out_get_format;
    out->stream.common.set_format = out_set_format;
    out->stream.common.standby = out_standby;
    out->stream.common.dump = out_dump;
    out->stream.common.get_device = out_get_device;
    out->stream.common.set_device = out_set_device;
    out->stream.common.set_parameters = out_set_parameters;
    out->stream.common.get_parameters = out_get_parameters;
    out->stream.common.add_audio_effect = out_add_audio_effect;
    out->stream.common.remove_audio_effect = out_remove_audio_effect;
    out->stream.get_latency = out_get_latency;
    out->stream.set_volume = out_set_volume;
    out->stream.write = out_write;
    out->stream.get_render_position = out_get_render_position;
    out->stream.get_next_write_timestamp = out_get_next_write_timestamp;

    ALOGI("open_output_stream: %u Hz mask %08x fmt %d frames %zu", out->sample_rate,
          out->channel_mask, out->format, out->frame_count);
    *stream_out = &out->stream;
    return 0;
}

static void adev_close_output_stream(struct audio_hw_device *dev, struct audio_stream_out *stream)
{
    struct rg_stream_out *out = (struct rg_stream_out *)stream;
    (void)dev;
    if (out == NULL) return;
    pthread_mutex_lock(&out->lock);
    if (out->pcm != NULL) {
        pcm_close(out->pcm);
        out->pcm = NULL;
    }
    pthread_mutex_unlock(&out->lock);
    pthread_mutex_destroy(&out->lock);
    free(out);
}

static int adev_set_parameters(struct audio_hw_device *dev, const char *kv_pairs)
{
    (void)dev;
    rg_handle_routing_string(kv_pairs);
    return 0;
}

static char *adev_get_parameters(const struct audio_hw_device *dev, const char *keys)
{
    (void)dev;
    (void)keys;
    return strdup("");
}

static int adev_init_check(const struct audio_hw_device *dev)
{
    (void)dev;
    return 0;
}

static int adev_set_voice_volume(struct audio_hw_device *dev, float volume)
{
    (void)dev;
    (void)volume;
    return 0;
}

static int adev_set_master_volume(struct audio_hw_device *dev, float volume)
{
    (void)dev;
    (void)volume;
    return 0;
}

static int adev_get_master_volume(struct audio_hw_device *dev, float *volume)
{
    (void)dev;
    if (volume == NULL) return -EINVAL;
    *volume = 1.0f;
    return 0;
}

static int adev_set_master_mute(struct audio_hw_device *dev, bool muted)
{
    (void)dev;
    (void)muted;
    return 0;
}

static int adev_get_master_mute(struct audio_hw_device *dev, bool *muted)
{
    (void)dev;
    if (muted == NULL) return -EINVAL;
    *muted = false;
    return 0;
}

static int adev_set_mode(struct audio_hw_device *dev, audio_mode_t mode)
{
    (void)dev;
    (void)mode;
    return 0;
}

static int adev_set_mic_mute(struct audio_hw_device *dev, bool state)
{
    (void)dev;
    (void)state;
    return 0;
}

static int adev_get_mic_mute(const struct audio_hw_device *dev, bool *state)
{
    (void)dev;
    if (state == NULL) return -EINVAL;
    *state = false;
    return 0;
}

static size_t adev_get_input_buffer_size(const struct audio_hw_device *dev,
                                         const struct audio_config *config)
{
    (void)dev;
    (void)config;
    return 0;
}

static int adev_open_input_stream(struct audio_hw_device *dev, audio_io_handle_t handle,
                                  audio_devices_t devices, struct audio_config *config,
                                  struct audio_stream_in **stream_in,
                                  audio_input_flags_t flags, const char *address,
                                  audio_source_t source)
{
    (void)dev;
    (void)handle;
    (void)devices;
    (void)config;
    (void)flags;
    (void)address;
    (void)source;
    if (stream_in != NULL) *stream_in = NULL;
    return -ENOSYS;
}

static void adev_close_input_stream(struct audio_hw_device *dev, struct audio_stream_in *stream_in)
{
    (void)dev;
    (void)stream_in;
}

static int adev_dump(const struct audio_hw_device *dev, int fd)
{
    (void)dev;
    (void)fd;
    return 0;
}

static uint32_t adev_get_supported_devices(const struct audio_hw_device *dev)
{
    (void)dev;
    return AUDIO_DEVICE_OUT_SPEAKER | AUDIO_DEVICE_OUT_WIRED_HEADSET |
           AUDIO_DEVICE_OUT_WIRED_HEADPHONE;
}

static int adev_get_audio_port(struct audio_hw_device *dev, struct audio_port *port)
{
    (void)dev;
    (void)port;
    return -ENOSYS;
}

static int adev_set_audio_port_config(struct audio_hw_device *dev,
                                      const struct audio_port_config *config)
{
    (void)dev;
    (void)config;
    return -ENOSYS;
}

static int adev_close(struct hw_device_t *device)
{
    free(device);
    return 0;
}

static int adev_open(const struct hw_module_t *module, const char *name,
                     struct hw_device_t **device)
{
    struct rg_audio_device *adev;

    if (name == NULL || strcmp(name, AUDIO_HARDWARE_INTERFACE) != 0) return -EINVAL;

    adev = (struct rg_audio_device *)calloc(1, sizeof(*adev));
    if (adev == NULL) return -ENOMEM;

    adev->device.common.tag = HARDWARE_DEVICE_TAG;
    adev->device.common.version = AUDIO_DEVICE_API_VERSION_2_0;
    adev->device.common.module = (struct hw_module_t *)module;
    adev->device.common.close = adev_close;

    adev->device.get_supported_devices = adev_get_supported_devices;
    adev->device.init_check = adev_init_check;
    adev->device.set_voice_volume = adev_set_voice_volume;
    adev->device.set_master_volume = adev_set_master_volume;
    adev->device.get_master_volume = adev_get_master_volume;
    adev->device.set_mode = adev_set_mode;
    adev->device.set_mic_mute = adev_set_mic_mute;
    adev->device.get_mic_mute = adev_get_mic_mute;
    adev->device.set_parameters = adev_set_parameters;
    adev->device.get_parameters = adev_get_parameters;
    adev->device.get_input_buffer_size = adev_get_input_buffer_size;
    adev->device.open_output_stream = adev_open_output_stream;
    adev->device.close_output_stream = adev_close_output_stream;
    adev->device.open_input_stream = adev_open_input_stream;
    adev->device.close_input_stream = adev_close_input_stream;
    adev->device.dump = adev_dump;
    adev->device.set_master_mute = adev_set_master_mute;
    adev->device.get_master_mute = adev_get_master_mute;
    adev->device.get_audio_port = adev_get_audio_port;
    adev->device.set_audio_port_config = adev_set_audio_port_config;

    *device = &adev->device.common;
    return 0;
}

static struct hw_module_methods_t rg_module_methods = {
    .open = adev_open,
};

struct audio_module HAL_MODULE_INFO_SYM = {
    .common = {
        .tag = HARDWARE_MODULE_TAG,
        .module_api_version = AUDIO_MODULE_API_VERSION_0_1,
        .hal_api_version = HARDWARE_HAL_API_VERSION,
        .id = AUDIO_HARDWARE_MODULE_ID,
        .name = "RG34XX-SP primary Audio HAL",
        .author = "dsh",
        .methods = &rg_module_methods,
    },
};
