# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.20.1] - 2026-12-20

### Fixed

- **Symbols typed with Ctrl+Shift+V arrive as themselves** (#49, reported by
  @DaimySpapen). Text input never pressed Shift, so servers that turn each
  character back into a physical key, such as QEMU/KVM consoles, typed
  `!@#` as `123`. Shift is now held around capitals and symbols, as on a US
  keyboard. On a server set to another keyboard layout, some symbols may
  still come out wrong.

### Changed

- The About window and `--help` describe the viewer as multi-tab (#48).

## [0.20.0] - 2026-12-09

### Added

- **Tabs** (#46). Several servers can be open in one window, and each tab
  runs as if it were a separate viewer, with its own connection,
  auto-reconnect and per-server options. A drop or a redial in one tab never
  touches another.
  - Right-click a saved server for **Open in New Tab** or **Open in Current
    Tab**. Double-clicking switches to the server's tab, or opens a new one;
    the connect dialog does the same with the settings you chose.
  - **Ctrl+Alt+PgDn / PgUp** switch tabs, also in full screen. Ctrl+Tab and
    Ctrl+W still go to the remote. Tabs can be dragged into any order.
  - Only the tab in front gets screen updates, the clipboard and the Alt
    shortcuts. The others stay connected but stop asking for updates, which
    saves bandwidth, and catch up when you switch back.
  - A tab behind another that loses its connection for good turns red, and
    its message waits until you look at it.
  - Closing the window with two or more live sessions asks first. The tab
    bar only appears once there is a second tab, so a single session looks
    as it always has.
- **An app icon**: a monitor with a laptop in front of it, on the window,
  the taskbar and the exe.

### Changed

- **Disconnect in the sidebar** ends that server's tabs, rather than
  whatever session is in front.
- **The sidebar highlights every connected server**, and no longer scrolls to
  it.

### Fixed

- **Sidebar rows in dark mode.** Connecting or disconnecting repainted every
  row white, which left white text unreadable in dark mode. The highlight is
  now a tint of the theme's colour.

## [0.19.0] - 2026-12-08

### Added

- **Dark mode on Windows 10** (#43). The viewer stayed light there even with
  Windows set to dark: Qt's default Windows 10 style draws with the native
  theme, which has no dark version. While Windows is in dark mode the viewer
  now uses Qt's Fusion style, which has one, and it switches back when
  Windows changes to light, including while the viewer is open. In light mode,
  and on Windows 11, which was already dark, nothing changes.

## [0.18.1] - 2026-12-08

### Fixed

- **The saved-servers list is readable in Windows dark mode** (#38,
  reported by @charlesdrakon-cmyk). It had a fixed near-white background,
  and dark mode's white text on it was unreadable. The list, its hover and
  selection colours, the status line under it and the divider beside it now
  follow the Windows theme. In light mode the list is now white rather than
  light grey, and a selected server uses the Windows accent colour.

## [0.18.0] - 2026-12-08

### Added

- **A native Windows ARM64 build** (#39, from @alexuaua).
  `OpenVNCViewer-arm64.exe` is published alongside `OpenVNCViewer-x64.exe`,
  for Snapdragon and other ARM64 Windows 11 machines, which until now ran the
  x64 build under emulation. CI tests and builds it on an ARM64 runner and
  checks the binary's architecture before it is released.

### Changed

- **cryptography 50.0.0 → 51.0.1.** 51.0.0 restored the Windows ARM64 wheel
  that cryptography had dropped after 46.0.3, which is what had blocked the
  ARM64 build.

## [0.17.1] - 2026-10-28

### Fixed

- **Two viewers open at once no longer undo each other's history
  changes** (#30, from @Jhacarreiro). Each saved the whole server list it
  loaded at startup, so the one that saved last brought back a server, or
  a saved password, that the other had removed. Every change now takes a
  lock, re-reads the list and applies only itself. Older versions do not
  take the lock, so this protects only when both viewers are 0.17.1 or
  later.

  Two problems found while finishing it are fixed with it. A history file
  that could not be read for a moment (another program holding it open)
  was treated as empty, so the next change would have saved over every
  other server; it is now left alone. And two viewers creating the lock
  file at the same moment could lose one change.

- **The update check no longer prints a warning 30 seconds later.** Qt
  kept the connection to GitHub open for reuse and printed
  `QIODevice::read (QSslSocket): device not open` when it closed it. A
  check is one request, so the connection is now dropped as soon as it
  finishes.

## [0.17.0] - 2026-10-28

Contributed by @Jhacarreiro (#34).

### Added

- **Help → Check for updates…** asks GitHub for the latest stable release
  and, if it is newer, shows its version and release notes with a button
  that opens the project's release page. Nothing is downloaded or installed;
  updating is still manual.

- **Help → Check for updates at startup**, off by default. When ticked, the
  check runs in the background as the viewer opens, and a newer release
  shows as a button in the status bar rather than a dialog over the session.

  These are the viewer's only connections other than to a VNC server, and
  they are made only when asked for: a check sends GitHub your IP address
  and the viewer's version, with no account or token. Release notes are
  shown as plain text, the page opened is always this project's own, and a
  check gives up after 10 seconds or 1MB.

## [0.16.1] - 2026-10-23

Everything in this release was contributed by @Jhacarreiro (#28, #29, #31,
#32).

### Fixed

- **A server can no longer flood one update with desktop resizes.** One
  framebuffer update could carry 65,535 DesktopSize rectangles, each
  reallocating the framebuffer and queuing a UI callback, even when every
  size was within the limits. A second DesktopSize in the same update now
  ends the session before anything is allocated.

- **A server that stalls the handshake is disconnected after 30 seconds.**
  A peer that accepted the TCP connection but never finished negotiating -
  sending nothing, stopping partway, or trickling a byte at a time - held
  the connection open indefinitely. Negotiation now has a 30-second total
  budget; once connected, an idle session stays up exactly as before.

### Security

- **CI actions are pinned to full commit SHAs**, including in the release
  job that can publish, so a moved tag cannot change what runs.

- **The Windows build installs only hash-verified wheels.** Every package
  the executable is built from, build tools included, is locked to a
  SHA-256 in `requirements-build-windows.txt`. The build also starts the
  finished executable before uploading it, so one with unloadable Qt
  libraries fails CI.

## [0.16.0] - 2026-10-17

### Added

- **Tight encoding, with JPEG for photos and video.** Against a server that
  has it, such as TightVNC, a full-screen video now arrives as JPEG instead
  of lossless ZRLE: a fraction of the data, so it keeps up over Wi-Fi. Text
  and windows still arrive exactly, since the server only uses JPEG where
  the picture is photographic. Every Tight form is decoded (fill, copy,
  palette, two-colour bitmap, gradient, JPEG) with the same hardening as
  ZRLE: decompression is capped at the rectangle's size, palette indices are
  checked, and a JPEG whose size does not match its rectangle is refused
  before it is decoded.

- **Picture quality, per server, in the connect dialog's Options.** Lossless,
  High (the default), Medium or Low. Lossless asks for exactly the encodings
  earlier versions did. A server without Tight ignores the setting and stays
  lossless.

## [0.15.1] - 2026-10-17

### Fixed

- **A window reopened maximized no longer stretches the sidebar.** A
  maximized window is first shown at its normal size, and the sidebar's
  width was set there, where its 200px minimum can be far more than its
  share; maximizing then stretched it. A sidebar left at its narrowest
  reopened at 564px instead of 200px. The sidebar now keeps its share
  whenever the window changes size.

### Changed

- **The sidebar never reopens wider than half the window.** It can still be
  dragged wider, but a width past half is restored as half, so a launch does
  not open with the remote squeezed into a strip.

- **A short text send no longer flashes the progress window.** It now
  appears only once a send has run for half a second, so sending a few
  characters neither pops it up nor takes the keyboard focus. Ctrl+Shift+V
  during a send still brings it up at once.

## [0.15.0] - 2026-10-17

Everything in this release was contributed by @Jhacarreiro (#20–#23).

### Changed

- **A username now requires macOS account authentication (ARD).** Until
  now, if the server did not offer ARD, the viewer fell back to the legacy
  VNC password or to no authentication at all. Anyone able to tamper with
  the connection could use that to collect an offline-crackable response
  derived from your Mac account password, or to show you a desktop of their
  own. A username with no ARD on offer is now refused before anything is
  sent, with a message saying what to do. **For a standard VNC server,
  leave Username blank**; a server saved with a username will need it
  cleared. This closes audit finding AUTH-01/NET-4 (#20).

### Added

- **The window and sidebar layout are remembered across restarts:** the
  window's size, position and maximized state, the sidebar's width, whether
  it is collapsed, and **Sort by last used**. Closing in full screen keeps
  the layout from before it. They are kept in `interface.ini` beside
  `servers.json`, which holds no credentials (#22).

- **Sending text shows its progress and can be stopped.** Ctrl+Shift+V now
  opens a progress window counting the characters sent. **Stop**, or closing
  the window, ends the send at once and releases the key being held, so
  nothing is left pressed on the remote. Disconnecting or switching servers
  also stops it, and a second Ctrl+Shift+V during a send brings the progress
  window back rather than starting another (#23).

### Fixed

- **Switching servers could cut off the new session.** An event the old
  session had already queued — its disconnect, a resize or a clipboard
  change — could arrive after the new one attached and act on it: tearing
  it down, saving it to the list before it had connected, or overwriting
  the clipboard. Events now only reach the session that sent them. This
  closes audit finding BL-1 (#21).

- **A line break in sent text typed two Enters.** Text copied on Windows
  ends its lines with CRLF, and each half was sent as a key. It is now one
  Enter (#23).

## [0.14.1] - 2026-10-14

### Fixed

- **A session now really hangs up when it ends.** Disconnecting, a refused
  password or a dropped link left the TCP connection to the server open until
  Python's garbage collector got round to it, because the socket's reader
  still held a reference when it was closed. The handle was then closed on
  whichever thread collection happened to run on — and the disconnect path
  closed it from a second thread as well. Windows reuses a freed handle at
  once, so that race could crash the viewer, and once crashed the test suite
  with an access violation. The connection is now shut down from the caller
  and closed once, by the network thread, when the session ends.

- The test suite no longer installs the real Alt+Tab keyboard hook every time
  a test connects. A run put 128 system-wide hooks on the machine running it,
  each holding up every keystroke there until the test thread got to it.

## [0.14.0] - 2026-10-14

### Added

- **Alt+Tab and the other Alt shortcuts reach the remote.** Windows acts on
  Alt+Tab, Alt+Esc, Alt+Space and Alt+F4 before any window sees them, so
  until now they switched, minimised or closed things locally. A low-level
  keyboard hook now sends them to the remote whenever it has focus — with
  Alt sent as Command, Alt+Tab is the Mac's app switcher and Alt+Space is
  Spotlight.

  *Send Alt+Tab and other Alt shortcuts to the server* is in the Options
  group, **on by default** for every connection type, and remembered per
  server. The hook is installed only while connected and acts only while the
  remote view has focus. While it is on, use the mouse or the Windows key to
  leave the remote. Ctrl+Alt+Del cannot be captured.

## [0.13.0] - 2026-10-06

### Added

- **Saved servers sidebar**, contributed by @statkashaman (#14). A panel on
  the left lists every server you have connected to. **Double-click** one to
  reconnect with its saved credentials and settings, or right-click it for
  **Connect**, **Disconnect**, **Edit**, **Delete** and **Properties**.
  **+ New** and **Edit** open the full connect dialog. The main window now
  opens without a connect dialog; **File → Connect** still opens one.

  Servers are listed **alphabetically** by the name shown, so "Studio Mac"
  sorts under S rather than by its address. Tick **Sort by last used** for
  most recent first.

  The sidebar opens at **a fifth of the window** and can be **dragged wider
  or narrower** (not below 200px). **«** collapses it to a narrow **»**
  button against the left edge, as does unticking **View → Show Sidebar**,
  and it reopens at the width you left it. Neither the sort order nor the
  width is remembered across restarts yet.

- **Send text as key presses**, also from #14. **Ctrl+Shift+V** during a
  session opens a dialog that types text on the remote one key at a time,
  from the clipboard or typed in, for servers where clipboard sharing does
  not work — including macOS Screen Sharing. The delay between keys is
  adjustable from 10 to 500ms.

  Any character can be sent, including €, smart quotes pasted from Word and
  non-Latin letters, as X11 Unicode keysyms. Control characters other than
  Enter and Tab are skipped rather than sent as keys that do not exist.

### Fixed

Found reviewing #14 before it merged, and never released:

- A server saved before 0.11.0 has no wheel speed recorded. Connecting to one
  from the sidebar crashed on the first wheel scroll, and **Edit** on it
  failed to open. Both now fall back to the connection type's default, as
  the connect dialog does.
- Connecting from the sidebar ignored a server's *Reconnect automatically*
  setting, turned it on, and saved that over your choice.
- The sidebar did not update when a new server connected, or when one was
  removed in the connect dialog.

## [0.12.0] - 2026-08-17

### Added

- **Auto-reconnect.** A session that was up and gets cut off is now silently
  redialled — **12 attempts over about 1m 46s**, the first within half a
  second and backing off to every 15 seconds — before the failure is reported.
  A Wi-Fi roam or a sleeping link stops ending the session outright.
  *Reconnect automatically if the link drops* is in the Options group of the
  connect dialog, is **on by default**, and is remembered per server alongside
  the wheel speed and the other session settings.

- **TCP keepalive**, at 5s idle with 1s probes. Without it a peer that
  vanished without closing was never noticed at all: the read blocks with no
  timeout, and because a framebuffer update is only requested after one
  arrives, a server that stops talking leaves nothing being written for the
  retransmission timer to fail on either. A Mac that lost Wi-Fi, slept or
  changed network hung the session instead of ending it — and a session that
  never ends is never reconnected. Detection is now about 15 seconds, well
  inside the retry window.

  This applies whether or not auto-reconnect is ticked: a dead link is now
  reported promptly instead of leaving the window apparently frozen.

  Three things auto-reconnect deliberately will not do:

  - **Retry a connection that never came up.** A host that did not answer is
    far more often a typo than an outage, and a silent minute and a half
    before saying so helps nobody. A sequence only starts once a live session
    has dropped — though once started it continues across attempts that fail
    to connect, which is the whole point of spreading them out.
  - **Retry a refused password.** The credentials will not have improved in
    half a second, and repeating a rejected one can lock the account out.
    macOS starts refusing connections outright after a few failures.
  - **Retry after you said stop.** Disconnecting, connecting elsewhere, or
    closing the window abandons any attempt in flight.

  The view is cleared between attempts rather than holding the last frame: the
  image wraps the framebuffer of the client that just died. The status bar
  shows which attempt is running and how long the next wait is.

### Changed

- The RFB layer distinguishes an authentication failure from a network or
  protocol one (`rfb.AuthError`), and records whether a session ever came up.
  Auto-reconnect needs both, and deciding either by matching on the text of an
  error message would break the first time a server worded its refusal
  differently.

## [0.11.0] - 2026-08-08

### Added

- **Each server remembers its own session settings** — mouse wheel speed,
  *Share clipboard*, and *Send Alt as Command*. Selecting a server from the
  dropdown restores all three together, so a Retina Mac and a Windows VM no
  longer have to share one set.

  A host never connected to starts from what its connection type implies:
  **raw, unamplified scrolling for a standard VNC server, and the existing
  middle setting for a Mac.** A Retina desktop scaled into a window needs the
  notch count amplified to feel like anything; ordinary hardware does not, and
  the amplification just overshoots.

  The type is read from the **Username** field, which is what already decides
  the security type at connect — a macOS account means ARD, blank means a
  standard VNC server. The *Send Alt as Command* tick deliberately does not
  affect it: that tick defaults on, so using it would make every new
  connection look like a Mac.

  Once a server has a speed of its own, it wins. Typing or clearing a username
  will not undo a speed you deliberately chose.

  Servers saved before this release simply have no settings recorded and take
  the type default; the entry is not discarded. This also means an unticked
  *Share clipboard* now sticks, which was audit finding BL-4.

### Fixed

- **Alt+V opened the View menu instead of reaching the remote**, and Alt+F and
  Alt+H did the same for File and Help. `RemoteView` claims `ShortcutOverride`,
  but a menu mnemonic is matched application-wide rather than at the focused
  widget, so the claim could not reach it. The menu titles now drop their
  mnemonics while a session is live and get them back on disconnect, which
  removes the shortcut rather than trying to out-rank it.

  The existing modifier tests could not have caught this: they hand synthetic
  events straight to `RemoteView.event()`, which says nothing about a key the
  view never receives. The new ones go through Qt's own dispatch and assert on
  the menu bar.

## [0.10.0] - 2026-08-08

### Security

An independent adversarial review found defects a hostile or impersonated
server could reach, plus a gap in the release path. Both High-severity findings
and three others are fixed here, and the full audit is published in [docs/](docs/)
alongside the findings still open — see [docs/README.md](docs/README.md) for
what is and is not addressed. **If you run 0.9.1 or earlier, update.**

- **Peer-controlled lengths and dimensions were read before any global bound**
  (High). A framebuffer update declaring a 65535x65535 rectangle caused a
  17,179,344,900-byte read request to be issued before the geometry was
  checked, and an announced desktop of the same size was a 17 GB allocation
  asked for by four bytes on the wire. The desktop name and the authentication
  failure reason — the latter readable by anything answering on port 5900,
  before authentication — were `u32` lengths with no ceiling at all.

  Rectangle geometry is now validated *before* the body is read rather than
  after, and dimensions, total pixels, compressed bodies, the desktop name and
  the failure reason each have a limit. The same hostile input now produces
  reads of 3 and 12 bytes, then an error. Real hardware is unaffected: the caps
  are far above a 3420x2214 Retina desktop or two 4K monitors side by side.

- **Any `v*` tag published an official release** (High), from any commit,
  through a job holding `contents: write` — so anyone able to push a tag could
  have published a binary under the project's name from code that never went
  through a reviewed pull request. Two controls now, deliberately independent:
  a repository ruleset restricts creating, moving and deleting `v*` tags, and
  the release job refuses to publish a tag whose commit is not contained in
  `main`. The second does not depend on the first staying configured.

- **A truncated ZRLE tile could shrink the framebuffer under a live `QImage`
  pointer.** The framebuffer is a `bytearray` that Qt wraps zero-copy, so its
  length is an invariant: assigning a short row to a full-width slice shrinks
  it exactly as an overlong one grows it. A tile that declared a colour and
  omitted it produced fewer pixels than the tile claimed — `zlib.compress(b"\x01")`
  against a 64x64 rectangle took the buffer from 16,384 bytes to 10,240. Every
  packed-palette subencoding did the same.

  `_blit` had guarded the *geometry* since 0.6.0. It now also requires the pixel
  payload to be exactly `w * h * 4` bytes, which closes the class rather than
  the instances found, and the compressed-pixel and packed-row reads are bounds
  checked so truncation fails where it happens.

- **CopyRect validated its source rectangle but not its destination**, reaching
  the same sink by a different route: a 1x1 copy to (65535, 0) grew a 4x4
  framebuffer from 64 bytes to 68. Both ends now go through one shared check.

- **Unticking "Save password" did not revoke the stored token unless the next
  connection succeeded.** The write was deferred to session start so that only
  servers actually connected to are remembered, and a failed connection threw
  the whole pending update away — including the revocation. Revoking a
  credential is not a history update: it now happens immediately, in place, so
  the entry keeps its position and its other details.

### Added

- `ServerHistory.forget_password()`, which clears a saved token without
  touching the entry's order or metadata.

### Changed

- **The `main` ruleset requires an approving code-owner review again**,
  reversing the change in 0.9.1. That change rested on the claim that nobody
  but the owner has write access to a personal repository, so the rule gated
  only the person who cannot approve their own pull request. The claim was
  never checked and is false: a second collaborator has write access. With two
  write-capable accounts either could otherwise merge their own work to `main`
  unreviewed, so the requirement is back on. This is audit finding
  SC-05/CFG-04.

## [0.9.1] - 2026-08-07

### Changed

- **Documented as what it is: a VNC viewer for 64-bit Windows**, with support
  for macOS Screen Sharing and standard VNC servers. Nothing about the software
  changed — the positioning did. It began as a viewer that could in principle
  run anywhere Python does, and in practice Qt 6, PySide6's wheel coverage and
  DPAPI password storage have settled it on Windows x64. Saying so up front
  beats letting somebody discover it after a download.

  A new **Platform support** section in the README separates the two questions
  that were being conflated: what the viewer *runs on* (Windows x64 only) and
  what it *connects to* (macOS Screen Sharing and standard VNC servers on any
  OS). TODO §2 now opens with that scope, and the note about macOS and Linux
  builds is recorded as a decision rather than an open gap — with the three
  things a porter would hit first.

  Also corrected: the package metadata carried
  `Environment :: X11 Applications :: Qt`, an X11 classifier on a Windows-only
  application, and a generic Windows classifier where 10 and 11 are meant.

- **The `main` ruleset no longer requires an approving review.** On a personal
  repository that requirement gated nobody but the maintainer — no one else has
  write access, so a fork PR can never be self-merged whatever the rule says,
  while GitHub forbids approving your own pull request. Every merge therefore
  needed the admin override, which makes the protection advisory in practice.
  Pull requests, passing CI, no force-push and no deletion all still hold.
  TODO §9 records the trigger for putting the requirement back.

## [0.9.0] - 2026-08-07

### Added

- **Clipboard sharing in both directions**, on by default, with a *Share
  clipboard with this server* tick in the connect dialog's Options group. Copy
  on either machine, paste on the other.

  Two caveats stated plainly rather than buried: anything copied locally is
  **sent to the server over plaintext RFB**, so untick it when that matters;
  and the base protocol carries **Latin-1 only**, so emoji and CJK become `?`.
  Windows CRLF is converted to the bare LF the protocol requires, and back.

  **This does not work against macOS**, which does not carry the clipboard over
  RFB in either direction — see below.

- **Alt is sent as Command by default**, so Alt+C and Alt+V copy and paste on
  a remote Mac. Alt sits where Command does on a Mac keyboard, and it is the
  only reachable choice — Command was previously on the Windows key, and
  Windows keeps most Win+key combinations for itself. A tick in the connect
  dialog reverts it for non-Apple servers.

### Fixed

- **Alt opened the local menu bar instead of reaching the remote.** Qt offers
  each keystroke to shortcuts before the focused widget, so Alt activated the
  menu bar and Alt+F was eaten as a mnemonic. The view now claims
  `ShortcutOverride` for every key except F11, which stays reserved so full
  screen does not become a one-way door.

- **`ServerCutText` read an unbounded length off the wire.** The length is a
  server-chosen `u32`, so a hostile server could declare 4GB and the client
  would attempt to read it — the same class of problem as the ZRLE bomb fixed
  in 0.6.0, sitting in the path this feature turns on. Oversized text is now
  dropped, and an absurd length ends the session before anything is read.

- **A NUL terminator left on the Windows clipboard by some applications was
  forwarded to the server.** Observed on a live session. It is not part of the
  text and is now stripped in both directions.

### Known limitation

- **macOS Screen Sharing does not carry the clipboard over RFB**, in either
  direction, so the new option has no effect when connected to a Mac. A traced
  session shows `ClientCutText` leaving correctly and being ignored, and no
  `ServerCutText` ever arriving, while the same build round-trips both
  directions against a standard VNC server. Apple's client uses a private
  channel. Documented in the README, the TODO and the option's tooltip so it is
  not mistaken for a bug in this viewer.

## [0.8.2] - 2026-08-07

### Changed

- Release assets are now named per architecture (`OpenVNCViewer-x64.exe`) and
  accompanied by a CI-generated `SHA256SUMS.txt`, so a download can be verified
  without trusting the release notes. The build verifies the PE header of what
  it produced rather than trusting the runner label, and publishing moved to
  its own job so a tag releases only once the build has succeeded.

- Documented, after checking PyPI rather than assuming, why three platforms are
  not offered. Previous notes claimed 32-bit and Windows 7/8 "only need a
  rebuild with an older/32-bit interpreter", which was wrong and would have
  sent someone down a dead end.

  - **32-bit** — PySide6 has never published a `win32` wheel, in any release.
  - **Windows 7/8** — Qt 6 requires Windows 10, so even x64 cannot run there.
  - **ARM64** — PySide6 does publish `win_arm64`, but `cryptography` shipped a
    Windows ARM64 wheel only in 46.0.0-46.0.3 and dropped it. Attempted on a
    `windows-11-arm` runner: the build fails installing `cryptography`, which
    falls back to compiling from source and wants Rust and OpenSSL. Shipping it
    would mean pinning a crypto library four major versions behind in an
    application that handles account passwords.

## [0.8.1] - 2026-08-07

### Fixed

- **The remote desktop was drawn blurry at Windows display scaling above
  100%.** The cached pixmap was allocated in logical pixels, so at 150% it held
  64% of the pixels the screen could show and at 200% just 48% — Qt stretched
  the rest. It is now allocated in device pixels with `devicePixelRatio` set,
  restoring 97% coverage at every scale, which is what it had at 100% all
  along.

  Clicks were never affected: `target_rect()` and the mouse position are both
  in logical pixels, so the scale factor cancels. Earlier notes in this project
  suspected the pointer mapping; that was wrong, and measuring it said so.

  The cost is a pixmap with `ratio**2` more pixels, so a full rescale at 200%
  does around four times the work. Damage-limited repainting keeps the common
  case cheap.

## [0.8.0] - 2026-08-07

### Added

- **Recently connected servers are remembered between runs.** The Host box is
  now a dropdown, most recent first, and a new **Server name** field gives each
  one a label of your choosing. Selecting a server fills in its name, port and
  username together — restoring the name alone would leave the previous
  server's username in the form, which breaks a Mac-then-standard-VNC switch.
  Typing a host never connected to clears the name.

  The name also appears in the window title and status bar once connected, so
  several open viewers can be told apart.

  A server is remembered only after it **actually connects**, so typos and
  unreachable hosts never accumulate. **Remove Server** forgets the one
  currently shown along with any saved password, then selects the next, so
  removing three takes three clicks.

  The dialog's accept button now reads **Connect** rather than OK, and the
  three buttons are ordered Connect, Cancel, Remove Server. They are laid out
  by hand rather than with `QDialogButtonBox`, which reorders by role per
  platform and would not honour a fixed order.

  Stored as `servers.json` in the user config directory (`%LOCALAPPDATA%` on
  Windows, where Qt's `AppConfigLocation` points — not the roaming `%APPDATA%`).
  Saves are atomic, so a crash mid-write leaves the previous list intact, and a
  corrupt or hand-edited file is discarded field by field rather than crashing
  the dialog.

- **Optional saved passwords, off by default.** Ticking *Save password for this
  server* encrypts the password with Windows DPAPI — keyed to your Windows
  login — before it is written. Selecting that server later fills the password
  in and re-ticks the box; unticking and reconnecting forgets it.

  What that protects: the stored blob is useless on another machine or to
  another user on this one. What it does not: code running as you can call
  `CryptUnprotectData` exactly as the viewer does, the same property every
  browser password store has.

  The plaintext never reaches `servers.json`, and the module that writes that
  file cannot decrypt — it stores an opaque token. Where DPAPI is unavailable
  the option is **disabled** rather than falling back to a key kept beside the
  ciphertext, which would be obfuscation rather than encryption.

### Changed

- The viewport is cleared on disconnect, along with the window title. A stale
  last frame under a title naming the server implies a session that has ended.

### Fixed

- DPAPI could block indefinitely instead of failing. `CryptProtectData` was
  called with `dwFlags=0`, which permits it to raise a UI prompt; in a session
  with no interactive desktop that waits forever. It now passes
  `CRYPTPROTECT_UI_FORBIDDEN`, so it fails rather than hangs — the only sane
  outcome when there is nobody to answer a dialog. Found because it hung CI on
  all five Python versions.

  `secretstore.available()` now probes with a real encrypt/decrypt round trip
  rather than reporting that the library loaded, since DPAPI can be present and
  still refuse to work; claiming availability there would offer a "Save
  password" box that silently saved nothing.

## [0.7.0] - 2026-08-06

### Added

- A donation notice with a Bitcoin address under **Help → About** and in the
  README. The address is rendered as a `bitcoin:` link and stays selectable so
  it can be copied. Its bech32 checksum was verified before shipping, since a
  mistyped address would send donations somewhere unrecoverable.

## [0.6.0] - 2026-08-06

### Added

- **Support for standard VNC servers.** Legacy VNC password authentication
  (security type 2) is implemented, so non-Apple servers connect. Leave
  **Username** blank in the connect dialog and the viewer uses the VNC password;
  fill it in and it still prefers a macOS account over the legacy scheme where
  both are on offer. Servers requiring no authentication also work.

  The client now picks the strongest scheme it can satisfy from what the server
  offers and which credentials were supplied, rather than assuming a Mac.

  Two caveats, both inherent to the scheme rather than to this implementation:
  the password is capped at 8 characters, and single DES with a 56-bit key is
  recoverable offline by anyone who sees the challenge and response.

- RFB 3.3 servers work and are tested. A 3.3 server dictates the security type
  instead of offering a list, and differs on when `SecurityResult` is sent.
  This path previously existed but had never been exercised.

### Changed

- The connect dialog is retitled "Connect to a VNC server", with **Username**
  relabelled from "macOS user" and tooltips explaining that blank means a
  standard VNC server and that VNC passwords are truncated to 8 characters.

### Security

- The decoder is hardened against a hostile or broken server. Three problems,
  each measured before and after:

  - **A framebuffer rectangle outside the framebuffer resized it.** Slice
    assignment past the end of a `bytearray` extends it rather than failing,
    and QImage holds a raw pointer into that buffer — so a malformed rectangle
    reallocated the framebuffer underneath the view. `_blit` now bounds-checks
    once per call, covering CopyRect sources too.
  - **A ZRLE run longer than its tile allocated without limit.** 39 KB of input
    produced 40 MB of pixels, a 1021x amplification. Runs are clamped to the
    pixels remaining in the tile.
  - **ZRLE decompression was unbounded.** A 194 KB compression bomb expanded to
    200 MB. `decompress` is now given a ceiling derived from the rectangle
    size, and a stream that exceeds it is refused.

  Malformed tiles now raise a protocol error rather than escaping as
  `IndexError` or `ValueError`. Palette-RLE decoding costs 19.7 Mpx/s against
  21.7 before, all of it the run clamp and the palette bounds check.

## [0.5.0] - 2026-08-06

### Security

- The Diffie-Hellman group offered for ARD authentication is now validated
  before the password is encrypted under a key derived from it. The client
  refuses a prime below 1024 bits, a composite modulus, a generator outside
  `2 <= g < p`, a peer public key of 0, 1 or `p-1`, and a shared secret that
  collapses to one of those — hanging up without sending the credential block.

  This protects the exchange from a passive eavesdropper and catches parameters
  tampered with in transit or a broken server. It does *not* protect against a
  hostile server, which holds the other private key and can decrypt the
  credentials whatever group it chose; that needs server identity verification,
  which is still open.

  Groups whose primality has already been verified are matched by SHA-256 and
  skip the Miller-Rabin test, because proving macOS's 4096-bit modulus prime
  costs about 2.5 seconds and would otherwise be paid on every connect.
  Authentication against a real Mac remains at 0.68s.

## [0.4.0] - 2026-08-06

### Added

- Full-screen mode, from **View → Full screen** or **F11**, which hides the
  menu and status bars and gives the whole screen to the remote desktop.
  Nothing is renegotiated with the server; the scaler simply has more room.
  Leaving full screen restores a maximized window as maximized rather than
  dropping it to a normal one, and any keys held while toggling are released so
  a modifier cannot stick on the Mac. F11 is reserved by the viewer and is not
  forwarded to the remote.

## [0.3.0] - 2026-08-06

### Changed

- Only the damaged region of the screen is repainted. Each framebuffer update
  now reports the bounding box of every rectangle it contained, and the view
  rescales just that part into a cached `QPixmap` instead of smooth-scaling the
  whole desktop on every frame. At 3420x2214 a 64x64 change costs 0.02 ms
  against 1.86 ms for the previous full rescale.
- Packed-palette ZRLE tiles memoise the expansion of each packed byte rather
  than looping per pixel, and decoded tiles are written straight into the
  framebuffer instead of being staged in a scratch buffer and copied twice.
  Packed-palette decoding went from 7.8 to 27.0 Mpx/s; every other tile
  subencoding improved between 15% and 25%.
- Pointer motion is coalesced to roughly one message per 16 ms. The first move
  of a burst is still sent immediately, and button presses bypass the queue so
  they cannot be reordered behind a pending move.

### Added

- `benchmarks/decode.py` and `benchmarks/paint.py`, so the numbers above can be
  reproduced rather than taken on trust.

### Fixed

- Packed-palette ZRLE tiles could raise `IndexError` on a stream whose row
  padding bits were not zero. The palette is now padded to cover every index
  the bit mask can produce. The previous per-pixel loop stopped at the tile
  width and never read those bits, so this was latent rather than observed.

## [0.2.0] - 2026-08-06

### Added

- Mouse wheel speed control in the connect dialog, under a new **Options**
  group. RFB carries no scroll magnitude — a wheel notch is just a button
  press — so scrolling over a remote session feels sluggish. The slider
  multiplies the clicks sent per notch, from 1 (the wheel passed through
  untouched) up to 100, defaulting to 50. A ceiling of 500 clicks per wheel
  event keeps a fast flick from flooding the server, and is deliberately held
  above the slider maximum so it cannot quietly cap the top of the range.

## [0.1.0] - 2026-08-06

First public release.

### Added

- RFB 3.8 client with macOS Screen Sharing (`RFB 003.889`) version negotiation.
- Apple/ARD authentication (security type 30): Diffie-Hellman key exchange,
  MD5-derived AES-128 key, AES-128-ECB credential block. Logs in with an
  ordinary macOS account name and password.
- Raw, CopyRect and ZRLE encodings, including all five ZRLE tile subencodings,
  plus the DesktopSize pseudo-encoding.
- Qt viewer that scales the remote desktop to the client window on every
  repaint, preserving aspect ratio, with pointer positions mapped back through
  the same scale.
- Keyboard translation to X11 keysyms, with Meta mapped to `Super_L` so macOS
  reads it as Command.
- Single-file Windows executable built with PyInstaller.
- Test suite: fake macOS server covering authentication and every encoding
  path against an independently computed reference image, plus offscreen Qt
  tests for scaling geometry, pointer mapping and painting.

### Fixed

- Input sent during the handshake corrupted the protocol stream. The connect
  dialog closes on Enter and the key *release* was delivered to the remote view
  while the network thread was still negotiating, splicing an 8-byte KeyEvent
  into the RFB handshake; macOS responded by closing the connection. Client
  input is now suppressed until the session is initialised.
- A stopped client still reported its disconnect, tearing down the session that
  had just replaced it — every reconnect attempt within a session failed.
  `stop()` now silences the callbacks before closing the socket.
- ZRLE plain-RLE tiles counted runs instead of pixels when checking for tile
  completion, reading past the end of the tile buffer.
- The remote view read its client attribute during `__init__`, before it was
  assigned, because Qt dispatches an event from `setMouseTracking`.

[Unreleased]: https://github.com/riazhassan-za/openvncviewer/compare/v0.20.1...HEAD
[0.20.1]: https://github.com/riazhassan-za/openvncviewer/compare/v0.20.0...v0.20.1
[0.20.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.19.0...v0.20.0
[0.19.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.18.1...v0.19.0
[0.18.1]: https://github.com/riazhassan-za/openvncviewer/compare/v0.18.0...v0.18.1
[0.18.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.17.1...v0.18.0
[0.17.1]: https://github.com/riazhassan-za/openvncviewer/compare/v0.17.0...v0.17.1
[0.17.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.16.1...v0.17.0
[0.16.1]: https://github.com/riazhassan-za/openvncviewer/compare/v0.16.0...v0.16.1
[0.16.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.15.1...v0.16.0
[0.15.1]: https://github.com/riazhassan-za/openvncviewer/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.14.1...v0.15.0
[0.14.1]: https://github.com/riazhassan-za/openvncviewer/compare/v0.14.0...v0.14.1
[0.14.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.9.1...v0.10.0
[0.9.1]: https://github.com/riazhassan-za/openvncviewer/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.8.2...v0.9.0
[0.8.2]: https://github.com/riazhassan-za/openvncviewer/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/riazhassan-za/openvncviewer/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/riazhassan-za/openvncviewer/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/riazhassan-za/openvncviewer/releases/tag/v0.1.0
