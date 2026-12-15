from langchain_core.messages import HumanMessage, ToolMessage

from app.services.post_generation.lang_chain_agent.nodes.lot_chooser_node import (
    search_exhausted,
    tools_router,
)
from app.services.post_generation.lang_chain_agent.tools import (
    MAX_LOT_PAGES,
    NO_MORE_PAGES,
    more_pages_available,
    stop_paging_message,
)


def test_empty_catalog_tells_the_model_to_stop():
    text = stop_paging_message(
        page=365,
        total_pages=0,
        reason="The auction API returned an empty page, so there are no further lots.",
    )
    assert text.startswith(NO_MORE_PAGES)
    assert "Try page" not in text
    assert "page 366" not in text
    assert "jump" not in text.lower()


def test_more_pages_stop_at_catalog_end_and_at_the_cap():
    assert more_pages_available(1, 10) is True
    assert more_pages_available(10, 10) is False
    assert more_pages_available(3, 0) is True
    assert more_pages_available(MAX_LOT_PAGES, 100) is False
    assert more_pages_available(MAX_LOT_PAGES - 1, 100) is True


def test_error_without_messages_is_shown_to_the_user():
    assert tools_router({"is_error": True, "error_message": "No auction lots matched these filters"}) == "send_error_to_user"


def test_search_exhausted_reads_the_stop_marker():
    assert search_exhausted(
        [ToolMessage(content=f"{NO_MORE_PAGES}. Do not call get_page_of_lots again.", tool_call_id="1")]
    )
    assert search_exhausted([HumanMessage(content="keep going")]) is False
    assert search_exhausted(
        [HumanMessage(content=f"Stop only when a tool result contains {NO_MORE_PAGES}.")]
    ) is False
