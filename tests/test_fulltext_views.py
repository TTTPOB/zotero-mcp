"""Mock-only tests for stable attachment selection and indexed text views."""

from unittest.mock import call

import pytest
from pyzotero import ResourceNotFoundError

from zotero_mcp.errors import LibraryError
from zotero_mcp.fulltext import make_chunk, select_attachment, text_revision


def attachment(key: str, *, content_type: str = "application/pdf", title: str = ""):
    return {
        "key": key,
        "data": {
            "itemType": "attachment",
            "contentType": content_type,
            "title": title,
            "filename": f"{key}.pdf",
        },
    }


def test_unique_pdf_is_preferred_over_other_attachment(library, zot):
    zot.children.return_value = [
        attachment("SUPP0001", content_type="text/plain", title="Supplement"),
        attachment("PAPER001", title="Main paper"),
    ]
    zot.fulltext_item.side_effect = [
        ResourceNotFoundError("parent has no index"),
        {"content": "paper text"},
    ]

    result = library.get_item_fulltext("ABCD1234", max_characters=4)

    assert result["attachment_key"] == "PAPER001"
    assert zot.fulltext_item.call_args_list == [call("ABCD1234"), call("PAPER001")]


def test_matching_attachment_link_is_preferred_without_fetching_url(library, zot):
    zot.item.side_effect = lambda item_key: {
        "key": item_key,
        "data": {"itemType": "journalArticle"},
        "links": {
            "attachment": {
                "href": "http://127.0.0.1:23119/api/users/0/items/PAPER002/file",
            }
        },
    }
    zot.children.return_value = [attachment("PAPER001"), attachment("PAPER002")]
    zot.fulltext_item.side_effect = [
        ResourceNotFoundError("parent has no index"),
        {"content": "attachment text"},
    ]

    result = library.get_item_fulltext("ABCD1234")

    assert result["attachment_key"] == "PAPER002"
    assert zot.fulltext_item.call_args_list == [call("ABCD1234"), call("PAPER002")]


def test_non_candidate_attachment_does_not_override_ambiguity():
    candidates = [attachment("PAPER001"), attachment("PAPER002")]

    with pytest.raises(LibraryError) as caught:
        select_attachment(
            candidates,
            parent_key="ABCD1234",
            preferred_attachment_key="OTHER001",
        )

    assert caught.value.code == "FULLTEXT_ATTACHMENT_AMBIGUOUS"


def test_multiple_pdfs_return_limited_candidates_without_probing(library, zot):
    zot.children.return_value = [attachment(f"PDF{index:05d}") for index in range(1, 8)]
    zot.fulltext_item.side_effect = ResourceNotFoundError("parent has no index")

    with pytest.raises(LibraryError) as caught:
        library.get_item_fulltext("ABCD1234")

    error = caught.value
    assert error.code == "FULLTEXT_ATTACHMENT_AMBIGUOUS"
    assert error.details["candidate_count"] == 7
    assert len(error.details["candidates"]) == 5
    assert all(
        set(candidate) == {"attachment_key", "title", "filename", "content_type", "index_state"}
        for candidate in error.details["candidates"]
    )
    zot.fulltext_item.assert_called_once_with("ABCD1234")


def test_attachment_key_as_item_key_skips_parent_ambiguity(library, zot):
    zot.children.return_value = [attachment("PDF00001"), attachment("PDF00002")]
    zot.fulltext_item.return_value = {"content": "chosen"}

    result = library.get_item_fulltext("PDF00002")

    assert result["attachment_key"] == "PDF00002"
    zot.fulltext_item.assert_called_once_with("PDF00002")
    zot.children.assert_not_called()


def test_follow_up_read_uses_revision_and_rejects_changed_text(library, zot):
    original = "abcdefgh"
    changed = "abcXYZgh"
    zot.fulltext_item.side_effect = [{"content": original}, {"content": changed}]

    first = library.get_item_fulltext("ATTACH01", max_characters=3)
    assert first["text_revision"] == text_revision(original)
    assert first["next_offset"] == 3

    with pytest.raises(LibraryError) as caught:
        library.get_item_fulltext(
            "ATTACH01",
            offset=3,
            max_characters=3,
            text_revision=first["text_revision"],
        )
    assert caught.value.code == "FULLTEXT_REVISION_MISMATCH"
    assert caught.value.details["actual"] == text_revision(changed)
    assert zot.fulltext_item.call_args_list == [call("ATTACH01"), call("ATTACH01")]


def test_offsets_are_zero_based_unicode_code_points_and_coverage_is_explicit(library, zot):
    content = "甲𠮷乙丙"
    zot.fulltext_item.return_value = {
        "content": content,
        "indexedPages": 2,
        "totalPages": 5,
    }

    result = library.get_item_fulltext("ATTACH01", offset=1, max_characters=2)

    assert result["content"] == "𠮷乙"
    assert result["offset"] == 1
    assert result["next_offset"] == 3
    assert result["total_characters"] == 4
    assert not {"offset_unit", "offset_base", "index", "reading_coverage"} & set(result)
    assert result["index_coverage"] == {
        "indexed_pages": 2,
        "total_pages": 5,
        "indexed_chars": None,
        "total_chars": None,
    }


def test_index_coverage_reports_chars_without_pages(library, zot):
    zot.fulltext_item.return_value = {"content": "abcde", "indexedChars": 3, "totalChars": 7}

    result = library.get_item_fulltext("ATTACH01", max_characters=3)

    assert result["index_coverage"] == {
        "indexed_pages": None,
        "total_pages": None,
        "indexed_chars": 3,
        "total_chars": 7,
    }


def test_tail_chunk_reaches_end_without_claiming_full_coverage(library, zot):
    content = "甲乙丙丁"
    zot.fulltext_item.return_value = {"content": content}

    result = library.get_item_fulltext("ATTACH01", offset=2, max_characters=2)

    assert result["offset"] == 2
    assert result["next_offset"] is None
    assert result["total_characters"] == 4


def test_initial_chunk_covering_all_text_is_complete(library, zot):
    content = "甲乙"
    zot.fulltext_item.return_value = {"content": content}

    result = library.get_item_fulltext("ATTACH01", max_characters=2)

    assert result["offset"] == 0
    assert result["next_offset"] is None
    assert result["total_characters"] == 2


def test_offset_beyond_text_is_rejected_before_returning_invalid_interval():
    with pytest.raises(LibraryError) as caught:
        make_chunk(
            attachment_key="ATTACH01",
            response={"content": "甲乙"},
            content="甲乙",
            offset=3,
            max_characters=1,
        )

    assert caught.value.code == "FULLTEXT_OFFSET_OUT_OF_RANGE"
    assert caught.value.details == {"offset": 3, "total_characters": 2}


def test_unindexed_explicit_attachment_has_actionable_error(library, zot):
    zot.fulltext_item.side_effect = ResourceNotFoundError("unindexed")
    zot.item.side_effect = lambda item_key: {
        "key": item_key,
        "data": {"itemType": "attachment", "contentType": "application/pdf"},
    }

    with pytest.raises(LibraryError) as caught:
        library.get_item_fulltext("ATTACH01")

    assert caught.value.code == "FULLTEXT_NOT_INDEXED"
    assert caught.value.details == {"attachment_key": "ATTACH01", "reason": "not_indexed"}
