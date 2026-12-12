"""RecordingHandler: the tool handler the suite gives every turn. It records each call, and
answers with TOOL_RESULT, or raises HandlerError carrying HANDLER_ERROR_TEXT."""

from horkos.engines.tools import ToolCall, ToolResult

TOOL_RESULT_TEXT = "lookup result 7f3a"
"""The text of every result the handler returns. A harness whose model repeats tool results
sets ScenarioSetup.reply_contains to it, so the suite can check the result reached the model."""
HANDLER_ERROR_TEXT = "the lookup service is down"
"""The message of the error the handler raises in the TOOL_RAISES scenario."""
TOOL_RESULT = ToolResult(content=TOOL_RESULT_TEXT, data={"source": "contract", "hits": 1})
"""What the handler returns for every call, when it doesn't raise."""


class HandlerError(Exception):
    """The error the handler raises when told to, as a broken tool would."""


class RecordingHandler:
    """A ToolHandler that records every call it gets, in order."""

    def __init__(self, *, raises: bool = False) -> None:
        self.raises = raises
        """Whether each call raises HandlerError instead of returning TOOL_RESULT."""
        self.calls: list[ToolCall] = []
        """Every call the engine made, in order."""

    async def __call__(self, call: ToolCall, /) -> ToolResult:
        self.calls.append(call)
        if self.raises:
            raise HandlerError(HANDLER_ERROR_TEXT)
        return TOOL_RESULT
