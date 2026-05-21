from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_static_ui_exposes_migration_progress_bar():
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "static" / "styles.css").read_text(encoding="utf-8")

    assert "migrationProgress" in index
    assert "migrationProgressFill" in index
    assert "renderMigrationProgress" in script
    assert "progress.percent" in script
    assert ".progress-track" in styles
    assert ".progress-fill" in styles