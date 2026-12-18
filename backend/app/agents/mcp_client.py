import json
from typing import Any, Dict, List

from mcp import Client

from app.core.exceptions import AuthorizationError, ResqGridError
from app.mcp.auth.guard import MCPCallerContext, bind_caller_context
from app.mcp.server import mcp_server


class AgentMCPGateway:
    """Standardized MCP client interface used by AI agents to invoke RESQGRID MCP SERVER tools.

    Ensures every agent operation flows through the MCP protocol, RBAC permissions,
    validation, and persistent audit logging rather than direct DB queries.
    """

    def __init__(self, agent_name: str, caller_role: str = "logistics_operator", user_id: str = "agent-runtime") -> None:
        self.agent_name = agent_name
        self.caller_role = caller_role
        self.user_id = user_id
        self._active_client: Client | None = None

    def _caller(self) -> MCPCallerContext:
        return MCPCallerContext(
            caller_user_id=self.user_id,
            caller_role=self.caller_role,
            caller_agent=self.agent_name,
            authenticated=True,
            transport="in_memory",
        )

    async def __aenter__(self) -> "AgentMCPGateway":
        self._ctx_cm = bind_caller_context(self._caller())
        self._ctx_cm.__enter__()
        self._client_cm = Client(mcp_server)
        self._active_client = await self._client_cm.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        try:
            if hasattr(self, "_client_cm"):
                await self._client_cm.__aexit__(exc_type, exc, tb)
        finally:
            self._active_client = None
            if hasattr(self, "_ctx_cm"):
                self._ctx_cm.__exit__(exc_type, exc, tb)

    async def list_tools(self) -> List[str]:
        if self._active_client is not None:
            result = await self._active_client.list_tools()
            return [t.name for t in result.tools]
        with bind_caller_context(self._caller()):
            async with Client(mcp_server) as client:
                result = await client.list_tools()
                return [t.name for t in result.tools]

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any] | None = None) -> Dict[str, Any]:
        args = arguments or {}
        if self._active_client is not None:
            result = await self._active_client.call_tool(tool_name, args)
        else:
            with bind_caller_context(self._caller()):
                async with Client(mcp_server) as client:
                    result = await client.call_tool(tool_name, args)
        if getattr(result, "is_error", getattr(result, "isError", False)):
            err_text = result.content[0].text if result.content else "MCP tool execution error"
            if "permission" in err_text.lower() or "forbidden" in err_text.lower() or "approval" in err_text.lower():
                raise AuthorizationError(err_text)
            raise ResqGridError(err_text)
        if not result.content:
            return {}
        raw_text = getattr(result.content[0], "text", "{}")
        try:
            parsed = json.loads(raw_text)
            return parsed if isinstance(parsed, dict) else {"result": parsed}
        except json.JSONDecodeError:
            return {"text": raw_text}

    async def read_resource(self, uri: str) -> Dict[str, Any]:
        with bind_caller_context(self._caller()):
            async with Client(mcp_server) as client:
                result = await client.read_resource(uri)
                if not result.contents:
                    return {}
                raw_text = getattr(result.contents[0], "text", "{}")
                try:
                    return json.loads(raw_text)
                except json.JSONDecodeError:
                    return {"text": raw_text}

    async def get_prompt_text(self, prompt_name: str, arguments: Dict[str, Any] | None = None) -> str:
        with bind_caller_context(self._caller()):
            async with Client(mcp_server) as client:
                res = await client.get_prompt(prompt_name, arguments or {})
                if res.messages and hasattr(res.messages[0].content, "text"):
                    return res.messages[0].content.text
                return ""
