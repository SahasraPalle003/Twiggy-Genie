
import asyncio
import os
import httpx2

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    token = os.getenv("TWIGGY_TOKEN")

    if not token:
        raise ValueError("TWIGGY_TOKEN is missing")

    async with httpx2.AsyncClient(
        headers={"x-mcp-remote-auth": token}
    ) as http_client:

        async with streamable_http_client(
            "http://127.0.0.1:8001/mcp",
            http_client=http_client
        ) as (read_stream, write_stream):

            async with ClientSession(
                read_stream, write_stream
            ) as session:

                await session.initialize()

                result = await session.list_tools()

                print("\nConnected to Twiggy MCP Server!")
                print("\nAvailable tools:")

                for tool in result.tools:
                    print("-", tool.name)


if __name__ == "__main__":
    asyncio.run(main())
