# scrapingrabbit-haystack

[ScrapingRabbit](https://scrapingrabbit.com) for [Haystack](https://haystack.deepset.ai):

- `ScrapingRabbitToolset`: one Tool per API endpoint for Haystack Agents and chat generators. That covers YouTube, TikTok and X transcripts, YouTube comments and channels, Instagram, TikTok and Snapchat profiles, Amazon and Walmart products, Google News, Maps, Trends and autocomplete, App Store, SEO data (domain authority, traffic, age) and email verification.
- `ScrapingRabbitTranscriptFetcher`: a pipeline component that turns YouTube links into Documents for indexing and RAG.

Both are built on the [`scrapingrabbit`](https://pypi.org/project/scrapingrabbit/) SDK, and the tools come from its endpoint list, so they match the live API.

## Install

```bash
pip install scrapingrabbit-haystack
```

Get an API key at [scrapingrabbit.com/login](https://scrapingrabbit.com/login) (1,000 free credits, no card) and set `SCRAPINGRABBIT_API_KEY`.

## Agent with tools

```python
from haystack.components.agents import Agent
from haystack.components.generators.chat import OpenAIChatGenerator
from haystack.dataclasses import ChatMessage
from haystack_integrations.tools.scrapingrabbit import ScrapingRabbitToolset

agent = Agent(
    chat_generator=OpenAIChatGenerator(model="gpt-5-mini"),
    tools=ScrapingRabbitToolset(include=["youtube_transcript", "youtube_comment_extractor"]),
)
result = agent.run(messages=[ChatMessage.from_user(
    "Summarise https://www.youtube.com/watch?v=dQw4w9WgXcQ and what commenters think of it."
)])
print(result["messages"][-1].text)
```

Without `include` you get one tool per endpoint in the installed `scrapingrabbit` SDK, well over 100 tools (`pip install -U scrapingrabbit` adds the newest ones). A short list helps the model choose and saves prompt tokens.

| Option | Default | |
|---|---|---|
| `api_key` | `Secret.from_env_var("SCRAPINGRABBIT_API_KEY")` | Read on the first tool call. Saved pipelines store the variable name, never the key. |
| `include` | all | Tool names, for example `["tiktok_profile_viewer"]` (the SDK's `scrapingrabbit.ENDPOINTS`). |
| `max_chars` | `60000` | Longer results are cut, with a note that the last record is incomplete. Minimum 1000. |

When the API refuses a call (bad link, no captions, rate limit), the tool raises `CODE: message (failed calls are not charged)`. A Haystack Agent passes that to the model as a tool error and keeps going. A client-side timeout is reported without the "not charged" note, because the API may still have finished the call.

## Transcripts as Documents

```python
from haystack_integrations.components.fetchers.scrapingrabbit import ScrapingRabbitTranscriptFetcher

fetcher = ScrapingRabbitTranscriptFetcher()
out = fetcher.run(urls=["https://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://youtu.be/jNQXAC9IVRw"])
out["documents"]  # one Document per video: transcript text, meta url, video_id, language, is_auto_generated
out["failed"]     # videos that returned no transcript, with code and message (not charged)
```

Each video is charged only when it returns a transcript (see [scrapingrabbit.com/pricing](https://scrapingrabbit.com/pricing) for credits per call). Pass `raise_on_failure=True` to stop at the first failure instead of skipping it. It works in any pipeline, for example in front of a `DocumentSplitter` and a document writer.

## Also available

[Python client](https://github.com/scrapingrabbit/scrapingrabbit-python) · [LangChain](https://github.com/scrapingrabbit/langchain-scrapingrabbit) · [LlamaIndex](https://github.com/scrapingrabbit/llama-index-tools-scrapingrabbit) · [CrewAI](https://github.com/scrapingrabbit/crewai-scrapingrabbit) · [Vercel AI SDK](https://github.com/scrapingrabbit/ai-sdk-scrapingrabbit) · [MCP server](https://github.com/scrapingrabbit/scrapingrabbit-mcp) · [API docs](https://scrapingrabbit.com/docs)

## Develop

```bash
pip install -e .
python -m unittest discover -s tests   # runs everything against a local fake API, including a real Haystack Agent loop
```

Release: bump `version` in pyproject.toml and push a matching tag (`v0.1.0`). The publish workflow uses PyPI trusted publishing.

## License

MIT
