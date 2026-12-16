# Releasing a new version of Monotone

Publishing an update takes three small edits. GitHub does the rest: it builds Monotone for Windows and Mac, tests both, and publishes the release. Every Monotone app then shows **Update ready** with your changelog.

You can do all of it on the GitHub website, without installing anything.

## 1. Change the version number

Open [`monotone/__init__.py`](monotone/__init__.py), click the ✏️ pencil (Edit), and raise the version:

```python
APP_VERSION = "1.3.0"   →   APP_VERSION = "1.3.1"
```

How to number versions:
- **1.3.0 → 1.3.1**: fixes (for example a yt-dlp update after YouTube changed something)
- **1.3.0 → 1.4.0**: new features
- **1.3.0 → 2.0.0**: big redesigns

The app only offers an update when the new number is **higher** than the one people have.

## 2. Write what's new

Open [`monotone/changelog.py`](monotone/changelog.py) and add an entry **at the top** of the list, for the same version:

```python
CHANGELOG = [
    ("1.3.1", "January 2027", [
        "Fixed downloads after a YouTube change.",
        "Videos start faster.",
    ]),
    ...
```

These lines appear in the app's **Update ready** window, in **What's new** after the update, and on the release page. Keep each one short and written for users.

## 3. (Optional) Update a component

Everything Monotone ships with is pinned in [`requirements.txt`](requirements.txt). To update one, change its number, for example:

```
yt-dlp[default]==2026.12.12   →   yt-dlp[default]==2027.01.05
```

The newest versions are on pypi.org (e.g. pypi.org/project/yt-dlp). When YouTube changes something and downloads break, a new yt-dlp is almost always the fix.

## 4. Commit

On each edit page, click **Commit changes** at the top right. Commit straight to `main`.

## What happens next (about 10 minutes)

1. Open the **Actions** tab. A **Build** run starts for your change.
2. Windows and Mac are built and tested. A green ✓ means everything passed.
3. Because the version number is new, the **release** step publishes **Monotone 1.3.1** under **Releases**, with:
   - `Monotone-Windows.zip`: one folder with the installer and a portable copy
   - `Monotone-Mac.zip`: one folder with the app and its installer
   - `Monotone-Setup-Windows.exe`: the installer the app uses when it updates itself
4. Monotone apps find it the next time they check (at startup and every 6 hours), or right away through **Settings → Updates → Check for updates**.

If a test fails (a red ✗), nothing is published, and the version people have stays as it is. Click the failed run to see which step failed.

Pushing changes **without** changing the version number only builds and tests. Nothing is released.

## Editing the changelog after release

On the **Releases** page, click the release, then ✏️ **Edit**. The app shows whatever is above the `<!-- downloads -->` line. Keep that line, because everything below it is the download table for new users.

## While the repository is private

Releases of a private repository can only be seen by people with access to it. The app's update check can't see them yet, and says "No update information is published yet". Everything works once the repository is public: **Settings → General → Danger Zone → Change visibility**.
