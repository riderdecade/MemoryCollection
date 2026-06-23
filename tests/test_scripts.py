from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_startup_scripts_reuse_shared_setup_script():
    setup_script = ROOT / "scripts" / "setup_env.ps1"
    canonical_setup_script = ROOT / "scripts" / "windows" / "setup_env.ps1"
    canonical_open_script = ROOT / "scripts" / "windows" / "open_memorycollection.ps1"
    canonical_start_script = ROOT / "scripts" / "windows" / "start_memorycollection.ps1"
    canonical_close_script = ROOT / "scripts" / "windows" / "close_memorycollection.ps1"
    canonical_open_bat = ROOT / "scripts" / "windows" / "Open MemoryCollection.bat"
    canonical_close_bat = ROOT / "scripts" / "windows" / "Close MemoryCollection.bat"
    root_launchers = [
        ROOT / "open_memorycollection.ps1",
        ROOT / "start_memorycollection.ps1",
        ROOT / "close_memorycollection.ps1",
        ROOT / "Open MemoryCollection.bat",
        ROOT / "Close MemoryCollection.bat",
    ]

    assert setup_script.exists()
    assert canonical_setup_script.exists()
    assert canonical_open_script.exists()
    assert canonical_start_script.exists()
    assert canonical_close_script.exists()
    assert canonical_open_bat.exists()
    assert canonical_close_bat.exists()

    for launcher in root_launchers:
        assert launcher.exists()

    setup_text = canonical_setup_script.read_text(encoding="utf-8")
    assert "pip install -e" in setup_text
    assert "playwright install chromium" in setup_text
    assert "scripts\\windows\\setup_env.ps1" in setup_script.read_text(encoding="utf-8")

    for script in [canonical_open_script, canonical_start_script, canonical_close_script]:
        text = script.read_text(encoding="utf-8")
        assert "pip install -e" not in text
        assert "playwright install chromium" not in text

    assert "scripts\\windows\\open_memorycollection.ps1" in (ROOT / "open_memorycollection.ps1").read_text(encoding="utf-8")
    assert "scripts\\windows\\start_memorycollection.ps1" in (ROOT / "start_memorycollection.ps1").read_text(encoding="utf-8")
    assert "scripts\\windows\\close_memorycollection.ps1" in (ROOT / "close_memorycollection.ps1").read_text(encoding="utf-8")
    assert "scripts\\windows\\Open MemoryCollection.bat" in (ROOT / "Open MemoryCollection.bat").read_text(encoding="utf-8")
    assert "scripts\\windows\\Close MemoryCollection.bat" in (ROOT / "Close MemoryCollection.bat").read_text(encoding="utf-8")

    assert "open_memorycollection.ps1" in canonical_open_bat.read_text(encoding="utf-8")
    assert "close_memorycollection.ps1" in canonical_close_bat.read_text(encoding="utf-8")


def test_windows_setup_script_only_returns_python_path_to_callers():
    setup_script = ROOT / "scripts" / "windows" / "setup_env.ps1"

    setup_text = setup_script.read_text(encoding="utf-8")

    assert setup_text.count("| Out-Host") >= 3
    assert "Write-Output $VenvPython" in setup_text


def test_unix_scripts_cover_setup_and_dev_server():
    setup_script = ROOT / "scripts" / "unix" / "setup_env.sh"
    start_script = ROOT / "scripts" / "unix" / "start_memorycollection.sh"

    assert setup_script.exists()
    assert start_script.exists()
    setup_text = setup_script.read_text(encoding="utf-8")
    start_text = start_script.read_text(encoding="utf-8")
    assert setup_text.startswith("#!/usr/bin/env bash")
    assert "pip install -e" in setup_text
    assert "playwright install chromium" in setup_text
    assert start_text.startswith("#!/usr/bin/env bash")
    assert "uvicorn memorycollection.app:app" in start_text


def test_debug_browser_scripts_cover_windows_and_macos_linux():
    ps1 = ROOT / "skills" / "memorycollection-skill" / "scripts" / "start_debug_chrome.ps1"
    sh = ROOT / "skills" / "memorycollection-skill" / "scripts" / "start_debug_chrome.sh"

    assert ps1.exists()
    assert sh.exists()
    assert "find-browser" in ps1.read_text(encoding="utf-8")
    sh_text = sh.read_text(encoding="utf-8")
    assert "#!/usr/bin/env bash" in sh_text
    assert "--remote-debugging-port=$PORT" in sh_text
    assert "find-browser" in sh_text
