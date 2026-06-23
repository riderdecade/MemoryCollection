from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from uuid import uuid4

from memorycollection.automation.collector import (
    build_derived_memory_package_from_snapshot,
    build_snapshot_from_automation,
    build_transfer_package_from_snapshot,
    validate_complete_responses,
)
from memorycollection.agent_surface.capabilities import build_capability_payload, render_capabilities_text
from memorycollection.browser_detect import check_provider_logins, find_browser, list_available_browsers
from memorycollection.connectors.cdp import DEFAULT_CDP_ENDPOINT, CdpAutomationConnector
from memorycollection.agent_tasks import build_agent_task
from memorycollection.captures import render_capture_markdown
from memorycollection.connectors.registry import get_connector, list_providers
from memorycollection.extraction import CollectionReport, coerce_collection_report
from memorycollection.freshness import validate_fresh_snapshot_for_run, validate_snapshots_are_latest_in_store
from memorycollection.integration_memory import JsonIntegrationMemoryStore
from memorycollection.integrations import DEFAULT_INTEGRATION_REGISTRY
from memorycollection.integrations.diagnostics import probe_integration_connector
from memorycollection.memory_normalization import build_pure_memory_bundle, render_pure_memory_package
from memorycollection.memory_backends import FullSnapshotMemoryBackend
from memorycollection.models import CaptureRequest
from memorycollection.onboarding import build_onboarding_checklist
from memorycollection.pipeline import PipelineEventLogger
from memorycollection.question_packs import get_question_pack, list_question_packs
from memorycollection.storage import JsonSnapshotStore
from memorycollection.transfer import build_settings_import_text, build_transfer_prompt, provider_name
from memorycollection.transports import OpenCliTransport, TransportAttempt, choose_transport
from memorycollection.verification import (
    VerificationResult,
    default_chrome_path,
    has_blocking_failures,
    verify_cdp_endpoint,
    verify_environment,
    verify_runtime_paths,
    verify_snapshot_artifacts,
    verify_snapshot_freshness,
)
from memorycollection.web_llm.provider_profiles import get_provider_profile


DEFAULT_STORE_PATH = Path("data/memory_store.json")
DEFAULT_INTEGRATION_STORE_PATH = DEFAULT_STORE_PATH.with_name("integration_memory_store.json")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="memorycollection")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("providers")
    subparsers.add_parser("question-packs")
    subparsers.add_parser("integrations")

    capabilities = subparsers.add_parser("capabilities")
    capabilities.add_argument("--json", action="store_true", dest="as_json")

    collect_integration = subparsers.add_parser("collect-integration")
    collect_integration.add_argument("--connector", required=True)
    collect_integration.add_argument("--query")
    collect_integration.add_argument("--save", action="store_true", default=True, help="Persist collected records to the local integration memory store.")
    collect_integration.add_argument("--no-save", action="store_false", dest="save", help="Print collected records without persisting them.")
    collect_integration.add_argument("--integration-store", default=str(DEFAULT_INTEGRATION_STORE_PATH))

    collect_memory = subparsers.add_parser("collect-memory")
    collect_memory.add_argument("--connector", required=True)
    collect_memory.add_argument("--query")
    collect_memory.add_argument("--save", action="store_true", default=True, help="Persist the consolidated memory record to the local integration memory store.")
    collect_memory.add_argument("--no-save", action="store_false", dest="save", help="Print the consolidated memory record without persisting it.")
    collect_memory.add_argument("--integration-store", default=str(DEFAULT_INTEGRATION_STORE_PATH))

    probe_integration = subparsers.add_parser("probe-integration")
    probe_integration.add_argument("--connector", required=True)
    probe_integration.add_argument("--timeout-seconds", type=float, default=30.0)

    doctor = subparsers.add_parser("doctor")
    doctor.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    doctor.add_argument("--raw-dir", default="runtime/agent_runs")
    doctor.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)
    doctor.add_argument(
        "--chrome-path",
        default=default_chrome_path(),
    )
    doctor.add_argument("--skip-cdp", action="store_true", default=False)

    snapshots = subparsers.add_parser("snapshots")
    snapshots.add_argument("--store", default=str(DEFAULT_STORE_PATH))

    memory_records = subparsers.add_parser("memory-records")
    memory_records.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    memory_records.add_argument("--source-provider")
    memory_records.add_argument("--snapshot-id")

    integration_records = subparsers.add_parser("integration-records")
    integration_records.add_argument("--store", default=str(DEFAULT_INTEGRATION_STORE_PATH))
    integration_records.add_argument("--source-id")
    integration_records.add_argument("--memory-id")

    build_prompt = subparsers.add_parser("build-prompt")
    _add_snapshot_args(build_prompt)
    build_prompt.add_argument("--output-file")

    migrate_fresh = subparsers.add_parser("migrate-fresh")
    migrate_fresh.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    migrate_fresh.add_argument("--source-provider", default="deepseek")
    migrate_fresh.add_argument("--target-provider", action="append", dest="target_providers")
    migrate_fresh.add_argument("--question-pack", default="full_memory")
    migrate_fresh.add_argument("--raw-dir", default="runtime/agent_runs")
    migrate_fresh.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)
    migrate_fresh.add_argument("--transport", choices=["cdp", "opencli", "auto"], default="cdp")
    migrate_fresh.add_argument("--prefer-opencli", action="store_true", default=False)
    migrate_fresh.add_argument("--no-opencli", action="store_true", default=False)
    migrate_fresh.add_argument("--pipeline-log")

    agent_task = subparsers.add_parser("agent-task")
    agent_task.add_argument("--source-provider", default="chatgpt")
    agent_task.add_argument("--target-provider", action="append", dest="target_providers")
    agent_task.add_argument("--question-pack", default="full_memory")

    onboarding = subparsers.add_parser("onboarding")
    onboarding.add_argument("--source-provider", default="chatgpt")
    onboarding.add_argument("--target-provider", action="append", dest="target_providers")
    onboarding.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    onboarding.add_argument("--raw-dir", default="runtime/agent_runs")
    onboarding.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)
    onboarding.add_argument("--transport", choices=["cdp", "opencli", "auto"], default="cdp")

    save_capture = subparsers.add_parser("save-capture")
    save_capture.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    save_capture.add_argument("--source-provider", required=True)
    save_capture.add_argument("--raw-file", required=True)
    save_capture.add_argument("--title")
    save_capture.add_argument("--source-question", default="full_memory")
    save_capture.add_argument("--tag", action="append", dest="tags")

    cdp_status = subparsers.add_parser("cdp-status")
    cdp_status.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)

    cdp_open = subparsers.add_parser("cdp-open")
    cdp_open.add_argument("--provider", required=True)
    cdp_open.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)

    cdp_settings_extract = subparsers.add_parser("cdp-settings-extract")
    cdp_settings_extract.add_argument("--provider", default="chatgpt")
    cdp_settings_extract.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)
    cdp_settings_extract.add_argument("--output-file")
    cdp_settings_extract.add_argument("--json", action="store_true", dest="as_json")

    cdp_settings_import = subparsers.add_parser("cdp-settings-import")
    cdp_settings_import.add_argument("--provider", default="chatgpt")
    cdp_settings_import.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)
    cdp_settings_import.add_argument("--text")
    cdp_settings_import.add_argument("--text-file")
    cdp_settings_import.add_argument("--json", action="store_true", dest="as_json")

    cdp_collect = subparsers.add_parser("cdp-collect")
    cdp_collect.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    cdp_collect.add_argument("--provider", required=True)
    cdp_collect.add_argument("--question-pack", default="full_memory")
    cdp_collect.add_argument("--raw-file", required=True)
    cdp_collect.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)
    cdp_collect.add_argument("--tag", action="append", dest="tags")

    cdp_inject = subparsers.add_parser("cdp-inject")
    _add_snapshot_args(cdp_inject)
    cdp_inject.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)
    cdp_inject.add_argument("--prompt-file")

    verify_pipeline = subparsers.add_parser("verify-pipeline")
    verify_pipeline.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    verify_pipeline.add_argument("--snapshot-id", required=True)
    verify_pipeline.add_argument("--target-provider")
    verify_pipeline.add_argument("--prompt-file")
    verify_pipeline.add_argument(
        "--chrome-path",
        default=default_chrome_path(),
    )

    find_browser_parser = subparsers.add_parser("find-browser")
    find_browser_parser.add_argument(
        "--list-all",
        action="store_true",
        help="List every installed Chromium-family browser instead of only the top-priority one.",
    )

    check_logins = subparsers.add_parser("check-logins")
    check_logins.add_argument("--endpoint", default=DEFAULT_CDP_ENDPOINT)
    check_logins.add_argument(
        "--provider",
        action="append",
        required=True,
        help="Provider id to check; pass multiple times for source and targets.",
    )
    check_logins.add_argument("--settle-seconds", type=float, default=5.0)
    check_logins.add_argument("--max-wait-seconds", type=float, default=15.0)
    check_logins.add_argument("--poll-interval-seconds", type=float, default=1.0)

    return parser


def _add_snapshot_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--store", default=str(DEFAULT_STORE_PATH))
    parser.add_argument("--snapshot-id", action="append", required=True)
    parser.add_argument("--target-provider", required=True)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Ensure UTF-8 stdout on Windows so Unicode characters (emoji, CJK) don't
    # crash with "gbk codec can't encode character" when printing record text.
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    try:
        if args.command == "capabilities":
            payload = build_capability_payload()
            if args.as_json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(render_capabilities_text(payload))
            return 0

        if args.command == "providers":
            for provider in list_providers():
                print(
                    f"{provider.id}\t{provider.name}\tconnector={provider.connector_id}\t"
                    f"web_automation={str(provider.supports_web_automation).lower()}"
                )
            return 0

        if args.command == "question-packs":
            for pack in list_question_packs():
                print(f"{pack.provider_id}\t{pack.id}\tquestions={len(pack.questions)}")
            return 0

        if args.command == "integrations":
            for connector in DEFAULT_INTEGRATION_REGISTRY.list_metadata():
                print(
                    f"{connector['connector_id']}\t{connector['display_name']}\t"
                    f"capabilities={','.join(connector['capabilities'])}"
                )
            return 0

        if args.command == "collect-integration":
            connector = DEFAULT_INTEGRATION_REGISTRY.get(args.connector)
            records = connector.collect(query=args.query)
            print(f"connector_id={args.connector}")
            print(f"record_count={len(records)}")
            for record in records:
                print(f"record_id={record.record_id}\ttitle={record.title}\tcreated_at={record.created_at}\turl={record.url}")
            if args.save:
                saved_records = JsonIntegrationMemoryStore(args.integration_store).upsert_records(records)
                print(f"integration_store={args.integration_store}")
                print(f"saved_count={len(saved_records)}")
            return 0

        if args.command == "collect-memory":
            connector = DEFAULT_INTEGRATION_REGISTRY.get(args.connector)
            if not hasattr(connector, "consolidate_memory"):
                print(f"connector_id={args.connector}")
                print("error=consolidate_memory not supported for this connector")
                return 1
            record = connector.consolidate_memory(query=args.query)
            print(f"connector_id={args.connector}")
            print(f"record_id={record.record_id}")
            print(f"title={record.title}")
            print(f"created_at={record.created_at}")
            print(f"source_count={record.metadata.get('record_count', 0)}")
            print("---")
            print(record.text)
            if args.save:
                store = JsonIntegrationMemoryStore(args.integration_store)
                saved = store.upsert_consolidated_record(record)
                print(f"integration_store={args.integration_store}")
                print(f"saved_memory_id={saved.memory_id}")
                print("saved_count=1")
            return 0

        if args.command == "probe-integration":
            result = probe_integration_connector(args.connector, timeout_seconds=args.timeout_seconds)
            print(f"connector_id={result.connector_id}")
            print(f"status={result.status}")
            print(f"configured={str(result.configured).lower()}")
            print(f"server_reachable={str(result.server_reachable).lower()}")
            print(f"compatible={str(result.compatible).lower()}")
            print(f"command_env={result.command_env}")
            print(f"legacy_command_env={result.legacy_command_env}")
            if result.command_preview:
                print(f"command_preview={result.command_preview}")
            print(f"detail={result.detail}")
            print(f"expected_tools={','.join(result.expected_tools)}")
            print(f"available_tools={','.join(result.available_tools)}")
            print(f"missing_tools={','.join(result.missing_tools)}")
            if result.auth_status:
                print(f"auth_status={result.auth_status}")
            if result.auth_token_env:
                print(f"auth_token_env={result.auth_token_env}")
            if result.auth_account_login:
                print(f"auth_account_login={result.auth_account_login}")
            if result.auth_account_name:
                print(f"auth_account_name={result.auth_account_name}")
            if result.auth_account_url:
                print(f"auth_account_url={result.auth_account_url}")
            if result.auth_scopes:
                print(f"auth_scopes={','.join(result.auth_scopes)}")
            if result.auth_detail:
                print(f"auth_detail={result.auth_detail}")
            return 0

        if args.command == "doctor":
            results = []
            results.extend(verify_environment(chrome_path=args.chrome_path))
            results.extend(verify_runtime_paths(store_path=Path(args.store), raw_dir=Path(args.raw_dir)))
            if not args.skip_cdp:
                results.extend(verify_cdp_endpoint(args.endpoint))
            _print_verification_results(results)
            return 1 if has_blocking_failures(results) else 0

        if args.command == "snapshots":
            _print_snapshots(Path(args.store))
            return 0

        if args.command == "memory-records":
            _print_memory_records(Path(args.store), source_provider=args.source_provider, snapshot_id=args.snapshot_id)
            return 0

        if args.command == "integration-records":
            _print_integration_records(Path(args.store), source_id=args.source_id, memory_id=args.memory_id)
            return 0

        if args.command == "build-prompt":
            store_path = Path(args.store)
            store = JsonSnapshotStore(store_path)
            snapshots = [store.get(sid) for sid in args.snapshot_id]
            prompt = build_transfer_prompt(args.target_provider, snapshots)
            if args.output_file:
                output_file = Path(args.output_file)
                _write_prompt_file(output_file, prompt, args.target_provider, snapshots, store_path)
                print(f"prompt_file={output_file}")
                print(f"prompt_metadata_file={_prompt_metadata_path(output_file)}")
                return 0
            print(prompt)
            return 0

        if args.command == "migrate-fresh":
            return _migrate_fresh(args)

        if args.command == "agent-task":
            task = build_agent_task(
                args.source_provider,
                args.target_providers or ["gemini", "deepseek"],
                question_pack_id=args.question_pack,
            )
            print(task["task_prompt"])
            return 0

        if args.command == "onboarding":
            checklist = build_onboarding_checklist(
                args.source_provider,
                args.target_providers or ["gemini", "deepseek"],
                endpoint=args.endpoint,
                store_path=args.store,
                raw_dir=args.raw_dir,
                transport=args.transport,
            )
            print(f"source={checklist['source_provider']}")
            print(f"targets={','.join(checklist['target_providers'])}")
            print(f"migration_command={checklist['migration_command']}")
            for step in checklist["steps"]:
                command = step.get("command", "")
                print(f"step={step.get('id')}\ttitle={step.get('title')}\tuser_action={str(bool(step.get('user_action'))).lower()}")
                if command:
                    print(f"command={command}")
            return 0

        if args.command == "save-capture":
            raw_text = sys.stdin.read() if args.raw_file == "-" else Path(args.raw_file).read_text(encoding="utf-8")
            request = CaptureRequest(
                source_provider=args.source_provider,
                raw_text=raw_text,
                title=args.title,
                tags=args.tags or [],
                source_question=args.source_question,
                capture_method="manual_paste",
            )
            snapshot = get_connector("manual_paste").capture(request)
            if args.raw_file != "-":
                snapshot.metadata["raw_file"] = str(Path(args.raw_file))
            JsonSnapshotStore(Path(args.store)).save(snapshot)
            print(f"snapshot_id={snapshot.id}")
            return 0

        if args.command == "cdp-status":
            result = CdpAutomationConnector(args.endpoint).status()
            print(f"endpoint={result.get('endpoint', '')}")
            print(f"browser={result.get('browser', '')}")
            for page in result.get("pages", []):
                print(f"page\t{page.get('title', '')}\t{page.get('url', '')}")
            return 0

        if args.command == "cdp-open":
            result = CdpAutomationConnector(args.endpoint).open_provider(args.provider)
            print(f"provider={result.get('provider_id', args.provider)}")
            print(f"url={result.get('url', '')}")
            return 0

        if args.command == "cdp-settings-extract":
            result = CdpAutomationConnector(args.endpoint).extract_saved_memories_from_settings(args.provider)
            entries = list(result.get("entries") or [])
            if args.output_file:
                output_file = Path(args.output_file)
                output_file.parent.mkdir(parents=True, exist_ok=True)
                output_file.write_text(_render_settings_memory_markdown(args.provider, result), encoding="utf-8")
            if args.as_json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(
                    f"settings_source={result.get('provider_id', args.provider)}\t"
                    f"ok={str(bool(result.get('ok'))).lower()}\tentries={len(entries)}"
                )
                print(f"source={result.get('source', '')}")
                print(f"url={result.get('url', '')}")
                print(f"message={result.get('message', '')}")
                if args.output_file:
                    print(f"settings_file={args.output_file}")
            return 0 if result.get("ok") else 1

        if args.command == "cdp-settings-import":
            if args.text_file:
                import_text = Path(args.text_file).read_text(encoding="utf-8")
            elif args.text is not None:
                import_text = args.text
            else:
                import_text = sys.stdin.read()
            if not import_text.strip():
                raise ValueError("Settings import text is empty. Pass --text, --text-file, or pipe text on stdin.")
            result = CdpAutomationConnector(args.endpoint).import_settings_memory(args.provider, import_text)
            if args.as_json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(
                    f"settings_target={result.get('provider_id', args.provider)}\t"
                    f"ok={str(bool(result.get('ok'))).lower()}\t"
                    f"import_chars={result.get('import_chars', len(import_text))}\t"
                    f"submitted_verified={str(bool(result.get('submitted_verified'))).lower()}"
                )
                print(f"url={result.get('url', '')}")
                print(f"message={result.get('message', '')}")
            return 0 if result.get("ok") else 1

        if args.command == "cdp-collect":
            question_pack = get_question_pack(args.provider, args.question_pack)
            migration_run_id = str(uuid4())
            collection_started_at = datetime.now(timezone.utc).isoformat()
            cdp_connector = CdpAutomationConnector(args.endpoint)
            responses = cdp_connector.collect_question_pack(
                args.provider,
                question_pack.questions,
            )
            collection_report = _collection_report_for(
                question_pack.questions,
                responses,
                getattr(cdp_connector, "last_collection_report", None),
            )
            collection_completed_at = datetime.now(timezone.utc).isoformat()
            raw_file = Path(args.raw_file)
            raw_file.parent.mkdir(parents=True, exist_ok=True)
            raw_file.write_text(
                render_capture_markdown(
                    provider_id=args.provider,
                    provider_name=provider_name(args.provider),
                    transport="cdp",
                    migration_run_id=migration_run_id,
                    question_pack_id=question_pack.id,
                    question_pack_version=question_pack.version,
                    responses=responses,
                    collection_started_at=collection_started_at,
                    collection_completed_at=collection_completed_at,
                    extraction_rounds=collection_report.rounds_attempted,
                    retry_question_ids=collection_report.retry_question_ids,
                    attempt_count_by_question=collection_report.attempt_count_by_question,
                    final_answer_round_by_question=collection_report.final_answer_round_by_question,
                ),
                encoding="utf-8",
            )
            validate_complete_responses(question_pack.questions, responses)
            snapshot = build_snapshot_from_automation(args.provider, args.question_pack, responses)
            snapshot.metadata["raw_file"] = str(raw_file)
            memory_file = _default_exact_answers_path(raw_file)
            memory_file.write_text(snapshot.raw_text, encoding="utf-8")
            snapshot.metadata["memory_file"] = str(memory_file)
            transfer_package_file = _default_transfer_package_path(raw_file)
            transfer_package_file.write_text(
                str(snapshot.metadata.get("transfer_package", "")),
                encoding="utf-8",
            )
            snapshot.metadata["transfer_package_file"] = str(transfer_package_file)
            derived_memory_file = _default_derived_memory_package_path(raw_file)
            derived_memory_file.write_text(
                str(snapshot.metadata.get("derived_memory_package", "")),
                encoding="utf-8",
            )
            snapshot.metadata["derived_memory_file"] = str(derived_memory_file)
            snapshot.metadata["expected_question_count"] = len(question_pack.questions)
            snapshot.metadata["completed_question_count"] = len(responses)
            snapshot.metadata["extraction_rounds"] = collection_report.rounds_attempted
            snapshot.metadata["retry_question_ids"] = collection_report.retry_question_ids
            snapshot.metadata["attempt_count_by_question"] = collection_report.attempt_count_by_question
            snapshot.metadata["final_answer_round_by_question"] = collection_report.final_answer_round_by_question
            snapshot.metadata["migration_run_id"] = migration_run_id
            snapshot.metadata["transport"] = "cdp"
            snapshot.metadata["question_pack_version"] = question_pack.version
            snapshot.metadata["collection_started_at"] = collection_started_at
            snapshot.metadata["collection_completed_at"] = collection_completed_at
            snapshot.metadata["transport_attempts"] = [
                {"name": "cdp", "ok": True, "reason": "cdp_collect", "at": collection_started_at}
            ]
            snapshot.tags = [*snapshot.tags, "cdp-debug-chrome", *(args.tags or [])]
            JsonSnapshotStore(Path(args.store)).save(snapshot)
            print(f"raw_file={raw_file}")
            print(f"memory_file={memory_file}")
            print(f"transfer_package_file={transfer_package_file}")
            print(f"derived_memory_file={derived_memory_file}")
            print(f"snapshot_id={snapshot.id}")
            return 0

        if args.command == "cdp-inject":
            store = JsonSnapshotStore(Path(args.store))
            snapshots = [store.get(sid) for sid in args.snapshot_id]
            if args.prompt_file:
                prompt_file = Path(args.prompt_file)
                _validate_prompt_metadata(prompt_file, args.target_provider, snapshots, Path(args.store))
                prompt = prompt_file.read_text(encoding="utf-8")
            else:
                validate_snapshots_are_latest_in_store(snapshots, store)
                prompt = build_transfer_prompt(args.target_provider, snapshots)
            result = CdpAutomationConnector(args.endpoint).inject_prompt(args.target_provider, prompt)
            print(f"provider={result.get('provider_id', args.target_provider)}")
            print(f"url={result.get('url', '')}")
            return 0

        if args.command == "verify-pipeline":
            store = JsonSnapshotStore(Path(args.store))
            snapshot = store.get(args.snapshot_id)
            results = []
            results.extend(verify_environment(chrome_path=args.chrome_path))
            results.extend(verify_snapshot_artifacts(snapshot))
            results.extend(verify_snapshot_freshness(snapshot, store))
            if args.prompt_file:
                if not args.target_provider:
                    raise ValueError("--target-provider is required when --prompt-file is provided")
                try:
                    _validate_prompt_metadata(Path(args.prompt_file), args.target_provider, [snapshot], Path(args.store))
                    results.append(
                        VerificationResult(
                            name="prompt_metadata",
                            ok=True,
                            detail="prompt metadata matches requested snapshot and target",
                        )
                    )
                except ValueError as error:
                    results.append(VerificationResult(name="prompt_metadata", ok=False, detail=str(error)))
            for result in results:
                print(_format_verification_result(result))
            return 1 if has_blocking_failures(results) else 0

        if args.command == "find-browser":
            if args.list_all:
                browsers = list_available_browsers()
                if not browsers:
                    print("NO_BROWSER_FOUND", file=sys.stderr)
                    return 1
                for browser in browsers:
                    print(f"name={browser.name}\tpath={browser.path}\tprofile={browser.profile_dir}")
                return 0
            browser = find_browser()
            if browser is None:
                print("NO_BROWSER_FOUND", file=sys.stderr)
                return 1
            print(f"name={browser.name}")
            print(f"path={browser.path}")
            print(f"profile={browser.profile_dir}")
            return 0

        if args.command == "check-logins":
            statuses = check_provider_logins(
                args.endpoint,
                args.provider,
                settle_seconds=args.settle_seconds,
                max_wait_seconds=args.max_wait_seconds,
                poll_interval_seconds=args.poll_interval_seconds,
            )
            has_missing_login = False
            for provider_id in args.provider:
                status = statuses.get(provider_id, "unknown")
                print(f"{provider_id}\t{status}")
                if status != "likely_logged_in":
                    has_missing_login = True
            return 1 if has_missing_login else 0
    except (RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1

    parser.error(f"Unsupported command: {args.command}")
    return 2


def _migrate_fresh(args) -> int:
    migration_started_at = datetime.now(timezone.utc)
    migration_started_text = migration_started_at.isoformat()
    migration_run_id = str(uuid4())
    question_pack = get_question_pack(args.source_provider, args.question_pack)
    store_path = Path(args.store)
    raw_dir = Path(args.raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    timestamp = _filename_timestamp(migration_started_at)
    raw_file = raw_dir / f"{args.source_provider}_memory_{timestamp}.md"
    target_providers = args.target_providers or ["chatgpt", "gemini"]
    pipeline_log = Path(args.pipeline_log) if args.pipeline_log else raw_dir / f"migration_{args.source_provider}_to_{'-'.join(target_providers)}_{timestamp}.jsonl"
    logger = PipelineEventLogger(log_file=pipeline_log, run_id=migration_run_id)
    print(f"pipeline_log={pipeline_log}")
    cdp_connector: CdpAutomationConnector | None = None
    opencli_transport = OpenCliTransport()

    def log_cdp_progress(event: dict[str, object]) -> None:
        stage = str(event.get("stage") or "source_question")
        provider_id = str(event.get("provider_id") or args.source_provider)
        details = {
            str(key): value
            for key, value in event.items()
            if key not in {"stage", "status", "provider_id"}
        }
        logger.emit(
            stage,
            str(event.get("status", "")),
            provider_id=provider_id,
            message=str(event.get("detail", "")),
            **details,
        )

    def get_cdp_connector() -> CdpAutomationConnector:
        nonlocal cdp_connector
        if cdp_connector is None:
            cdp_connector = CdpAutomationConnector(args.endpoint, progress_callback=log_cdp_progress)
        return cdp_connector

    def opencli_probe() -> TransportAttempt:
        attempt = opencli_transport.probe()
        if not attempt.ok:
            return attempt
        if opencli_transport.supports_provider(args.source_provider):
            return attempt
        return TransportAttempt(
            name="opencli",
            ok=False,
            reason=f"opencli has no ask command for source provider {args.source_provider}; using cdp fallback",
            details=attempt.details,
        )

    def cdp_probe() -> TransportAttempt:
        get_cdp_connector().status()
        return TransportAttempt(name="cdp", ok=True, reason="cdp debug chrome available")

    try:
        logger.emit(
            "initialize",
            "started",
            provider_id=args.source_provider,
            message="Preparing fresh migration pipeline.",
            source_provider=args.source_provider,
            target_providers=target_providers,
            question_pack=args.question_pack,
            transport_policy=_transport_policy_for(args),
        )
        logger.emit(
            "initialize",
            "completed",
            provider_id=args.source_provider,
            question_pack_version=question_pack.version,
            expected_question_count=len(question_pack.questions),
        )

        selected_transport, transport_attempts = _select_migration_transport(
            args,
            logger=logger,
            opencli_probe=opencli_probe,
            cdp_probe=cdp_probe,
        )

        collection_report: CollectionReport | None = None
        collection_started_at = datetime.now(timezone.utc).isoformat()
        logger.emit("source_collect", "started", provider_id=args.source_provider, transport=selected_transport)

        def persist_raw_partial(partial_responses, partial_report, completed_at: str) -> None:
            raw_file.write_text(
                _build_raw_capture_markdown(
                    provider_id=args.source_provider,
                    responses=partial_responses,
                    selected_transport=selected_transport,
                    migration_run_id=migration_run_id,
                    question_pack_id=question_pack.id,
                    question_pack_version=question_pack.version,
                    collection_started_at=collection_started_at,
                    collection_completed_at=completed_at,
                    collection_report=partial_report,
                ),
                encoding="utf-8",
            )
            logger.emit(
                "source_collect",
                "raw_persisted",
                provider_id=args.source_provider,
                raw_file=raw_file.as_posix(),
                completed_question_count=sum(
                    1 for response in partial_responses if getattr(response, "status", "") == "completed"
                ),
                expected_question_count=len(question_pack.questions),
            )

        def collect_opencli_source() -> tuple[list, CollectionReport]:
            collected_responses = opencli_transport.collect_question_pack(args.source_provider, question_pack.questions)
            report = _collection_report_for(
                question_pack.questions,
                collected_responses,
                getattr(opencli_transport, "last_collection_report", None),
            )
            persist_raw_partial(collected_responses, report, datetime.now(timezone.utc).isoformat())
            validate_complete_responses(question_pack.questions, collected_responses)
            return collected_responses, report

        def collect_cdp_source(*, reason: str | None = None) -> tuple[list, CollectionReport]:
            nonlocal collection_started_at, selected_transport
            get_cdp_connector().status()
            if reason is not None:
                transport_attempts.append(TransportAttempt(name="cdp", ok=True, reason=reason))
            selected_transport = "cdp"
            collection_started_at = datetime.now(timezone.utc).isoformat()
            logger.emit("source_collect", "started", provider_id=args.source_provider, transport=selected_transport)
            connector = get_cdp_connector()
            collected_responses = connector.collect_question_pack(args.source_provider, question_pack.questions)
            report = _collection_report_for(
                question_pack.questions,
                collected_responses,
                getattr(connector, "last_collection_report", None),
            )
            persist_raw_partial(collected_responses, report, datetime.now(timezone.utc).isoformat())
            validate_complete_responses(question_pack.questions, collected_responses)
            return collected_responses, report

        if selected_transport == "opencli":
            try:
                responses, collection_report = collect_opencli_source()
            except ValueError as error:
                transport_attempts.append(
                    TransportAttempt(name="opencli", ok=False, reason=f"opencli collection incomplete: {error}")
                )
                logger.emit("source_collect", "failed", provider_id=args.source_provider, message=str(error))
                if args.source_provider == "gemini":
                    raise RuntimeError(
                        "Gemini source collection was incomplete via OpenCLI. "
                        "Refusing fallback because a partial source extraction must not become the migration source. "
                        f"Reason: {error}"
                    ) from error
                responses, collection_report = collect_cdp_source(reason="cdp fallback after opencli failure")
            except Exception as error:
                partial_report = getattr(opencli_transport, "last_collection_report", None)
                logger.emit(
                    "source_collect",
                    "failed",
                    provider_id=args.source_provider,
                    transport="opencli",
                    message=str(error),
                )
                if _collection_report_has_responses(partial_report):
                    if args.source_provider == "gemini":
                        raise RuntimeError(
                            "Gemini source collection failed after OpenCLI captured partial responses. "
                            "Refusing fallback because a partial source extraction must not become the migration source. "
                            f"Reason: {error}"
                        ) from error
                    raise
                transport_attempts.append(
                    TransportAttempt(
                        name="opencli",
                        ok=False,
                        reason=f"opencli source collection failed before capture: {error}",
                    )
                )
                responses, collection_report = collect_cdp_source(
                    reason="cdp fallback after opencli runtime failure before capture"
                )
        else:
            responses, collection_report = collect_cdp_source()
        collection_completed_at = datetime.now(timezone.utc).isoformat()
        logger.emit(
            "source_collect",
            "completed",
            provider_id=args.source_provider,
            transport=selected_transport,
            completed_question_count=len(responses),
            expected_question_count=len(question_pack.questions),
            extraction_rounds=collection_report.rounds_attempted if collection_report else 1,
            retry_question_ids=collection_report.retry_question_ids if collection_report else [],
        )

        logger.emit("artifact_write", "started", provider_id=args.source_provider, raw_file=raw_file)
        raw_file.write_text(
            _build_raw_capture_markdown(
                provider_id=args.source_provider,
                responses=responses,
                selected_transport=selected_transport,
                migration_run_id=migration_run_id,
                question_pack_id=question_pack.id,
                question_pack_version=question_pack.version,
                collection_started_at=collection_started_at,
                collection_completed_at=collection_completed_at,
                collection_report=collection_report,
            ),
            encoding="utf-8",
        )
        snapshot = build_snapshot_from_automation(args.source_provider, question_pack.id, responses)
        snapshot.metadata["migration_run_id"] = migration_run_id
        snapshot.metadata["migration_started_at"] = migration_started_text
        snapshot.metadata["collection_started_at"] = collection_started_at
        snapshot.metadata["collection_completed_at"] = collection_completed_at
        snapshot.metadata["raw_file"] = raw_file.as_posix()
        memory_file = raw_dir / f"{args.source_provider}_exact_answers_{timestamp}.md"
        memory_file.write_text(snapshot.raw_text, encoding="utf-8")
        snapshot.metadata["memory_file"] = memory_file.as_posix()
        transfer_package_file = raw_dir / f"{args.source_provider}_transfer_package_{timestamp}.md"
        transfer_package_file.write_text(str(snapshot.metadata.get("transfer_package", "")), encoding="utf-8")
        snapshot.metadata["transfer_package_file"] = transfer_package_file.as_posix()
        pure_memory_file = raw_dir / f"{args.source_provider}_pure_memory_{timestamp}.md"
        pure_memory_file.write_text(str(snapshot.metadata.get("pure_memory_package", "")), encoding="utf-8")
        snapshot.metadata["pure_memory_file"] = pure_memory_file.as_posix()
        derived_memory_file = raw_dir / f"{args.source_provider}_derived_memory_package_{timestamp}.md"
        derived_memory_file.write_text(str(snapshot.metadata.get("derived_memory_package", "")), encoding="utf-8")
        snapshot.metadata["derived_memory_file"] = derived_memory_file.as_posix()
        snapshot.metadata["question_pack_version"] = question_pack.version
        snapshot.metadata["expected_question_count"] = len(question_pack.questions)
        snapshot.metadata["completed_question_count"] = len(responses)
        snapshot.metadata["extraction_rounds"] = collection_report.rounds_attempted if collection_report else 1
        snapshot.metadata["retry_question_ids"] = collection_report.retry_question_ids if collection_report else []
        snapshot.metadata["attempt_count_by_question"] = (
            collection_report.attempt_count_by_question if collection_report else {}
        )
        snapshot.metadata["final_answer_round_by_question"] = (
            collection_report.final_answer_round_by_question if collection_report else {}
        )
        snapshot.metadata["transport"] = selected_transport
        snapshot.metadata["transport_attempts"] = [attempt.as_metadata() for attempt in transport_attempts]
        snapshot.metadata["pipeline_log"] = pipeline_log.as_posix()
        snapshot.tags = [*snapshot.tags, "fresh-migration", selected_transport]
        logger.emit(
            "artifact_write",
            "completed",
            provider_id=args.source_provider,
            raw_file=raw_file,
            memory_file=memory_file,
            transfer_package_file=transfer_package_file,
            pure_memory_file=pure_memory_file,
            derived_memory_file=derived_memory_file,
        )

        logger.emit("source_settings", "started", provider_id=args.source_provider)
        settings_result = _extract_source_settings_memory(
            args.source_provider,
            opencli_transport=opencli_transport,
            cdp_connector_factory=get_cdp_connector,
        )
        print(f"settings_source={args.source_provider}\tok={str(bool(settings_result.get('ok'))).lower()}")
        if settings_result.get("ok"):
            _merge_settings_memory(snapshot, settings_result)
            memory_file.write_text(snapshot.raw_text, encoding="utf-8")
            transfer_package_file.write_text(str(snapshot.metadata.get("transfer_package", "")), encoding="utf-8")
            pure_memory_file.write_text(str(snapshot.metadata.get("pure_memory_package", "")), encoding="utf-8")
            derived_memory_file.write_text(str(snapshot.metadata.get("derived_memory_package", "")), encoding="utf-8")
        else:
            _record_settings_memory_status(snapshot, settings_result)
        raw_text = raw_file.read_text(encoding="utf-8")
        raw_text = _append_settings_memory_section(raw_text, settings_result)
        raw_file.write_text(raw_text, encoding="utf-8")
        settings_status = "completed" if settings_result.get("ok") else "skipped" if settings_result.get("unsupported") else "failed"
        logger.emit(
            "source_settings",
            settings_status,
            provider_id=args.source_provider,
            ok=bool(settings_result.get("ok")),
            checked_entries=list(settings_result.get("checked_entries") or []),
            message=str(settings_result.get("message", "")),
        )

        logger.emit("snapshot_save", "started", provider_id=args.source_provider)
        JsonSnapshotStore(store_path).save(snapshot)
        validate_fresh_snapshot_for_run(
            snapshot,
            migration_run_id=migration_run_id,
            migration_started_at=migration_started_at,
        )
        validate_snapshots_are_latest_in_store([snapshot], JsonSnapshotStore(store_path))
        logger.emit("snapshot_save", "completed", provider_id=args.source_provider, snapshot_id=snapshot.id)
        print(
            "resume_hint=verify\t"
            f"command=python -m memorycollection.cli verify-pipeline --store {store_path} --snapshot-id {snapshot.id}"
        )

        print(f"migration_run_id={migration_run_id}")
        print(f"migration_started_at={migration_started_text}")
        for attempt in transport_attempts:
            print(f"transport={attempt.name}\tok={str(attempt.ok).lower()}\treason={attempt.reason}")
        print(f"raw_file={raw_file}")
        print(f"memory_file={memory_file}")
        print(f"transfer_package_file={transfer_package_file}")
        print(f"pure_memory_file={pure_memory_file}")
        print(f"derived_memory_file={derived_memory_file}")
        print(f"snapshot_id={snapshot.id}")

        target_results = []
        for target_provider in target_providers:
            logger.emit("prompt_build", "started", provider_id=target_provider)
            prompt = build_transfer_prompt(target_provider, [snapshot])
            prompt_file = raw_dir / f"transfer_{target_provider}_{timestamp}.txt"
            _write_prompt_file(prompt_file, prompt, target_provider, [snapshot], store_path)
            _validate_prompt_metadata(prompt_file, target_provider, [snapshot], store_path)
            logger.emit(
                "prompt_build",
                "completed",
                provider_id=target_provider,
                prompt_file=prompt_file,
                prompt_metadata_file=_prompt_metadata_path(prompt_file),
                prompt_chars=len(prompt),
            )
            print(
                f"resume_hint=inject\ttarget={target_provider}\t"
                f"command=python -m memorycollection.cli cdp-inject --store {store_path} "
                f"--snapshot-id {snapshot.id} --target-provider {target_provider} --prompt-file {prompt_file}"
            )

            logger.emit("target_inject", "started", provider_id=target_provider, transport=selected_transport)
            try:
                result = _inject_target_prompt(
                    selected_transport,
                    target_provider,
                    prompt,
                    opencli_transport=opencli_transport,
                    cdp_connector_factory=get_cdp_connector,
                )
            except Exception as error:
                result = {
                    "ok": False,
                    "provider_id": target_provider,
                    "url": "",
                    "message": str(error),
                    "prompt_file": str(prompt_file),
                    "prompt_metadata_file": str(_prompt_metadata_path(prompt_file)),
                }
            target_ok = bool(result.get("ok"))
            target_results.append(result)
            logger.emit(
                "target_inject",
                "completed" if target_ok else "failed",
                provider_id=target_provider,
                transport=selected_transport,
                url=result.get("url", ""),
                message=str(result.get("message", "")),
            )
            print(f"prompt_file={prompt_file}")
            print(f"prompt_metadata_file={_prompt_metadata_path(prompt_file)}")
            print(
                f"target={target_provider}\tok={str(target_ok).lower()}\t"
                f"url={result.get('url', '')}"
            )
            if target_provider == "gemini":
                if not target_ok:
                    logger.emit(
                        "settings_import",
                        "skipped",
                        provider_id="gemini",
                        message="Skipped because Gemini prompt injection failed.",
                    )
                    continue
                logger.emit("settings_import", "started", provider_id="gemini")
                settings_import = _import_target_settings_memory(
                    "gemini",
                    build_settings_import_text("gemini", [snapshot]),
                    opencli_transport=opencli_transport,
                    cdp_connector_factory=get_cdp_connector,
                )
                settings_ok = bool(settings_import.get("ok"))
                logger.emit(
                    "settings_import",
                    "completed" if settings_ok else "failed",
                    provider_id="gemini",
                    message=str(settings_import.get("message", "")),
                )
                print(
                    f"settings_target=gemini\tok={str(settings_ok).lower()}\t"
                    f"message={settings_import.get('message', '')}"
                )

        ok = all(result.get("ok") for result in target_results)
        logger.emit("finalize", "completed" if ok else "failed", provider_id=args.source_provider)
        return 0 if ok else 1
    except Exception as error:
        logger.emit("finalize", "failed", provider_id=args.source_provider, message=str(error))
        raise


def _transport_policy_for(args) -> str:
    if getattr(args, "prefer_opencli", False):
        return "opencli"
    if getattr(args, "no_opencli", False):
        return "cdp"
    return str(getattr(args, "transport", "cdp"))


def _select_migration_transport(
    args,
    *,
    logger: PipelineEventLogger,
    opencli_probe,
    cdp_probe,
) -> tuple[str, list[TransportAttempt]]:
    policy = _transport_policy_for(args)
    if policy == "cdp":
        logger.emit("transport_probe", "started", provider_id=args.source_provider, message="Checking CDP debug Chrome.")
        try:
            attempt = cdp_probe()
        except Exception as error:
            logger.emit("transport_probe", "failed", provider_id=args.source_provider, message=str(error))
            raise
        logger.emit("transport_probe", "completed", provider_id=args.source_provider, transport="cdp")
        return "cdp", [attempt]

    if policy == "opencli":
        logger.emit("transport_probe", "started", provider_id=args.source_provider, message="Checking OpenCLI first.")
        choice = choose_transport(prefer_opencli=True, opencli_probe=opencli_probe, cdp_probe=cdp_probe)
        for attempt in choice.attempts:
            logger.emit(
                "transport_attempt",
                "completed" if attempt.ok else "failed",
                provider_id=args.source_provider,
                transport=attempt.name,
                message=attempt.reason,
            )
        if choice.selected == "manual":
            raise _manual_transport_error(args.source_provider)
        logger.emit("transport_probe", "completed", provider_id=args.source_provider, transport=choice.selected)
        return choice.selected, list(choice.attempts)

    logger.emit("transport_probe", "started", provider_id=args.source_provider, message="Checking CDP first, then OpenCLI.")
    attempts: list[TransportAttempt] = []
    try:
        cdp_attempt = cdp_probe()
        attempts.append(cdp_attempt)
        logger.emit("transport_attempt", "completed", provider_id=args.source_provider, transport="cdp", message=cdp_attempt.reason)
        logger.emit("transport_probe", "completed", provider_id=args.source_provider, transport="cdp")
        return "cdp", attempts
    except Exception as error:
        attempts.append(TransportAttempt(name="cdp", ok=False, reason=str(error)))
        logger.emit("transport_attempt", "failed", provider_id=args.source_provider, transport="cdp", message=str(error))

    opencli_attempt = opencli_probe()
    attempts.append(opencli_attempt)
    logger.emit(
        "transport_attempt",
        "completed" if opencli_attempt.ok else "failed",
        provider_id=args.source_provider,
        transport="opencli",
        message=opencli_attempt.reason,
    )
    if opencli_attempt.ok:
        logger.emit("transport_probe", "completed", provider_id=args.source_provider, transport="opencli")
        return "opencli", attempts
    raise _manual_transport_error(args.source_provider)


def _manual_transport_error(source_provider: str) -> RuntimeError:
    return RuntimeError(
        "USER_ACTION_REQUIRED\n"
        f"Provider: {provider_name(source_provider)}\n"
        "Page: CDP debug Chrome\n"
        "What the user must do: start debug Chrome and complete login or provider trust checks.\n"
        "Why: neither OpenCLI nor CDP can safely operate the provider page.\n"
        'How to continue: reply "done" after the normal chat input is visible, then rerun migrate-fresh.'
    )


def _inject_target_prompt(
    selected_transport: str,
    target_provider: str,
    prompt: str,
    *,
    opencli_transport,
    cdp_connector_factory,
) -> dict:
    if selected_transport == "cdp":
        return cdp_connector_factory().inject_prompt(target_provider, prompt)

    result = {"ok": False, "provider_id": target_provider, "url": "", "message": "opencli target injection unavailable"}
    if hasattr(opencli_transport, "inject_prompt"):
        result = opencli_transport.inject_prompt(target_provider, prompt)
    if not result.get("ok"):
        result = cdp_connector_factory().inject_prompt(target_provider, prompt)
    return result


def _import_target_settings_memory(
    target_provider: str,
    import_text: str,
    *,
    opencli_transport,
    cdp_connector_factory,
) -> dict:
    if target_provider != "gemini":
        return {
            "ok": False,
            "provider_id": target_provider,
            "message": f"Settings memory import is not implemented for {provider_name(target_provider)}.",
        }

    cdp_result: dict | None = None
    try:
        cdp_importer = getattr(cdp_connector_factory(), "import_settings_memory", None)
        if cdp_importer is not None:
            cdp_result = cdp_importer(target_provider, import_text)
            if isinstance(cdp_result, dict) and cdp_result.get("ok"):
                return cdp_result
    except Exception as error:
        cdp_result = {
            "ok": False,
            "provider_id": target_provider,
            "checked_entries": ["Gemini Import memory", "Paste your info here", "Add memory"],
            "message": str(error),
        }

    opencli_importer = getattr(opencli_transport, "inject_saved_memories_via_settings", None)
    if opencli_importer is None:
        return cdp_result or {
            "ok": False,
            "provider_id": target_provider,
            "message": "CDP settings import is unavailable and OpenCLI fallback is not available.",
        }

    try:
        opencli_result = opencli_importer(target_provider, import_text)
    except Exception as error:
        opencli_result = {"ok": False, "provider_id": target_provider, "message": str(error)}
    if opencli_result.get("ok"):
        return opencli_result
    if cdp_result and cdp_result.get("message"):
        opencli_result["message"] = (
            f"CDP settings import failed: {cdp_result.get('message')}\n"
            f"OpenCLI fallback failed: {opencli_result.get('message', '')}"
        )
        opencli_result.setdefault("checked_entries", cdp_result.get("checked_entries", []))
    return opencli_result


def _filename_timestamp(value: datetime) -> str:
    return value.strftime("%Y%m%dT%H%M%SZ")


def _print_snapshots(store_path: Path) -> None:
    snapshots = JsonSnapshotStore(store_path).list()
    print("created_at\tsource_provider\tsnapshot_id\tcapture_method\ttitle\traw_file\ttags")
    for snapshot in snapshots:
        raw_file = str(snapshot.metadata.get("raw_file", ""))
        tags = ",".join(snapshot.tags)
        print(
            f"{snapshot.created_at}\t{snapshot.source_provider}\t{snapshot.id}\t"
            f"{snapshot.capture_method}\t{snapshot.title}\t{raw_file}\t{tags}"
        )


def _print_memory_records(store_path: Path, *, source_provider: str | None, snapshot_id: str | None) -> None:
    if _is_integration_store(store_path):
        _print_integration_records(store_path, source_id=source_provider, memory_id=snapshot_id)
        return

    memory_backend = FullSnapshotMemoryBackend(JsonSnapshotStore(store_path))
    if snapshot_id:
        record = memory_backend.get_record(snapshot_id)
        print("snapshot_id\tsource_provider\tcreated_at\tmigration_run_id\ttransport\ttitle")
        print(
            f"{record.snapshot_id}\t{record.source_provider}\t{record.created_at}\t"
            f"{record.migration_run_id}\t{record.transport}\t{record.title}"
        )
        print("artifact\texists\tpath")
        for artifact in record.artifacts:
            print(f"{artifact.name}\t{str(artifact.exists).lower()}\t{artifact.path}")
        print("trace_stage\tat\tdetail")
        for entry in record.trace:
            print(f"{entry.stage}\t{entry.at}\t{entry.detail}")
        return

    records = memory_backend.list_records(source_provider=source_provider)  # type: ignore[arg-type]
    print("created_at\tsource_provider\tsnapshot_id\tmigration_run_id\ttransport\tpipeline_log\ttitle")
    for record in records:
        pipeline_log = ""
        for artifact in record.artifacts:
            if artifact.name == "pipeline_log":
                pipeline_log = artifact.path
                break
        print(
            f"{record.created_at}\t{record.source_provider}\t{record.snapshot_id}\t"
            f"{record.migration_run_id}\t{record.transport}\t{pipeline_log}\t{record.title}"
        )


def _print_integration_records(store_path: Path, *, source_id: str | None, memory_id: str | None) -> None:
    store = JsonIntegrationMemoryStore(store_path)
    if memory_id:
        try:
            record = store.get_record(memory_id)
        except KeyError as error:
            raise ValueError(f"Integration memory record not found: {memory_id}") from error
        print("memory_id\tsource_id\trecord_id\tcollected_at\tupdated_at\tsource_type\tprovenance\ttitle\turl")
        print(
            f"{record.memory_id}\t{record.source_id}\t{record.record_id}\t{record.collected_at}\t"
            f"{record.updated_at}\t{record.source_type}\t{record.provenance}\t{record.title}\t{record.url}"
        )
        return

    records = store.list_records(source_id=source_id)
    print("collected_at\tupdated_at\tsource_id\tmemory_id\tsource_type\tprovenance\ttitle\turl")
    for record in records:
        print(
            f"{record.collected_at}\t{record.updated_at}\t{record.source_id}\t{record.memory_id}\t"
            f"{record.source_type}\t{record.provenance}\t{record.title}\t{record.url}"
        )


def _is_integration_store(store_path: Path) -> bool:
    if store_path.name == DEFAULT_INTEGRATION_STORE_PATH.name:
        return True
    if not store_path.exists():
        return False
    try:
        payload = json.loads(store_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        return False
    return any(
        isinstance(record, dict) and {"memory_id", "source_id", "record_id"}.issubset(record)
        for record in records
    )


def _print_verification_results(results: list[VerificationResult]) -> None:
    for result in results:
        print(_format_verification_result(result))


def _format_verification_result(result: VerificationResult) -> str:
    return (
        f"{result.name}\tok={str(result.ok).lower()}\t"
        f"required={str(result.required).lower()}\tdetail={result.detail}"
    )


def _write_prompt_file(output_file: Path, prompt: str, target_provider: str, snapshots: list, store_path: Path) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(prompt, encoding="utf-8")
    metadata = {
        "snapshot_ids": [snapshot.id for snapshot in snapshots],
        "snapshot_created_at": {snapshot.id: snapshot.created_at for snapshot in snapshots},
        "source_providers": {snapshot.id: snapshot.source_provider for snapshot in snapshots},
        "target_provider": target_provider,
        "prompt_file": str(output_file),
        "prompt_file_created_at": datetime.now(timezone.utc).isoformat(),
        "store_path": str(store_path.resolve()),
    }
    _prompt_metadata_path(output_file).write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _validate_prompt_metadata(
    prompt_file: Path,
    target_provider: str,
    snapshots: list,
    store_path: Path,
) -> None:
    metadata_path = _prompt_metadata_path(prompt_file)
    if not metadata_path.exists():
        raise ValueError(f"Prompt metadata file is missing: {metadata_path}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    expected_snapshot_ids = [snapshot.id for snapshot in snapshots]
    if metadata.get("snapshot_ids") != expected_snapshot_ids:
        raise ValueError("Prompt metadata does not match requested snapshot ids")
    if metadata.get("target_provider") != target_provider:
        raise ValueError("Prompt metadata does not match requested target provider")
    if metadata.get("store_path") != str(store_path.resolve()):
        raise ValueError("Prompt metadata store_path does not match requested snapshot store")
    snapshot_created_at = metadata.get("snapshot_created_at")
    expected_created_at = {snapshot.id: snapshot.created_at for snapshot in snapshots}
    if snapshot_created_at != expected_created_at:
        raise ValueError("Prompt metadata does not match requested snapshot timestamps")
    validate_snapshots_are_latest_in_store(snapshots, JsonSnapshotStore(store_path))


def _prompt_metadata_path(prompt_file: Path) -> Path:
    return prompt_file.with_suffix(prompt_file.suffix + ".meta.json")


def _default_exact_answers_path(raw_file: Path) -> Path:
    return raw_file.with_name(f"{raw_file.stem}_exact_answers.md")


def _default_derived_memory_package_path(raw_file: Path) -> Path:
    return raw_file.with_name(f"{raw_file.stem}_derived_memory_package.md")


def _default_transfer_package_path(raw_file: Path) -> Path:
    return raw_file.with_name(f"{raw_file.stem}_transfer_package.md")


def _collection_report_for(questions: list, responses: list, report: CollectionReport | None) -> CollectionReport:
    return coerce_collection_report(questions, responses, report)


def _extract_source_settings_memory(provider_id: str, *, opencli_transport, cdp_connector_factory) -> dict:
    settings_profile = get_provider_profile(provider_id).source_settings_extraction
    if settings_profile is None:
        return _unsupported_source_settings_result(
            provider_id,
            "Source settings memory extraction is only configured for ChatGPT; chat-extracted memory remains authoritative.",
            checked_entries=[],
        )
    if settings_profile.transport == "cdp":
        extractor = getattr(cdp_connector_factory(), "extract_saved_memories_from_settings", None)
        if extractor is None:
            return _failed_source_settings_result(provider_id, settings_profile, "CDP settings extraction is not available.")
    elif settings_profile.transport == "opencli":
        extractor = getattr(opencli_transport, "extract_saved_memories_from_settings", None)
        if extractor is None:
            return _failed_source_settings_result(provider_id, settings_profile, "OpenCLI settings extraction is not available.")
    else:
        return _unsupported_source_settings_result(
            provider_id,
            f"Unsupported source settings extraction transport: {settings_profile.transport}",
        )
    try:
        result = extractor(provider_id)
    except TypeError:
        result = extractor(provider_id, session_name=None)
    except Exception as error:
        return _failed_source_settings_result(provider_id, settings_profile, str(error))
    if not isinstance(result, dict):
        return _failed_source_settings_result(provider_id, settings_profile, "Settings extraction returned an invalid result.")
    result.setdefault("provider_id", provider_id)
    result.setdefault("entries", [])
    result.setdefault("checked_entries", list(settings_profile.checked_entries))
    result.setdefault("message", "")
    result.setdefault("source", settings_profile.source)
    if not result.get("ok") and "not implemented" in str(result.get("message", "")).lower():
        result.setdefault("unsupported", True)
    return result


def _unsupported_source_settings_result(provider_id: str, message: str, *, checked_entries: list[str] | None = None) -> dict:
    return {
        "ok": False,
        "provider_id": provider_id,
        "source": f"{provider_id}_settings_unavailable",
        "checked_entries": checked_entries if checked_entries is not None else ["Settings", "Personalization", "Memory settings"],
        "entries": [],
        "message": message,
        "unsupported": True,
    }


def _failed_source_settings_result(provider_id: str, settings_profile, message: str) -> dict:
    return {
        "ok": False,
        "provider_id": provider_id,
        "source": settings_profile.source,
        "checked_entries": list(settings_profile.checked_entries),
        "entries": [],
        "message": message,
        "unsupported": False,
    }


def _collection_report_has_responses(report: CollectionReport | None) -> bool:
    return bool(report and getattr(report, "responses", None))


def _build_raw_capture_markdown(
    *,
    provider_id: str,
    responses: list,
    selected_transport: str,
    migration_run_id: str,
    question_pack_id: str,
    question_pack_version: str,
    collection_started_at: str,
    collection_completed_at: str,
    collection_report: CollectionReport | None,
) -> str:
    return render_capture_markdown(
        provider_id=provider_id,
        provider_name=provider_name(provider_id),
        transport=selected_transport,
        migration_run_id=migration_run_id,
        question_pack_id=question_pack_id,
        question_pack_version=question_pack_version,
        responses=responses,
        collection_started_at=collection_started_at,
        collection_completed_at=collection_completed_at,
        extraction_rounds=collection_report.rounds_attempted if collection_report else 1,
        retry_question_ids=collection_report.retry_question_ids if collection_report else [],
        attempt_count_by_question=collection_report.attempt_count_by_question if collection_report else None,
        final_answer_round_by_question=collection_report.final_answer_round_by_question if collection_report else None,
    )


def _merge_settings_memory(snapshot, settings_result: dict) -> None:
    entries = list(settings_result.get("entries") or [])
    snapshot.metadata["settings_memory"] = {
        "ok": True,
        "source": settings_result.get("source", ""),
        "checked_entries": list(settings_result.get("checked_entries") or []),
        "collected_at": settings_result.get("collected_at", ""),
        "entries": entries,
    }
    normalized_memory = snapshot.metadata.setdefault("normalized_memory", {})
    bucket = list(normalized_memory.get("source_settings_memory") or [])
    for entry in entries:
        if entry not in bucket:
            bucket.append(entry)
    normalized_memory["source_settings_memory"] = bucket
    raw_turns = snapshot.metadata.get("raw_turns")
    responses = [
        type(
            "Response",
            (),
            {
                "question_id": str(item.get("question_id", "")),
                "answer_text": str(item.get("answer_text", "")),
            },
        )()
        for item in (raw_turns or [])
        if isinstance(item, dict)
    ]
    pure_memory = build_pure_memory_bundle(responses, settings_entries=[str(entry) for entry in entries])
    snapshot.metadata["pure_memory"] = pure_memory.as_metadata()
    snapshot.metadata["pure_memory_package"] = render_pure_memory_package(
        provider_id=snapshot.source_provider,
        question_pack_id=str(snapshot.metadata.get("question_pack_id", "")),
        created_at=snapshot.created_at,
        bundle=pure_memory,
    )
    snapshot.metadata["transfer_package"] = build_transfer_package_from_snapshot(snapshot)
    snapshot.metadata["derived_memory_package"] = build_derived_memory_package_from_snapshot(snapshot)
    snapshot.summary = _summarize_text(snapshot.raw_text)


def _record_settings_memory_status(snapshot, settings_result: dict) -> None:
    snapshot.metadata["settings_memory"] = {
        "ok": False,
        "source": settings_result.get("source", ""),
        "checked_entries": list(settings_result.get("checked_entries") or []),
        "collected_at": settings_result.get("collected_at", ""),
        "entries": [],
        "message": settings_result.get("message", ""),
        "unsupported": bool(settings_result.get("unsupported")),
    }


def _append_settings_memory_section(raw_text: str, settings_result: dict) -> str:
    lines = [
        raw_text.rstrip(),
        "",
        "## Source Settings Memory",
        "",
        f"Collected at: {settings_result.get('collected_at', '')}",
        f"Source: {settings_result.get('source', '')}",
        "Checked entries: " + ", ".join(settings_result.get("checked_entries") or []),
        f"Result: {'ok' if settings_result.get('ok') else 'unavailable'}",
        f"Message: {settings_result.get('message', '')}",
        "",
    ]
    lines.extend(f"- {entry}" for entry in settings_result.get("entries") or [])
    return "\n".join(lines).rstrip() + "\n"


def _render_settings_memory_markdown(provider_id: str, settings_result: dict) -> str:
    lines = [
        f"## {provider_name(provider_id)} Settings Memory",
        "",
        f"Collected at: {settings_result.get('collected_at', '')}",
        f"Source: {settings_result.get('source', '')}",
        "Checked entries: " + ", ".join(settings_result.get("checked_entries") or []),
        f"Result: {'ok' if settings_result.get('ok') else 'unavailable'}",
        f"Message: {settings_result.get('message', '')}",
        "",
    ]
    lines.extend(f"- {entry}" for entry in settings_result.get("entries") or [])
    return "\n".join(lines).rstrip() + "\n"


def _summarize_text(raw_text: str, limit: int = 260) -> str:
    compact = " ".join(str(raw_text).split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


if __name__ == "__main__":
    raise SystemExit(main())
