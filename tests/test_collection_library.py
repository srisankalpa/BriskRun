"""Unit tests for Postman collection reading, persistence, and hierarchy models."""

from pathlib import Path

import orjson
import pytest

from src.models.collection_models import HttpMethod, ImportStatus
from src.services.app_paths import get_app_data_directory, get_collections_directory
from src.services.collection_library_service import (
    INDEX_FILE_NAME,
    CollectionLibraryError,
    CollectionLibraryService,
)
from src.utils.secret_masker import MASKED_VALUE


def _sample_collection_dict(
    name: str = "Demo Loyalty API",
    extra_request_name: str | None = None,
) -> dict[str, object]:
    """Build a minimal Postman Collection v2.1 dictionary for tests."""
    requests: list[dict[str, object]] = [
        {
            "name": "Get Member Profile",
            "request": {
                "method": "GET",
                "url": {
                    "raw": "https://api.example.com/members/{{MemberId}}?include=points",
                    "query": [
                        {"key": "include", "value": "points", "description": "Extra fields"},
                        {"key": "legacy", "value": "1", "disabled": True},
                    ],
                },
                "header": [
                    {"key": "Authorization", "value": "Bearer secret_token_value"},
                    {"key": "Accept", "value": "application/json"},
                ],
                "auth": {
                    "type": "bearer",
                    "bearer": [{"key": "token", "value": "hidden_bearer_token"}],
                },
            },
        },
        {
            "name": "Update Points",
            "request": {
                "method": "PATCH",
                "url": "https://api.example.com/points",
                "body": {
                    "mode": "raw",
                    "raw": '{"memberId": "{{MemberId}}", "points": 100}',
                },
            },
        },
    ]
    if extra_request_name is not None:
        requests.append(
            {
                "name": extra_request_name,
                "request": {"method": "DELETE", "url": "https://api.example.com/items/1"},
            }
        )

    return {
        "info": {
            "name": name,
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": [
            {
                "name": "Members",
                "item": [
                    {
                        "name": "Nested Folder",
                        "item": requests,
                    }
                ],
            },
            {
                "name": "Health Check",
                "request": {"method": "POST", "url": "https://api.example.com/health"},
            },
            "unsupported-non-dict-item",
        ],
    }


def _write_json(path: Path, payload: dict[str, object]) -> Path:
    """Write a JSON payload to disk using orjson."""
    path.write_bytes(orjson.dumps(payload, option=orjson.OPT_INDENT_2))
    return path


def test_app_data_directory_uses_localappdata(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Windows app data resolution should place collections under LOCALAPPDATA/BriskRun."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert get_app_data_directory() == tmp_path / "BriskRun"
    assert get_collections_directory() == tmp_path / "BriskRun" / "collections"


def test_import_persist_and_restore_after_restart(tmp_path: Path) -> None:
    """Imported collections should survive a simulated restart and keep hierarchy."""
    source_file = _write_json(tmp_path / "loyalty.json", _sample_collection_dict())
    storage_dir = tmp_path / "local_library"

    service = CollectionLibraryService(storage_directory=storage_dir)
    result = service.import_collection(source_file)

    assert result.status == ImportStatus.IMPORTED
    assert result.collection.metadata.name == "Demo Loyalty API"
    assert result.collection.metadata.original_filename == "loyalty.json"
    assert result.collection.metadata.request_count == 3
    assert list(storage_dir.glob("*.tmp")) == []

    # Simulate application restart with a fresh service instance.
    restarted_service = CollectionLibraryService(storage_directory=storage_dir)
    loaded, errors = restarted_service.load_all_collections()

    assert errors == []
    assert len(loaded) == 1

    restored = loaded[0]
    assert restored.metadata.name == "Demo Loyalty API"
    assert len(restored.folders) == 1
    assert restored.folders[0].name == "Members"
    assert len(restored.folders[0].folders) == 1
    assert restored.folders[0].folders[0].name == "Nested Folder"

    nested_requests = restored.folders[0].folders[0].requests
    assert [req.method for req in nested_requests] == [HttpMethod.GET, HttpMethod.PATCH]
    assert nested_requests[0].params[0].key == "include"
    assert nested_requests[0].params[1].disabled is True
    assert nested_requests[0].auth.auth_type == "bearer"
    assert nested_requests[0].auth.details == (("token", MASKED_VALUE),)
    assert "hidden_bearer_token" not in str(nested_requests[0].auth)
    assert nested_requests[1].body_mode == "raw"
    assert restored.requests[0].name == "Health Check"
    assert restored.requests[0].method == HttpMethod.POST


def test_duplicate_collection_handling(tmp_path: Path) -> None:
    """Exact duplicates are skipped unless replaced; modified files coexist safely."""
    source_file = _write_json(tmp_path / "api.json", _sample_collection_dict("Orders API"))
    storage_dir = tmp_path / "library"
    service = CollectionLibraryService(storage_directory=storage_dir)

    first = service.import_collection(source_file)
    second = service.import_collection(source_file)
    replaced = service.import_collection(source_file, replace_duplicate=True)

    assert first.status == ImportStatus.IMPORTED
    assert second.status == ImportStatus.DUPLICATE_SKIPPED
    assert second.collection.metadata.collection_id == first.collection.metadata.collection_id
    assert replaced.status == ImportStatus.REPLACED
    assert replaced.collection.metadata.collection_id == first.collection.metadata.collection_id

    modified_file = _write_json(
        tmp_path / "api.json",
        _sample_collection_dict("Orders API", extra_request_name="Delete Order"),
    )
    third = service.import_collection(modified_file)
    assert third.status == ImportStatus.IMPORTED
    assert third.collection.metadata.collection_id != first.collection.metadata.collection_id

    loaded, errors = service.load_all_collections()
    assert errors == []
    assert len(loaded) == 2


def test_remove_collection_deletes_metadata_and_file(tmp_path: Path) -> None:
    """Removing a collection deletes both its index entry and stored JSON file."""
    source_file = _write_json(tmp_path / "sample.json", _sample_collection_dict("Billing"))
    storage_dir = tmp_path / "library"
    service = CollectionLibraryService(storage_directory=storage_dir)

    imported = service.import_collection(source_file)
    collection_id = imported.collection.metadata.collection_id
    saved_file = storage_dir / f"{collection_id}.json"
    assert saved_file.is_file()

    assert service.remove_collection("does-not-exist") is False
    assert service.remove_collection(collection_id) is True
    assert not saved_file.exists()
    assert source_file.is_file()

    loaded, errors = service.load_all_collections()
    assert loaded == []
    assert errors == []


def test_corrupted_collection_file_is_isolated(tmp_path: Path) -> None:
    """A corrupted saved collection should report an error without blocking valid ones."""
    good_file = _write_json(tmp_path / "good.json", _sample_collection_dict("Good API"))
    bad_file = _write_json(tmp_path / "bad.json", _sample_collection_dict("Bad API"))
    storage_dir = tmp_path / "library"
    service = CollectionLibraryService(storage_directory=storage_dir)

    service.import_collection(good_file)
    bad_result = service.import_collection(bad_file)
    bad_stored_path = storage_dir / f"{bad_result.collection.metadata.collection_id}.json"
    bad_stored_path.write_text("{not valid json", encoding="utf-8")

    loaded, errors = service.load_all_collections()
    assert len(loaded) == 1
    assert loaded[0].metadata.name == "Good API"
    assert len(errors) == 1
    assert errors[0].filename == "bad.json"


def test_missing_collection_file_is_isolated(tmp_path: Path) -> None:
    """A missing saved JSON file should be reported gracefully on restore."""
    good_file = _write_json(tmp_path / "good.json", _sample_collection_dict("Good API"))
    gone_file = _write_json(tmp_path / "gone.json", _sample_collection_dict("Gone API"))
    storage_dir = tmp_path / "library"
    service = CollectionLibraryService(storage_directory=storage_dir)

    service.import_collection(good_file)
    gone_result = service.import_collection(gone_file)
    (storage_dir / f"{gone_result.collection.metadata.collection_id}.json").unlink()

    loaded, errors = service.load_all_collections()
    assert len(loaded) == 1
    assert loaded[0].metadata.name == "Good API"
    assert len(errors) == 1
    assert "missing" in errors[0].reason.lower()


def test_corrupted_index_and_invalid_import_file(tmp_path: Path) -> None:
    """Corrupted index.json and invalid source files should fail cleanly."""
    storage_dir = tmp_path / "library"
    storage_dir.mkdir()
    (storage_dir / INDEX_FILE_NAME).write_text("broken-index", encoding="utf-8")

    service = CollectionLibraryService(storage_directory=storage_dir)
    loaded, errors = service.load_all_collections()
    assert loaded == []
    assert len(errors) == 1
    assert errors[0].filename == INDEX_FILE_NAME

    invalid_json = tmp_path / "invalid.json"
    invalid_json.write_text('{"not_postman": true}', encoding="utf-8")
    with pytest.raises(CollectionLibraryError, match="info"):
        service.import_collection(invalid_json)

    with pytest.raises(CollectionLibraryError, match="not found"):
        service.import_collection(tmp_path / "missing.json")


def test_http_method_from_raw_fallback() -> None:
    """Unknown or missing HTTP method strings should map cleanly."""
    assert HttpMethod.from_raw("post") == HttpMethod.POST
    assert HttpMethod.from_raw(None) == HttpMethod.GET
    assert HttpMethod.from_raw("CUSTOM") == HttpMethod.OTHER
