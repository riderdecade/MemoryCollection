from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _tracked_text_files() -> list[Path]:
    ignored_parts = {".git", ".venv", ".pytest_cache", ".ruff_cache", "runtime", "data", "Microsoft", "__pycache__"}
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.name == "local.env":
            continue
        if any(part in ignored_parts for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix.lower() in {".pyc", ".png", ".jpg", ".jpeg", ".gif", ".ico"}:
            continue
        files.append(path)
    return files


def test_repository_has_no_legacy_collector_brand_or_paths():
    old_brand = "Memory" + "Collector"
    old_package = "memory" + "collector"
    old_env_prefix = "MEMORY" + "COLLECTOR"
    offenders: list[str] = []
    for path in _tracked_text_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        if old_brand in text or old_package in text or old_env_prefix in text:
            offenders.append(str(path.relative_to(ROOT)))

    assert offenders == []


def test_memorycollection_package_and_launchers_are_canonical():
    assert (ROOT / "src" / "memorycollection" / "cli.py").exists()
    assert not (ROOT / "src" / ("memory" + "collector")).exists()

    expected_launchers = [
        ROOT / "open_memorycollection.ps1",
        ROOT / "start_memorycollection.ps1",
        ROOT / "close_memorycollection.ps1",
        ROOT / "Open MemoryCollection.bat",
        ROOT / "Close MemoryCollection.bat",
        ROOT / "scripts" / "windows" / "open_memorycollection.ps1",
        ROOT / "scripts" / "windows" / "start_memorycollection.ps1",
        ROOT / "scripts" / "windows" / "close_memorycollection.ps1",
        ROOT / "scripts" / "windows" / "Open MemoryCollection.bat",
        ROOT / "scripts" / "windows" / "Close MemoryCollection.bat",
        ROOT / "scripts" / "unix" / "start_memorycollection.sh",
    ]
    for launcher in expected_launchers:
        assert launcher.exists(), launcher


def test_static_ui_is_desktop_demo_console_for_memorycollection():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "<title>MemoryCollection</title>" in index
    assert "<h1>MemoryCollection</h1>" in index
    assert "Unified Memory Control Plane" in index
    assert "demoModeToggle" in index
    assert "memorySignalRail" in index
    assert "recordCockpit" in index
    assert "demoMode" in script
    assert "renderMemorySignalRail" in script
    assert 'data-icon="${icon}"' in script
    assert ".desktop-demo-shell" in styles
    assert ".record-cockpit" in styles
    assert ".memory-signal-rail" in styles
    assert ".signal-icon::before" in styles
