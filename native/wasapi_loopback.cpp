// Windows counterpart of parec for "System Audio (What You Hear)".
//
//   soundsausage-loopback.exe --describe
//       prints {"id":"...","name":"..."} for the default playback device
//   soundsausage-loopback.exe --device ID --rate RATE
//       writes the loopback of that device as raw interleaved float32 stereo
//       to standard output until it is stopped or the pipe closes
//
// WASAPI delivers no loopback packets while nothing plays; those gaps are filled
// with silence so the recording keeps real time, as a PulseAudio monitor does.
// Built as a windowless program: it never opens a console of its own.
#define NOMINMAX
#include <windows.h>
// initguid.h first: this file then defines the property keys and format GUIDs it uses.
#include <initguid.h>
#include <propkeydef.h>
#include <audioclient.h>
#include <functiondiscoverykeys_devpkey.h>
#include <ksmedia.h>
#include <mmdeviceapi.h>
#include <mmreg.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <string>
#include <vector>

namespace {

template <class T> struct Com {
  T *p = nullptr;
  ~Com() { if (p) p->Release(); }
  T **out() { return &p; }
  T *operator->() const { return p; }
};

HANDLE output = INVALID_HANDLE_VALUE;

bool write_all(const void *data, size_t bytes) {
  auto *cursor = static_cast<const char *>(data);
  while (bytes) {
    DWORD chunk = bytes > (1u << 20) ? (1u << 20) : DWORD(bytes), written = 0;
    if (!WriteFile(output, cursor, chunk, &written, nullptr) || !written) return false;
    cursor += written; bytes -= written;
  }
  return true;
}

int fail(const char *message, HRESULT result = S_OK) {
  char text[512];
  if (result != S_OK) std::snprintf(text, sizeof text, "%s (0x%08lx)\n", message, (unsigned long)result);
  else std::snprintf(text, sizeof text, "%s\n", message);
  HANDLE errors = GetStdHandle(STD_ERROR_HANDLE);
  DWORD written = 0;
  if (errors && errors != INVALID_HANDLE_VALUE) WriteFile(errors, text, DWORD(std::strlen(text)), &written, nullptr);
  return 1;
}

std::string utf8(const wchar_t *text) {
  int count = WideCharToMultiByte(CP_UTF8, 0, text, -1, nullptr, 0, nullptr, nullptr);
  if (count <= 0) return {};
  std::string result(size_t(count), '\0');
  WideCharToMultiByte(CP_UTF8, 0, text, -1, result.data(), count, nullptr, nullptr);
  result.pop_back();
  return result;
}

std::wstring wide(const char *text) {
  int count = MultiByteToWideChar(CP_UTF8, 0, text, -1, nullptr, 0);
  if (count <= 0) return {};
  std::wstring result(size_t(count), L'\0');
  MultiByteToWideChar(CP_UTF8, 0, text, -1, result.data(), count);
  result.pop_back();
  return result;
}

std::string json(const std::string &text) {
  std::string out = "\"";
  for (unsigned char c : text) {
    if (c == '"' || c == '\\') { out += '\\'; out += char(c); }
    else if (c >= 32) out += char(c);
  }
  return out + '"';
}

int describe(IMMDeviceEnumerator *devices) {
  Com<IMMDevice> device;
  HRESULT hr = devices->GetDefaultAudioEndpoint(eRender, eConsole, device.out());
  if (FAILED(hr)) return fail("No default playback device.", hr);
  LPWSTR id = nullptr;
  if (FAILED(hr = device->GetId(&id))) return fail("The playback device has no identifier.", hr);
  std::string identifier = utf8(id);
  CoTaskMemFree(id);
  std::string name = identifier;
  Com<IPropertyStore> properties;
  if (SUCCEEDED(device->OpenPropertyStore(STGM_READ, properties.out()))) {
    PROPVARIANT value; PropVariantInit(&value);
    if (SUCCEEDED(properties->GetValue(PKEY_Device_FriendlyName, &value)) && value.vt == VT_LPWSTR && value.pwszVal)
      name = utf8(value.pwszVal);
    PropVariantClear(&value);
  }
  std::string text = "{\"id\":" + json(identifier) + ",\"name\":" + json(name) + "}\n";
  return write_all(text.data(), text.size()) ? 0 : 1;
}

int capture(IMMDeviceEnumerator *devices, const wchar_t *id, DWORD rate) {
  Com<IMMDevice> device;
  HRESULT hr = devices->GetDevice(id, device.out());
  if (FAILED(hr)) return fail("The playback device is no longer available.", hr);
  Com<IAudioClient> client;
  if (FAILED(hr = device->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, reinterpret_cast<void **>(client.out()))))
    return fail("The playback device cannot be recorded.", hr);

  // The audio engine converts the device mix to exactly this format for us.
  WAVEFORMATEXTENSIBLE format{};
  format.Format.wFormatTag = WAVE_FORMAT_EXTENSIBLE;
  format.Format.nChannels = 2;
  format.Format.nSamplesPerSec = rate;
  format.Format.wBitsPerSample = 32;
  format.Format.nBlockAlign = 8;
  format.Format.nAvgBytesPerSec = rate * 8;
  format.Format.cbSize = sizeof(WAVEFORMATEXTENSIBLE) - sizeof(WAVEFORMATEX);
  format.Samples.wValidBitsPerSample = 32;
  format.dwChannelMask = SPEAKER_FRONT_LEFT | SPEAKER_FRONT_RIGHT;
  format.SubFormat = KSDATAFORMAT_SUBTYPE_IEEE_FLOAT;
  const REFERENCE_TIME buffer = 2000000;  // 200 ms in 100 ns units
  hr = client->Initialize(AUDCLNT_SHAREMODE_SHARED,
                          AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM |
                              AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
                          buffer, 0, &format.Format, nullptr);
  if (FAILED(hr)) return fail("The playback device refused loopback recording.", hr);
  Com<IAudioCaptureClient> packets;
  if (FAILED(hr = client->GetService(__uuidof(IAudioCaptureClient), reinterpret_cast<void **>(packets.out()))))
    return fail("Loopback recording is unavailable.", hr);
  if (FAILED(hr = client->Start())) return fail("Loopback recording could not start.", hr);

  LARGE_INTEGER frequency, started, now;
  QueryPerformanceFrequency(&frequency);
  QueryPerformanceCounter(&started);
  unsigned long long written = 0;
  const unsigned long long slack = rate / 10, keep = rate / 50;  // 100 ms, 20 ms
  std::vector<float> silence(size_t(rate) / 10 * 2, 0.0f);
  for (;;) {
    Sleep(10);
    UINT32 size = 0;
    while (SUCCEEDED(hr = packets->GetNextPacketSize(&size)) && size) {
      BYTE *data = nullptr; UINT32 frames = 0; DWORD flags = 0;
      if (FAILED(hr = packets->GetBuffer(&data, &frames, &flags, nullptr, nullptr))) break;
      bool ok = true;
      if (frames) {
        if (flags & AUDCLNT_BUFFERFLAGS_SILENT) {
          for (UINT32 left = frames; ok && left;) {
            UINT32 part = left < silence.size() / 2 ? left : UINT32(silence.size() / 2);
            ok = write_all(silence.data(), size_t(part) * 8); left -= part;
          }
        } else ok = write_all(data, size_t(frames) * 8);
      }
      packets->ReleaseBuffer(frames);
      if (!ok) return 0;  // the reader stopped: a normal end
      written += frames;
    }
    if (FAILED(hr)) return fail("The playback device was removed or changed.", hr);
    // Nothing plays: keep real time with silence, but leave room for late packets.
    QueryPerformanceCounter(&now);
    unsigned long long expected = (unsigned long long)((now.QuadPart - started.QuadPart) * double(rate) / frequency.QuadPart);
    if (expected > written + slack) {
      unsigned long long missing = expected - keep - written;
      while (missing) {
        unsigned long long part = missing < silence.size() / 2 ? missing : silence.size() / 2;
        if (!write_all(silence.data(), size_t(part) * 8)) return 0;
        missing -= part; written += part;
      }
    }
  }
}

}  // namespace

int main(int argc, char **argv) {
  output = GetStdHandle(STD_OUTPUT_HANDLE);
  if (!output || output == INVALID_HANDLE_VALUE) return fail("No output pipe.");
  // Run before the recorder's reader in the scheduler, as an audio application.
  SetPriorityClass(GetCurrentProcess(), ABOVE_NORMAL_PRIORITY_CLASS);
  HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
  if (FAILED(hr)) return fail("COM is unavailable.", hr);
  int result = 1;
  {
    Com<IMMDeviceEnumerator> devices;
    hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator),
                          reinterpret_cast<void **>(devices.out()));
    if (FAILED(hr)) result = fail("The Windows audio service is unavailable.", hr);
    else if (argc == 2 && !std::strcmp(argv[1], "--describe")) result = describe(devices.p);
    else if (argc == 5 && !std::strcmp(argv[1], "--device") && !std::strcmp(argv[3], "--rate")) {
      char *end = nullptr;
      unsigned long rate = std::strtoul(argv[4], &end, 10);
      std::wstring id = wide(argv[2]);
      if (!end || *end || rate < 1000 || rate > 384000 || id.empty()) result = fail("Invalid arguments.");
      else result = capture(devices.p, id.c_str(), DWORD(rate));
    } else result = fail("Usage: soundsausage-loopback --describe | --device ID --rate RATE");
  }
  CoUninitialize();
  return result;
}
