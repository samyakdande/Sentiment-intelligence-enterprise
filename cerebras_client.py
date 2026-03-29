from openai import OpenAI
import os

def get_cerebras_client():
    return OpenAI(
        api_key=os.getenv("CEREBRAS_API_KEY"),
        base_url="https://api.cerebras.ai/v1"
    )


def run_cerebras(prompt, model="llama3.1-8b"):
    client = get_cerebras_client()

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are a precise product sentiment analyst."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.2,
    )

    return response.choices[0].message.content
