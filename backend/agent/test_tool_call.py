
from openai import OpenAI
import json

client = OpenAI(
    base_url="http://127.0.0.1:1234/v1",
    api_key="lm-studio"
)

tools = [
    {
        "type": "function",
        "function": {
            "name": "search_restaurants",
            "description": "Search for restaurants in a city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "City to search in"
                    },
                    "max_price": {
                        "type": "integer",
                        "description": "Maximum dish price"
                    }
                },
                "required": ["city", "max_price"]
            }
        }
    }
]

response = client.chat.completions.create(
    model="qwen/qwen3-1.7b",
    messages=[
        {
            "role": "user",
            "content": "Find restaurants in Hyderabad with dishes under 300 rupees."
        }
    ],
    tools=tools,
    tool_choice="auto"
)

message = response.choices[0].message

if message.tool_calls:
    for tool_call in message.tool_calls:
        print("Tool selected:", tool_call.function.name)
        print("Arguments:", json.loads(tool_call.function.arguments))
else:
    print("No tool call generated.")
    print("Model response:", message.content)
