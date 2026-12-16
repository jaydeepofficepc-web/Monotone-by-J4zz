"""Prints the GitHub release description for the current version, from monotone/changelog.py.
The app shows the part above the <!-- downloads --> marker as "What's new"."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from monotone import APP_AUTHOR, APP_VERSION  # noqa: E402
from monotone.appupdate import NOTES_END  # noqa: E402
from monotone.changelog import CHANGELOG  # noqa: E402

items = next((it for v, _d, it in CHANGELOG if v == APP_VERSION), None)
if not items:
    sys.exit(f"monotone/changelog.py has no entry for {APP_VERSION}. Add one, then push again.")
print("\n".join(f"- {i}" for i in items))
print(f"""
{NOTES_END}

---

### Download

| | File | How to install |
|---|---|---|
| **Windows** 10 / 11 | `Monotone-Windows.zip` | Unzip, open the folder, double-click **Install Monotone.exe** |
| **Mac** (Apple chip) | `Monotone-Mac.zip` | Unzip, open the folder, double-click **Install Monotone.command** |

Already have Monotone? It shows **Update ready** and installs this version itself.

*Developed by {APP_AUTHOR}.*""")
