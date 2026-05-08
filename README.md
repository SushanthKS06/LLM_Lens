# LLM Lens

Open-source observability layer for LLM-powered apps — 2-line SDK install, real-time cost/latency/quality analytics, AI-powered failure clustering, and prompt version diffing.

## Architecture

```mermaid
graph TB
    subgraph SDK
        Python[Python SDK]
        TypeScript[TypeScript SDK]
    end
    
    subgraph Ingestion
        API[FastAPI:8000]
        Kafka[Kafka]
    end
    
    subgraph Storage
        CH[ClickHouse]
        PG[PostgreSQL+pgvector]
    end
    
    subgraph Workers
        Embed[Embedding Worker]
        Judge[Judge Worker]
        Cluster[Clustering Worker]
        Alert[Alert Worker]
    end
    
    subgraph API
        REST[FastAPI:8001]
        WS[WebSocket]
    end
    
    subgraph Dashboard
        React[React Dashboard]
    end
    
    Python --> API
    TypeScript --> API
    API --> Kafka
    Kafka --> CH
    Kafka --> PG
    PG --> Embed
    PG --> Judge
    PG --> Cluster
    REST --> React
    WS --> React
```

## Quick Start

```bash
git clone https://github.com/yourusername/llm-lens.git
cd llm-lens
cp .env.example .env
docker compose up
open http://localhost:3000
```

## SDK Usage

### Python

```python
from llm_lens import init, observe

init(api_key="lk_your_key_here")

@observe
async def call_llm(prompt: str) -> str:
    response = await openai.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content
```

### TypeScript

```typescript
import { init, observe } from 'llm-lens'

init({ apiKey: 'lk_your_key_here' })

const callLLM = observe(async (prompt: string) => {
  const response = await openai.chat.completions.create({
    model: 'gpt-4o',
    messages: [{ role: 'user', content: prompt }],
  })
  return response.choices[0].message.content
})
```

## API Endpoints

- `GET /api/metrics/summary` - Summary metrics
- `GET /api/metrics/timeseries` - Time series data
- `GET /api/clusters` - Failure clusters
- `POST /api/alerts` - Create alert
- `WS /ws/live/{project_id}` - Real-time updates

## License

MIT
