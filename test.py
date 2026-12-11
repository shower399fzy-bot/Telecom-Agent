import asyncio
from urllib.parse import urlencode
from rich import print
from langchain_mcp_adapters.client import MultiServerMCPClient
apiKey="d9929ae16e59377a1e65df374613af1b"

async def main():
    query = urlencode({"key": apiKey})
    client = MultiServerMCPClient({
        "tianapi": {
            "url": f"https://mcp.tianapi.com/12fd7mbm/index?{query}",
            "transport": "sse",
        },
    })

    tools = await client.get_tools()
    for tool in tools:
        print(tool.name)
        print(tool.description)
        print(tool.args)


if __name__ == "__main__":
    asyncio.run(main())