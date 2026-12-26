"""The studio profile: where this studio keeps MKReference's builds (Help > Check for updates).

A studio build carries ref_tool/profile.json (made from the tool's private studio
settings, never in public code). $REF_TOOL_PROFILE points somewhere else. Without one,
MKReference has no releases folder and Check for updates says so.

Keys:
    releases_folder   a folder, or a list tried in order (the first one this machine
                      can see wins), holding releases/ref_tool_<version>.zip
    github_releases   "owner/repo" to check when there's no releases_folder (default: the
                      public repository); "" switches the GitHub check off
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def path():
    env = os.environ.get("REF_TOOL_PROFILE")
    if env and os.path.isfile(os.path.expanduser(env)):
        return os.path.expanduser(env)
    p = os.path.join(HERE, "profile.json")
    return p if os.path.isfile(p) else None


def load():
    p = path()
    if not p:
        return {}
    try:
        with open(p) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


PUBLIC_REPO = "Marek-672/Maya-Tools"


def github_repo():
    return load().get("github_releases", PUBLIC_REPO)


def releases_folder():
    return load().get("releases_folder") or []
