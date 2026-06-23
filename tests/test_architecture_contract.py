from __future__ import annotations

import importlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "src" / "memorycollection"


def test_domain_packages_make_major_surfaces_visible():
    for package in ["agent_surface", "api", "environment", "local_memory", "web_llm"]:
        path = PACKAGE_ROOT / package / "__init__.py"
        assert path.exists(), f"missing domain package {package}"


def test_core_compatibility_modules_delegate_to_domain_packages():
    expected_modules = {
        "memorycollection.agent_tasks": "memorycollection.agent_surface.tasks",
        "memorycollection.browser_detect": "memorycollection.environment.browser_detect",
        "memorycollection.freshness": "memorycollection.web_llm.freshness",
        "memorycollection.integration_memory": "memorycollection.local_memory.integration_memory",
        "memorycollection.memory_library": "memorycollection.local_memory.memory_library",
        "memorycollection.memory_normalization": "memorycollection.web_llm.memory_normalization",
        "memorycollection.onboarding": "memorycollection.agent_surface.onboarding",
        "memorycollection.provider_profiles": "memorycollection.web_llm.provider_profiles",
        "memorycollection.question_packs": "memorycollection.web_llm.question_packs",
        "memorycollection.storage": "memorycollection.local_memory.storage",
        "memorycollection.transfer": "memorycollection.web_llm.transfer",
        "memorycollection.verification": "memorycollection.web_llm.verification",
    }

    for compat_name, canonical_name in expected_modules.items():
        compat_module = importlib.import_module(compat_name)
        canonical_module = importlib.import_module(canonical_name)
        assert getattr(compat_module, "CANONICAL_MODULE", None) == canonical_name
        assert canonical_module.__name__ == canonical_name