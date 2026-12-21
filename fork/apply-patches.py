#!/usr/bin/env python3
"""Apply this fork's changes to a Voltius source tree.

Usage: python3 apply-patches.py <voltius-source-dir>

1. Removes the private vault limit (useVaultLimitReached always returns false).
2. Turns off official auto-updates, which would replace this build.
3. Makes the Settings window at least 80% of the app window.

Exits with an error if Voltius changed the code so a patch no longer applies,
so the build fails loudly instead of shipping an unpatched app.
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
errors = []


def patch(rel, fn):
    path = root / rel
    if not path.exists():
        errors.append(f"{rel}: file not found")
        return
    before = path.read_text(encoding="utf-8")
    after = fn(before)
    if after is None:
        errors.append(f"{rel}: pattern not found, Voltius changed this code")
        return
    path.write_text(after, encoding="utf-8")
    print(f"patched {rel}")


def vault_limit(s):
    pattern = re.compile(r"export function useVaultLimitReached\(\)\s*:\s*boolean\s*\{.*?\n\}", re.S)
    if not pattern.search(s):
        return None
    s = pattern.sub("export function useVaultLimitReached(): boolean {\n  return false; // fork: no private vault limit\n}", s, count=1)
    # Drop imports the removed body used, if nothing else uses them (tsc has noUnusedLocals).
    for name in ("useVaultStore", "useSubscriptionStore"):
        uses = len(re.findall(rf"\b{name}\b", s))
        imp = re.search(rf"^import \{{ {name} \}} from [^\n]+\n", s, re.M)
        if imp and uses == 1:
            s = s.replace(imp.group(0), "", 1)
    return s


def updater(s):
    if "FORK_DISABLE_UPDATES" in s:
        return s
    m = re.search(r"(#\[cfg\(desktop\)\]\s*\n)(async fn run_check\(\s*handle: &AppHandle,\s*state: &UpdaterState[^)]*\)[^{]*\{\n)", s)
    if not m:
        return None
    guard = (
        "    // fork: never pull official builds, which would bring the vault limit back.\n"
        "    if FORK_DISABLE_UPDATES {\n"
        "        state.set(handle, UpdaterEvent::UpToDate);\n"
        "        return Ok(());\n"
        "    }\n"
    )
    const = "#[cfg(desktop)]\nconst FORK_DISABLE_UPDATES: bool = true;\n\n"
    return s[: m.start()] + const + m.group(1) + m.group(2) + guard + s[m.end():]


def settings_size(s):
    # At least 80% of the window in both directions; small windows keep the 92%/88% cap.
    if "max(min(60rem" in s:
        return s
    old_w, old_h = 'width: "min(60rem, 92vw)"', 'height: "min(38.667rem, 88vh)"'
    if old_w not in s or old_h not in s:
        return None
    return s.replace(old_w, 'width: "max(min(60rem, 92vw), 80vw)"', 1).replace(old_h, 'height: "max(min(38.667rem, 88vh), 80vh)"', 1)


patch("src/components/shared/VaultLimitModal.tsx", vault_limit)
patch("src/components/settings/SettingsModal.tsx", settings_size)
patch("src-tauri/src/updater.rs", updater)

if errors:
    print("\n".join("ERROR: " + e for e in errors), file=sys.stderr)
    sys.exit(1)
