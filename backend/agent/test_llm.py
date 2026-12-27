from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:1234/v1",
    api_key="lm-studio"
)

response = client.chat.completions.create(
    model="qwen/qwen3-1.7b",
    messages=[
        {
            "role": "user",
            "content": "Hello! Explain your role in one sentence."
        }
    ],
    temperature=0.3
)

print(response.choices[0].message.content)