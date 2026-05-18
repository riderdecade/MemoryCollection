from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_startup_scripts_reuse_shared_setup_script():
    setup_script = ROOT / "scripts" / "setup_env.ps1"
    open_script = ROOT / "open_memorycollector.ps1"
    start_script = ROOT / "start_memorycollector.ps1"

    assert setup_script.exists()
    setup_text = setup_script.read_text(encoding="utf-8")
    assert "pip install -e" in setup_text
    assert "playwright install chromium" in setup_text

    for script in [open_script, start_script]:
        text = script.read_text(encoding="utf-8")
        assert "setup_env.ps1" in text
        assert "pip install -e" not in text
        assert "playwright install chromium" not in text
