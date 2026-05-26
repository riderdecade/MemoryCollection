from __future__ import annotations

import importlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "src" / "memorycollector"


def test_domain_packages_make_major_surfaces_visible():
    for package in ["agent_surface", "api", "environment", "local_memory", "web_llm"]:
        path = PACKAGE_ROOT / package / "__init__.py"
        assert path.exists(), f"missing domain package {package}"


def test_core_compatibility_modules_delegate_to_domain_packages():
    expected_modules = {
        "memorycollector.agent_tasks": "memorycollector.agent_surface.tasks",
        "memorycollector.browser_detect": "memorycollector.environment.browser_detect",
        "memorycollector.freshness": "memorycollector.web_llm.freshness",
        "memorycollector.integration_memory": "memorycollector.local_memory.integration_memory",
        "memorycollector.memory_library": "memorycollector.local_memory.memory_library",
        "memorycollector.memory_normalization": "memorycollector.web_llm.memory_normalization",
        "memorycollector.onboarding": "memorycollector.agent_surface.onboarding",
        "memorycollector.provider_profiles": "memorycollector.web_llm.provider_profiles",
        "memorycollector.question_packs": "memorycollector.web_llm.question_packs",
        "memorycollector.storage": "memorycollector.local_memory.storage",
        "memorycollector.transfer": "memorycollector.web_llm.transfer",
        "memorycollector.verification": "memorycollector.web_llm.verification",
    }

    for compat_name, canonical_name in expected_modules.items():
        compat_module = importlib.import_module(compat_name)
        canonical_module = importlib.import_module(canonical_name)
        assert getattr(compat_module, "CANONICAL_MODULE", None) == canonical_name
        assert canonical_module.__name__ == canonical_name