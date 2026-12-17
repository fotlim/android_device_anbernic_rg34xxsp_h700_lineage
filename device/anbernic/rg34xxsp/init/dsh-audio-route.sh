#!/system/bin/sh
# sd171: early speaker route init (same values as the snapshot diag block)
{
  echo "== dsh audio route $(date) =="
  tinymix -D 0 "DAC Playback Switch" 1 1
  tinymix -D 0 "DAC Reversed Playback Switch" 0 0
  tinymix -D 0 "DAC Playback Volume" 63
  tinymix -D 0 "Line Out Playback Switch" 1 1
  tinymix -D 0 "Line Out Playback Volume" 31
  tinymix -D 0 "Line Out Source Playback Route" Stereo
  tinymix -D 0 "Speaker Switch" 1
  tinymix -D 0
} > /metadata/dsh/audio-route.log 2>&1
