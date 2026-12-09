import json
from datetime import timedelta
from typing import Any

from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import CallToolResult, TextContent

from zotero_mcp.server import build_server


def narrow_structured(result: CallToolResult) -> dict[str, Any]:
    assert result.structuredContent is not None
    return result.structuredContent


def text_content(result: CallToolResult) -> str:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


def test_attachment_upload_success_list_does_not_collide_with_write_schema(library, zot, tmp_path):
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"pdf")
    zot.upload_attachments.return_value = {
        "success": [{"key": "NEW00001"}],
        "failure": [],
        "unchanged": [],
    }
    result = library.attach_file("ABCD1234", str(path))
    assert result["ok"] is True
    assert result["status"] == "success"
    assert result["key"] == "NEW00001"
    assert result["results"][0]["status"] == "success"
    assert "upload" not in result


async def test_protocol_attachment_upload_success_list_is_schema_compatible(library, zot, tmp_path):
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"pdf")
    zot.upload_attachments.return_value = {
        "success": [{"key": "NEW00001"}],
        "failure": [],
        "unchanged": [],
    }
    async with create_connected_server_and_client_session(
        build_server(library), read_timeout_seconds=timedelta(seconds=10)
    ) as session:
        result = await session.call_tool(
            "zotero_attach_file",
            {"parent_key": "ABCD1234", "file_path": str(path)},
        )
    assert result.isError is False
    structured = narrow_structured(result)
    assert structured["key"] == "NEW00001"
    assert "upload" not in structured
    assert json.loads(text_content(result)) == structured


async def test_protocol_attachment_upload_none_is_unknown_with_key_and_stage(
    library, zot, tmp_path
):
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"pdf")
    zot.upload_attachments.return_value = None
    async with create_connected_server_and_client_session(
        build_server(library), read_timeout_seconds=timedelta(seconds=10)
    ) as session:
        result = await session.call_tool(
            "zotero_attach_file",
            {"parent_key": "ABCD1234", "file_path": str(path)},
        )
    assert result.isError is True
    structured = narrow_structured(result)
    assert structured["status"] == "unknown"
    assert structured["key"] == "NEW00001"
    assert structured["results"][0]["stage"] == "upload"
    assert structured["error"]["code"] == "UNKNOWN_WRITE_RESULT"
    assert structured["error"]["retryable"] is False
    assert json.loads(text_content(result)) == structured


async def test_protocol_add_missing_batch_result_is_unknown_but_keeps_success(library, zot):
    zot.create_items.return_value = {"success": {"0": "NEW00001"}, "failed": {}}
    async with create_connected_server_and_client_session(
        build_server(library), read_timeout_seconds=timedelta(seconds=10)
    ) as session:
        result = await session.call_tool(
            "zotero_add_items",
            {"items": [{"itemType": "book"}, {"itemType": "book"}]},
        )
    assert result.isError is True
    structured = narrow_structured(result)
    assert structured["status"] == "unknown"
    assert structured["results"][0]["key"] == "NEW00001"
    assert structured["results"][1]["status"] == "unknown"
    assert structured["error"]["code"] == "UNKNOWN_WRITE_RESULT"
    assert json.loads(text_content(result)) == structured


def test_interrupted_batch_marks_only_current_item_unknown(library, zot):
    zot.update_item.side_effect = [True, ConnectionError("dropped")]
    result = library.batch_update_tags(["ABCD1234", "SECOND02", "THIRD003"], add=["new"])
    assert result["status"] == "unknown"
    assert [entry["status"] for entry in result["results"]] == [
        "success",
        "unknown",
        "pending",
    ]
    assert result["results"][1]["error"]["code"] == "UNKNOWN_WRITE_RESULT"
    assert result["results"][2] == {"input_index": 2, "key": "THIRD003", "status": "pending"}


async def test_protocol_interrupted_batch_is_error_with_completed_entries(library, zot):
    zot.update_item.side_effect = [True, ConnectionError("dropped")]
    async with create_connected_server_and_client_session(
        build_server(library), read_timeout_seconds=timedelta(seconds=10)
    ) as session:
        result = await session.call_tool(
            "zotero_batch_update_tags",
            {"item_keys": ["ABCD1234", "SECOND02", "THIRD003"], "add": ["new"]},
        )
    assert result.isError is True
    structured = narrow_structured(result)
    assert structured["status"] == "unknown"
    assert [entry["status"] for entry in structured["results"]] == [
        "success",
        "unknown",
        "pending",
    ]
    assert structured["results"][1]["error"]["code"] == "UNKNOWN_WRITE_RESULT"
    assert structured["results"][2]["key"] == "THIRD003"
    assert json.loads(text_content(result)) == structured


async def test_protocol_write_connection_is_unknown_and_not_retryable(library, zot):
    zot.update_item.side_effect = ConnectionError("dropped")
    async with create_connected_server_and_client_session(
        build_server(library), read_timeout_seconds=timedelta(seconds=10)
    ) as session:
        result = await session.call_tool(
            "zotero_update_item",
            {"item_key": "ABCD1234", "version": 7, "changes": {"title": "new"}},
        )
    assert result.isError is True
    structured = narrow_structured(result)
    assert structured["status"] == "unknown"
    assert structured["error"]["code"] == "UNKNOWN_WRITE_RESULT"
    assert structured["error"]["retryable"] is False
    assert json.loads(text_content(result)) == structured


def test_attachment_upload_empty_mapping_is_unknown_with_key(library, zot, tmp_path):
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"pdf")
    zot.upload_attachments.return_value = {}
    result = library.attach_file("ABCD1234", str(path))
    assert result["ok"] is False
    assert result["status"] == "unknown"
    assert result["key"] == "NEW00001"
    assert result["results"][0]["stage"] == "upload"
    assert result["error"]["code"] == "UNKNOWN_WRITE_RESULT"


def test_attachment_upload_disconnect_keeps_key_and_unknown_details(library, zot, tmp_path):
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"pdf")
    zot.upload_attachments.side_effect = ConnectionError("dropped")
    result = library.attach_file("ABCD1234", str(path))
    assert result["ok"] is False
    assert result["status"] == "unknown"
    assert result["key"] == "NEW00001"
    assert result["results"][0]["stage"] == "upload"
    assert result["error"]["code"] == "UNKNOWN_WRITE_RESULT"
    assert result["error"]["retryable"] is False
    assert "inspect" in result["error"]["message"]
