# SoundSausage

[Nederlands](README.md) · **English**

<img src="src/soundsausage/assets/soundsausage.png" width="64" alt="SoundSausage icon">

An intuitive, easy-to-use audio editor with every tool where you expect it.

Edit individual recordings or combine multiple tracks. For Linux and Windows; the interface follows your own theme and accent colour.

![SoundSausage in waveform view](docs/screenshots/mainwindow.png)

[Multitrack](docs/screenshots/multitrack.png) · [VST3 plug-in](docs/screenshots/tal-reverb-4.png) ·
[Volume envelope](docs/screenshots/amplitude/envelope.png) · [Dynamics](docs/screenshots/amplitude/dynamics.png) ·
[Channel mixer](docs/screenshots/amplitude/channel-mixer.png)

## What it does

**Workspace**

- Waveform view for one recording and multitrack for several tracks; switch with **Tab** or the buttons at the top.
- Movable toolbars with frameless icons: general controls and markers at the top, a separate effects toolbar and controls close to the audio.
- Direct effect buttons and dropdown groups that remember their last choice; choose a dialog effect to open its settings immediately.
- Zoom down to individual samples, loop playback and analyse the frequencies of the selected passage.
- Jump to another position during playback by clicking the waveform or time ruler.
- Transport controls, a large clock, selection and view times, and a stereo meter with a dB scale and peak indicator.
- Set the Start, End and Length of the selection and visible range directly using time fields.
- Light and dark Linux and Windows themes, the desktop accent colour and windows that adapt to the language and font size.

**Recording and editing**

- Create a new mono or stereo waveform with an adjustable duration and sample rate, starting with silence.
- Record mono or stereo from a microphone or audio interface, with input and output selection, a live waveform and level meters.
- Record system audio from the default output, such as music in a browser, using System Audio (what you hear).
- Record into a new waveform, insert at the cursor, replace a selection or create a new clip on a track.
- Pause, resume and undo a take in one step; skip a short initial portion of a recording to avoid startup clicks.
- Select, cut, copy, paste, mix and trim, with undo and redo.
- Cut, paste, time-stretch and record the left and right channels separately; the other channel stays in place.
- Drag sample points or enter their exact values to correct small clicks locally.
- Draw directly on the waveform with D, even at lower magnification, with a single undo step.

- Add, name, move and visit markers, with a marker list and preservation when saving.

**Effects and sound**

- Remaster reduces the ducking of voices and instruments under strong drums, with comparison at matched listening volume and separate restoration for brief volume dips.
- Amplification, fades, normalisation and polarity inversion; channel mixing, dynamics processing and an editable volume envelope.
- Graphic and parametric EQ, high-pass, low-pass, band-pass and notch filters, with frequency plots.
- Delay, echo and reverb, with presets, audio previews and optional tails.
- Learn and save noise profiles, reduce steady or changing background noise with adjustable detail preservation, and repair short clicks.
- Adjust duration and pitch independently, with formant preservation for vocals.
- Soft clip, hard clip, wavefold and bit crush; convolution with an impulse response.
- Listen to effect settings before applying them and undo edits.

**Multitrack and plug-ins**

- Combine up to 32 tracks; move, trim and duplicate clips, with volume, pan, mute and solo.
- Draw volume and pan envelopes on clips and edit real-time track effect chains, with ordering, bypass and tails.
- Use VST3 effects, and on Linux also LV2 and LADSPA, with their own plug-in windows where supported.
- Save plug-in settings in the project and automatically compensate for reported plug-in latency during playback and mixdown.
- Listen to other tracks while recording, with shared pause and stop, recording calibration and automatic clock drift correction.
- Punch-in/out: re-record a passage with pre-roll and short transitions, preserving the original audio.

**Files and recovery**

- Open, edit and save WAV and MP3; choose WAV or MP3 for selection export and mixdown.
- Preserve file metadata, including supported WAV labels and cue points, and MP3 text and cover art. Chapters follow audio edits; outdated MP3 measurement metadata is discarded.
- Save projects with their audio, clips, envelopes and effects; tracks remain separately editable after reopening.
- Edit long recordings with disk-backed storage, progress and cancellation, and recover work after an unexpected shutdown.

**Help**

- A complete, searchable manual in five languages through **Help → Manual** and **F1**, available offline.
- Explanations of all available features and effects, their settings and practical examples.

Read the [manual](docs/manual/en.md) for controls and practical guidance.

## Installation

### Linux

Download the package for your system from the latest
[release](https://github.com/rene-timmermans/SoundSausage/releases/latest).
Your package manager installs the required dependencies automatically; no compiler is needed.
Then open SoundSausage from the applications menu, or run `soundsausage`.

Run the installation command in your downloads folder and replace `<version>` with the version number on the package.

| Distribution | Install | Uninstall |
|---|---|---|
| Arch Linux | `sudo pacman -U ./soundsausage-<version>-1-x86_64.pkg.tar.zst` | `sudo pacman -R soundsausage` |
| Debian 13, Ubuntu 26.04 or newer | `sudo apt install ./soundsausage_<version>-1_amd64.deb` | `sudo apt remove soundsausage` |
| Fedora | `sudo dnf install ./soundsausage-<version>-1.*.x86_64.rpm` | `sudo dnf remove soundsausage` |

Packages are for **x86-64 / amd64** and are built, installed and tested with every release.
Ubuntu 24.04 and Debian 12 are not supported. On Ubuntu, the universe repository must be enabled.
See the [installation guide (Dutch)](docs/INSTALLEREN.md) for more details and building from source.

### Windows 10 and 11

Download the installer for 64-bit Windows from the latest
[release](https://github.com/rene-timmermans/SoundSausage/releases/latest) and run `soundsausage-<version>-windows-x64-setup.exe`. By default
SoundSausage installs for you only, without administrator rights; uninstall it from
**Settings → Apps**. To use it without installing, extract `soundsausage-<version>-windows-x64.zip`
and start `SoundSausage.exe`. The program is not (yet) digitally signed: at the SmartScreen
warning choose **More info → Run anyway**.

## Language

SoundSausage is available in Dutch, English, German, French and Spanish.
Choose another language through **Options → Language**. Menus, dialogs and the open manual change immediately;
your choice is remembered on the next launch. You can also read the complete manuals directly:
[Nederlands](docs/HANDLEIDING.md), [English](docs/manual/en.md), [Deutsch](docs/manual/de.md),
[Français](docs/manual/fr.md) and [Español](docs/manual/es.md).

## What's new

**[1.6.1](https://github.com/rene-timmermans/SoundSausage/releases/tag/v1.6.1)** Python files in the folder of an opened file are no longer executed, and names from projects always appear literally. Saving asks for confirmation before it replaces an existing file or one that changed in the meantime.

**[1.6.0](https://github.com/rene-timmermans/SoundSausage/releases/tag/v1.6.0)** Apply external plug-ins to a waveform selection and let the effect ring out over the following audio. Removed plug-ins disappear from the picker automatically.

**[1.5.0](https://github.com/rene-timmermans/SoundSausage/releases/tag/v1.5.0)** SoundSausage is now also available for Windows, with VST3 effects and system audio recording.

**[1.4.0](https://github.com/rene-timmermans/SoundSausage/releases/tag/v1.4.0)** In **Open**, **Recent locations** takes you back to the ten most recently visited folders, also after a restart.

**[1.3.2](https://github.com/rene-timmermans/SoundSausage/releases/tag/v1.3.2)** More compact program icons, keeping the purple background and transparent corners.

All versions are listed under [releases](https://github.com/rene-timmermans/SoundSausage/releases).

## License

SoundSausage is free software under the [GNU General Public License v3.0 or later](LICENSE).

---

[Explore all apps and downloads on OddWare](https://oddware.homelinux.com/)
