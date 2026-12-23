# Installeren

Download het pakket voor je systeem bij de
[releases](https://github.com/rene-timmermans/SoundSausage/releases).
De pakketten zijn voor **x86-64 / amd64**. Op Linux installeert de pakketbeheerder
Python, Qt/PySide6 inclusief Multimedia en vertalingen, NumPy, Mutagen, FFmpeg, libsamplerate, Rubber Band, Lilv en X11 als afhankelijkheden; een compiler is niet nodig.

## Debian en Ubuntu

Het `.deb`-pakket is voor Debian 13 en Ubuntu 26.04 of nieuwer, met PySide6 6.8
of nieuwer uit de distributie. Ubuntu 24.04 en Debian 12 worden hiermee niet
ondersteund. Op Ubuntu moet de universe-pakketbron ingeschakeld zijn.

```bash
sudo apt install ./soundsausage_1.6.1-1_amd64.deb
```

## Fedora

Gebruik het `.rpm`-pakket voor de huidige Fedora-versie:

```bash
sudo dnf install ./soundsausage-1.6.1-1*.x86_64.rpm
```

## Arch Linux

Werk Arch eerst normaal bij en installeer dan het pakket:

```bash
sudo pacman -U ./soundsausage-1.6.1-1-x86_64.pkg.tar.zst
```

## Windows

Voor Windows 10 en 11 (64-bit) is er een installatieprogramma en een zip-bestand.
Het installatieprogramma installeert standaard alleen voor jou, zonder beheerdersrechten,
en kan ook voor alle gebruikers installeren. Een nieuwere versie werkt een bestaande
installatie bij; verwijderen gaat via **Instellingen → Apps**.

```text
soundsausage-1.6.1-windows-x64-setup.exe
```

Zonder installeren: pak `soundsausage-1.6.1-windows-x64.zip` uit en start
`SoundSausage.exe` in de map `SoundSausage`. Alles wat het programma nodig heeft,
waaronder FFmpeg, libsamplerate en Rubber Band, zit erin.

Het programma is (nog) niet digitaal ondertekend. Windows SmartScreen kan daarom
waarschuwen; kies **Meer informatie → Toch uitvoeren**.

Werkbestanden en herstelgegevens staan in `%LOCALAPPDATA%\SoundSausage`, de lijst
met plug-ins in `%APPDATA%\SoundSausage` en de overige instellingen in het register
onder `HKEY_CURRENT_USER\Software\SoundSausage`. Op Windows laadt SoundSausage
64-bit VST3-effecten; LV2 en LADSPA zijn Linux-formaten.

## Starten en controleren

Start **SoundSausage** via het toepassingenmenu of met `soundsausage`; op Windows via het startmenu.
`soundsausage --selftest` controleert de installatie zonder geluid af te spelen.
`soundsausage --audio-selftest` controleert de ingestelde uitgang met een stil signaal.
Een nieuw pakket met dezelfde naam werkt een eerdere versie bij.

Elke release bevat de broncode en `SHA256SUMS`. De bouw controleert alle tests,
installeert de pakketten in Debian, Ubuntu, Fedora, Arch en Windows en controleert daar
de audiokern, bestandsopslag, iconen en effectvensters. Hoe je de herkomst van een download
controleert, staat in [SECURITY.md](../SECURITY.md).

## Zelf bouwen

Voor bouwen vanuit de broncode zijn Python 3.12–3.14, een C++20-compiler, Make,
Qt Multimedia, FFmpeg, libsamplerate, Rubber Band (3.3 of nieuwer), Lilv en X11
nodig. Installeer de systeembibliotheken via de pakketbeheerder van je distributie.
Op Arch is Qt Multimedia een apart pakket naast PySide6. De Python-afhankelijkheden
staan in `requirements.txt`, inclusief Mutagen voor MP3-bestandsinformatie.

```bash
git clone https://github.com/rene-timmermans/SoundSausage.git
cd SoundSausage
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
./run.sh
```

Het startscript bouwt de audiokern automatisch.

Op Windows bouwt `tools\build_windows.ps1` het programma, het zip-bestand en het
installatieprogramma. Daarvoor zijn Python 3.13 (x64), Visual Studio 2022 of de Build Tools
met C++, vcpkg (`VCPKG_ROOT`) en Inno Setup 6 nodig. Met `-NativeOnly` vult het script
alleen `build\` met de audiokern, de VST3-host, het loopbackhulpprogramma, de bibliotheken
en `ffmpeg.exe`; daarna draaien `python -m soundsausage` en de tests vanuit de broncode
(`$env:PYTHONPATH = "src"`). Maak de voorbeeldprojecten met
`make demo`; zie [voorbeelden](../examples/README.md) voor uitleg.

De pakketdefinities staan in `packaging/`. Een nieuwe versie krijgt releasepunten
in `docs/releases/<versie>.md`; na een versie-update op `main` bouwt GitHub Actions
de pakketten en publiceert ze bij de tag `v<versie>`, zodra alle controles slagen.
Bestaande releases worden niet overschreven.
