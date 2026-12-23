# Security

## Report a vulnerability

Please do not open a public issue. Use **Report a vulnerability** on the
[Security tab](https://github.com/rene-timmermans/SoundSausage/security/advisories/new).
Reports in Dutch or English are welcome. Describe the version, the operating system, the steps and,
if you may share it, the file that causes the problem.

Only the [latest release](https://github.com/rene-timmermans/SoundSausage/releases/latest) receives fixes.
The Windows program contains its own copy of Qt and FFmpeg, so their fixes arrive through a new
SoundSausage release.

## Check a download

Releases after 1.6.0 carry a signed statement of the workflow and commit that built them:

```sh
gh attestation verify FILE --repo rene-timmermans/SoundSausage
```

`SHA256SUMS` in each release detects damaged downloads: `sha256sum --ignore-missing -c SHA256SUMS`.

## Good to know

- Audio files, projects and sessions are untrusted input.
- Plug-ins run in a separate process. That contains a crash, but it is not a sandbox: a plug-in has
  the rights of your own account. Add only plug-ins you trust.
- A project stores the settings of its plug-ins and hands them to the installed plug-in on playback.
