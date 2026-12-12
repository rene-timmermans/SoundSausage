"""Waveform plug-in selection, spillover, lookahead and undo share one timeline."""
import unittest
from unittest.mock import patch

import numpy as np

from soundsausage.document import Document
from soundsausage.errors import OperationCancelled
from soundsausage.operations import operation


class DelayedEcho:
    """A two-tap stereo effect with one-block-plus lookahead and a late echo."""
    def __init__(self, settings, rate):
        latency = 1100
        self.info = {'latency': latency}
        self.history = np.zeros((latency + 1200, 2), np.float32)

    def process(self, data):
        stream = np.concatenate((self.history, data))
        self.history[:] = stream[-len(self.history):]
        data[:] = stream[1200:1200+len(data)] * 0.5 + stream[:len(data)] * 0.25
        return data

    def close(self):
        pass


@patch('soundsausage.wave_plugin.PluginProcess', DelayedEcho)
class WavePluginTests(unittest.TestCase):
    def setUp(self):
        self.audio = np.full((3000, 2), 0.1, dtype=np.float32)
        self.doc = Document(self.audio, 1000)
        self.doc.select(500, 700)
        self.settings = dict(plugin={'plugin_id': 'echo'}, tail_seconds=2)

    def test_tail_crosses_silence_and_overlays_following_audio(self):
        expected = self.audio.copy()
        expected[500:700] *= 0.5
        expected[1700:1900] += self.audio[500:700] * 0.25
        preview = self.doc.preview_effect('plugin', **self.settings)
        np.testing.assert_array_equal(preview, expected[500:1900])
        self.assertFalse(self.doc.dirty)
        self.doc.apply('plugin', **self.settings)
        np.testing.assert_array_equal(self.doc.read(), expected)
        self.assertEqual(self.doc.selection, (500, 700))
        self.doc.undo()
        np.testing.assert_array_equal(self.doc.read(), self.audio)
        self.doc.redo()
        np.testing.assert_array_equal(self.doc.read(), expected)

    def test_tail_past_eof_pads_only_the_other_channel_and_repeat_uses_new_selection(self):
        self.doc.select_channels((1,))
        self.doc.apply('plugin', **self.settings)
        self.doc.select(2800, 3000)
        self.doc.repeat()
        self.assertEqual(self.doc.frames, 4200)
        np.testing.assert_array_equal(self.doc.view(3000, 4000), 0)
        np.testing.assert_array_equal(self.doc.view(4000)[:, 1], np.float32(0.025))
        np.testing.assert_array_equal(self.doc.view(3000)[:, 0], 0)
        np.testing.assert_array_equal(self.doc.view(0, 3000)[:, 0], self.audio[:, 0])

    def test_mono_and_zero_tail_still_flush_the_plugin_latency(self):
        doc = Document(self.audio[:, :1], 1000)
        doc.select(2800, 3000)
        doc.apply('plugin', **dict(self.settings, tail_seconds=0))
        self.assertEqual(doc.frames, 3000)
        np.testing.assert_array_equal(doc.view(2800), self.audio[2800:, :1] * 0.5)

    def test_short_preview_and_cancel_preserve_history(self):
        preview = self.doc.preview_effect('plugin', limit=87, **self.settings)
        np.testing.assert_array_equal(preview, self.audio[500:587] * 0.5)
        with operation(lambda *_: False), self.assertRaises(OperationCancelled):
            self.doc.apply('plugin', **self.settings)
        self.assertFalse(self.doc.undo_stack)
        np.testing.assert_array_equal(self.doc.read(), self.audio)
