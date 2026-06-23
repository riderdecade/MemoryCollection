from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import platform
import shutil
from urllib.error import URLError
from urllib.request import urlopen

from memorycollection.browser_detect import BROWSER_CANDIDATES
from memorycollection.freshness import validate_snapshots_are_latest_in_store
from memorycollection.models import MemorySnapshot
from memorycollection.storage import JsonSnapshotStore


NOISE_MARKERS = (
    "window.__oai",
    "You said:",
    "正在思考",
    "Thinking",
    "[NO RESPONSE]",
    "No Gemini response within 60s.",
    "No browser response captured",
    "没有包含具体问题",
    "具体问题本体",
    "只包含回答格式",
    "只包含回答质量",
)


@dataclass(frozen=True)
class VerificationResult:
    name: str
    ok: bool
    detail: str
    required: bool = True


def default_chrome_path() -> str:
    system = platform.system()
    for _name, paths_by_os, _profiles_by_os in BROWSER_CANDIDATES:
        for candidate in paths_by_os.get(system, []):
            if Path(candidate).exists():
                return candidate
    if system == "Darwin":
        return "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if system == "Linux":
        return "/usr/bin/google-chrome"
    return r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def verify_environment(*, chrome_path: str | None = None, binary_finder=shutil.which) -> list[VerificationResult]:
    opencli = binary_finder("opencli")
    results = [
        VerificationResult(
            name="python",
            ok=platform.python_version_tuple() >= ("3", "11", "0"),
            detail=f"python={platform.python_version()}",
        ),
        VerificationResult(
            name="opencli",
            ok=bool(opencli),
            detail="opencli available" if opencli else "opencli not found in PATH; base CDP migration still works",
            required=False,
        ),
    ]
    if chrome_path:
        chrome_file = Path(chrome_path)
        results.append(
            VerificationResult(
                name="chrome",
                ok=chrome_file.exists(),
                detail=str(chrome_file),
            )
        )
    return results


def verify_runtime_paths(*, store_path: Path | str, raw_dir: Path | str) -> list[VerificationResult]:
    results: list[VerificationResult] = []
    for name, path in [
        ("store_parent", Path(store_path).parent),
        ("raw_dir", Path(raw_dir)),
    ]:
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".memorycollection_write_test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            results.append(VerificationResult(name=name, ok=True, detail=f"writable: {path}"))
        except OSError as error:
            results.append(VerificationResult(name=name, ok=False, detail=f"not writable: {path}: {error}"))
    return results


def verify_cdp_endpoint(endpoint: str) -> list[VerificationResult]:
    version_url = endpoint.rstrip("/") + "/json/version"
    try:
        with urlopen(version_url, timeout=3) as response:
            detail = response.read(512).decode("utf-8", errors="replace")
        return [VerificationResult(name="cdp_endpoint", ok=True, detail=detail[:180])]
    except (OSError, URLError) as error:
        return [
            VerificationResult(
                name="cdp_endpoint",
                ok=False,
                detail=(
                    f"not reachable: {version_url}: {error}; "
                    "start debug Chrome with "
                    "`python -m memorycollection.cli find-browser` and "
                    "`./skills/memorycollection-skill/scripts/start_debug_chrome.sh` "
                    "or `.\\skills\\memorycollection-skill\\scripts\\start_debug_chrome.ps1`"
                ),
            )
        ]


def has_blocking_failures(results: list[VerificationResult]) -> bool:
    return any(result.required and not result.ok for result in results)


def verify_snapshot_artifacts(snapshot: MemorySnapshot) -> list[VerificationResult]:
    results: list[VerificationResult] = []
    memory_file = _metadata_path(snapshot, "memory_file")
    transfer_file = _metadata_path(snapshot, "transfer_package_file")
    pure_memory_file = _metadata_path(snapshot, "pure_memory_file")

    if memory_file is not None:
        results.append(
            VerificationResult(
                name="exact_answers_file",
                ok=memory_file.is_file(),
                detail=str(memory_file),
            )
        )
        if memory_file.is_file():
            text = memory_file.read_text(encoding="utf-8")
            results.append(
                VerificationResult(
                    name="exact_answers_structure",
                    ok="# Exact Extracted Answers" in text and "### Exact Model Answer" in text,
                    detail="exact answers structure present" if "# Exact Extracted Answers" in text else "missing exact answers header",
                )
            )
            noise_hits = [marker for marker in NOISE_MARKERS if marker in text]
            results.append(
                VerificationResult(
                    name="exact_answers_noise",
                    ok=not noise_hits,
                    detail="no obvious UI noise markers" if not noise_hits else f"noise markers found: {', '.join(noise_hits)}",
                )
            )

    if transfer_file is not None:
        results.append(
            VerificationResult(
                name="transfer_package_file",
                ok=transfer_file.is_file(),
                detail=str(transfer_file),
            )
        )
        if transfer_file.is_file():
            text = transfer_file.read_text(encoding="utf-8")
            results.append(
                VerificationResult(
                    name="transfer_package_structure",
                    ok=text.startswith("# Transfer Package") and len(text.strip()) > 64,
                    detail="transfer package present" if text.startswith("# Transfer Package") else "transfer package header missing",
                )
            )
    if pure_memory_file is not None:
        results.append(
            VerificationResult(
                name="pure_memory_file",
                ok=pure_memory_file.is_file(),
                detail=str(pure_memory_file),
            )
        )
        if pure_memory_file.is_file():
            text = pure_memory_file.read_text(encoding="utf-8")
            results.append(
                VerificationResult(
                    name="pure_memory_structure",
                    ok=text.startswith("# Pure Memory Package") and len(text.strip()) > 64,
                    detail="pure memory package present" if text.startswith("# Pure Memory Package") else "pure memory header missing",
                )
            )
            noise_hits = [marker for marker in NOISE_MARKERS if marker in text]
            results.append(
                VerificationResult(
                    name="pure_memory_noise",
                    ok=not noise_hits,
                    detail="no obvious UI noise markers" if not noise_hits else f"noise markers found: {', '.join(noise_hits)}",
                )
            )
    return results


def _metadata_path(snapshot: MemorySnapshot, key: str) -> Path | None:
    value = snapshot.metadata.get(key)
    if not isinstance(value, str) or not value.strip():
        return None
    return Path(value)


def verify_snapshot_freshness(snapshot: MemorySnapshot, store: JsonSnapshotStore) -> list[VerificationResult]:
    try:
        validate_snapshots_are_latest_in_store([snapshot], store)
        return [VerificationResult(name="snapshot_freshness", ok=True, detail="snapshot is latest for source provider")]
    except ValueError as error:
        return [VerificationResult(name="snapshot_freshness", ok=False, detail=str(error))]
