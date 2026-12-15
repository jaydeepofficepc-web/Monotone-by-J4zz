"""Release notes shown in “What's new” and Settings → About."""

CHANGELOG = [
    ("1.2.0", "December 2026", [
        "Monotone now runs on Windows too, with an installer (Start menu and desktop shortcuts) "
        "and a portable zip.",
        "On Windows, the title bar follows dark and light mode, shortcuts use Ctrl, and "
        "\"Show in File Explorer\" opens the file's folder.",
        "Every version is now built and tested automatically on both Windows and macOS.",
    ]),
    ("1.1.1", "December 2026", [
        "Removed YouTube sign-in. It needed Full Disk Access or Keychain permission and was often "
        "stopped by YouTube's captcha, and everything works better without it.",
        "If you signed in with 1.1.0, Monotone deletes the saved sign-in copy and no longer reads "
        "your browser.",
        "Your Library folders, saved videos and offline copies are unchanged.",
    ]),
    ("1.1.0", "December 2026", [
        "Sign in with YouTube through your browser: your liked videos, Watch later, history, "
        "subscriptions and your playlists are now in the Library.",
        "Library: save any video into your own named folders. Saved videos stay in the app every "
        "time you open it.",
        "Offline copies: keep a saved video on your computer and watch it without internet.",
        "Saved videos remember where you stopped watching.",
        "Full screen now has the full set of controls: seek bar, time and duration, play / pause, "
        "previous / next, ±10 s, volume and exit full screen. They hide while you watch.",
        "New Monotone logo.",
    ]),
    ("1.0.1", "December 2026", [
        "Fixed sound cutting out during HD playback.",
        "Videos start faster: the next video in a list is prepared while you watch.",
    ]),
    ("1.0.0", "December 2026", [
        "First release: watch, browse playlists, download video, audio and thumbnails in every "
        "quality, with automatic component updates.",
    ]),
]
