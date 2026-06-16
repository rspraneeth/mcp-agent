import asyncio
import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

MODEL = "qwen2.5:7b"  # swap to "qwen2.5:7b" once it's pulled

server_params = StdioServerParameters(
    command="python",
    args=[r"C:\Projects\mcp-learning\server.py"],
)


def mcp_tools_to_ollama(mcp_tools):
    """Convert MCP tool schemas into the format Ollama expects."""
    ollama_tools = []
    for tool in mcp_tools:
        ollama_tools.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.inputSchema,
            },
        })
    return ollama_tools


async def main():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # get tools FROM the server, reshape for Ollama
            mcp_tools = (await session.list_tools()).tools
            tools = mcp_tools_to_ollama(mcp_tools)

            # messages = [{"role": "user", "content": "What is 6 minus 2?"}]
            # messages = [{"role": "user", "content": "Use the subtract tool to compute subtract of 6 and 2."}]
            # messages = [{"role": "user", "content": "Use the subtract tool to compute subtract of 6231 and 4087."}]
            messages = [{"role": "user", "content": "What is the account balance for user alice123?"}]

            max_steps = 5
            for step in range(max_steps):
                response = ollama.chat(model=MODEL, messages=messages, tools=tools)
                message = response["message"]
                messages.append(message)

                if not message.tool_calls:
                    print("\nFINAL ANSWER:", message.content)
                    break

                for call in message.tool_calls:
                    name = call.function.name
                    args = call.function.arguments or {}
                    print(f"\n[model wants to call: {name} with args: {args}]")

                    # run the tool ON THE SERVER instead of locally
                    try:
                        result = await session.call_tool(name, args)
                        output = result.content[0].text
                    except Exception as e:
                        output = f"ERROR running {name}: {e}"
                    print(f"[server returned: {output}]")

                    messages.append({"role": "tool", "name": name, "content": str(output)})
            else:
                print("\n[stopped: hit max steps without a final answer]")


asyncio.run(main())