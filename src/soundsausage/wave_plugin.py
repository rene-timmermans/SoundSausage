"""Offline plug-in rendering for one waveform selection, including its decay."""
import numpy as np

from . import storage
from .errors import AudioError
from .filters import number
from .operations import blocks, progress
from .plugins import PluginProcess


def render_selection(document, plugin, tail_seconds, limit=None):
    if not document.selected:
        raise AudioError('Select audio first. Use Ctrl+A to select the entire waveform.')
    start, end = document.selection
    rate = document.sample_rate
    selected = end - start
    tail = round(rate * number(tail_seconds, 0, 60, 'Maximum effect tail'))
    duration = selected + tail
    frames = duration if limit is None else min(duration, limit)
    # A preview may need real input past its endpoint for plug-in lookahead.
    source = document.effect_view(start, min(end, start + frames + 10 * rate))
    channels = source.shape[1]
    result = storage.allocate((frames, channels))
    used = min(selected, frames)
    processor = PluginProcess(plugin, rate)
    try:
        position = 0
        latency = 0
        while position < frames + latency:
            count = min(1024, frames + latency - position)
            stereo = np.zeros((count, 2), dtype=np.float32)
            available = min(count, len(source) - position)
            if available > 0:
                stereo[:available] = source[position:position + available]
            processor.process(stereo)
            reported = processor.info['latency']
            if position and latency != reported:
                raise AudioError('The plug-in processing delay keeps changing.')
            latency = reported
            begin = max(0, position - latency)
            stop = min(frames, position + count - latency)
            if stop > begin:
                output = stereo[begin + latency - position:stop + latency - position]
                if channels == 1:
                    output = output.mean(axis=1, keepdims=True, dtype=np.float64)
                result[begin:stop] = output
                if stop > selected:
                    # Scan the entire allowance: a delayed echo may follow a silent gap.
                    first = max(begin, selected)
                    audible = np.flatnonzero(np.any(np.abs(result[first:stop]) > 1e-6, axis=1))
                    if audible.size:
                        used = first + int(audible[-1]) + 1
            position += count
            progress(position, frames + latency, 'External Plug-in')
    finally:
        processor.close()

    if used > selected:
        # Fade at the chosen cap only, before adding the dry recording.
        if used == duration:
            fade = min(tail, round(rate * 0.01))
            result[used-fade:used] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
        following = document.effect_view(end, min(document.frames, start + used))
        for a, b in blocks(len(following)):
            result[selected+a:selected+b] += following[a:b]
            progress(b, len(following), 'External Plug-in')
    return storage.seal(result[:used])
