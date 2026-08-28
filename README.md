# QalorAI — AI Service

Official Python microservice built with **FastAPI** for smart calorie counting, itemized meal breakdown, food recognition via photo and voice, and RAG-based search for national dishes for the **QalorAI** application.

The Java (Spring Boot) backend interacts with this microservice via a secured REST API (`X-Internal-API-Key`).

📄 **[AI Features & Architecture](AI_FEATURES.md)** | **[Java Backend Integration Guide](BACKEND_INTEGRATION.md)**

---

## 🌟 Key Features

- **Intent Detection Engine & Itemized Meal Logging**:
  - `LOG_MEAL`: Extracts total & individual food items (`logged_items`) with weights and macros (Calories, Protein, Fat, Carbs, Fiber, Sugar, Sodium), meal types (`breakfast`, `lunch`, `dinner`, `snack`) for automated database logging.
  - `QUERY_NUTRITION`: Answers health and diet questions, compares product nutrition facts, and provides tailored recommendations.
  - `OFF_TOPIC`: Politely refuses off-topic queries, featuring guardrails against logical riddles and math puzzles.
  - **Smart Suggestions**: Provides quick interactive suggestion chips (`suggestions`) for cooking methods or ambiguous ingredients.
- **Fuzzy & Transliteration RAG for Azerbaijani National Dishes (`ai/national_foods.py`)**:
  - Local database of authentic Azerbaijani dishes (Dovga, Piti, Shah Plov, Qutab, Pakhlava, Kufta Bozbash, Ovdukh, etc.) with stem and phonetic transliteration matching.
- **Comprehensive Food Search**:
  - Integrated with **OpenFoodFacts API** and fallback search via **USDA FoodData Central API**.
  - Two-tier caching (in-memory `TTLCache` + `Redis` support).
- **Multimodality & Real-time Streaming**:
  - Multi-item food analysis from photos via **NVIDIA Vision API**.
  - Voice message recognition (STT) via **NVIDIA Whisper API** (`/ai/voice`).
  - Real-time token streaming via Server-Sent Events (SSE) (`/ai/chat/stream`).
- **Robustness & Localization**:
  - Automatic language detection (Azerbaijani, Russian, English) and localized responses with household measurements (spoons, cups, bowls, slices).

---

## 📁 Project Structure

```
qalorai-ai/
├── main.py                  # FastAPI entry point, CORS, Rate Limiting (SlowAPI)
├── config.py                # Pydantic Settings configuration (.env)
├── requirements.txt         # Python dependencies
├── .env                     # Environment variables (API keys)
├── ai/
│   ├── router.py            # Endpoints: POST /ai/chat, /ai/chat/stream, /ai/voice
│   ├── security.py          # X-Internal-API-Key validation
│   ├── schemas.py           # Pydantic request and response schemas (FoodItem, Macros)
│   ├── nvidia_client.py     # NVIDIA NIM client (Text, Vision, Audio, SSE Stream)
│   ├── food_client.py       # OpenFoodFacts & USDA API + Redis/TTL cache
│   ├── national_foods.py    # Azerbaijani cuisine RAG search engine (Fuzzy/Stemming)
│   ├── prompts.py           # System Prompt, household portion rules & recovery
│   └── data/
│       └── national_foods.json # National dishes knowledge base for RAG
├── tests/
│   ├── test_enhancements.py # Unit tests for fuzzy search & itemized schemas
│   └── test_endpoints.py    # Integration tests for health, auth & stream
└── scripts/
    ├── evaluate_prompts.py        # Prompt evaluation against test_cases.json
    ├── run_checklist_eval.py      # Comprehensive 20-scenario production benchmark
    ├── test_cases.json            # Test query suite
    └── test_models.py             # AI provider integration test
```

---

## ⚙️ Environment Variables Setup (`.env`)

Create a `.env` file in the root directory:

```env
# NVIDIA NIM API Key (Get for free at https://build.nvidia.com)
NVIDIA_API_KEY=nvapi-...

# NVIDIA NIM Models
NVIDIA_MODEL=meta/llama-3.2-11b-vision-instruct
NVIDIA_VISION_MODEL=meta/llama-3.2-11b-vision-instruct

# Secret key protecting the microservice from unauthorized access
INTERNAL_API_KEY=qalorai-secret-key-123

# USDA API Key (default: DEMO_KEY)
USDA_API_KEY=DEMO_KEY

# Optional: Redis URL for distributed caching in production
REDIS_URL=redis://localhost:6379/0
```

---

## 🚀 Getting Started & Testing

### 1. Run with Docker Compose (Recommended for Production)
```bash
# Start FastAPI service and Redis container
docker-compose up -d --build

# Check container status
docker-compose ps
```
- Swagger Documentation: **http://localhost:8000/docs**
- Liveness Probe: **http://localhost:8000/health/liveness**
- Readiness Probe: **http://localhost:8000/health/readiness**

### 2. Local Setup (Development)
```bash
# Install dependencies
pip install -r requirements.txt

# Start development server
uvicorn main:app --reload --port 8000
```

### 3. Running Tests & Benchmarks
```bash
# Run pytest suite
python -m pytest tests/

# Model integration test
python scripts/test_models.py
```

---

## 📡 API Endpoints

### 1. `POST /ai/chat` (or `POST /chat`) — Text & Photo Chat
Header: `X-Internal-API-Key: qalorai-secret-key-123`

```json
{
  "message": "səhər 2 yumurta və avokado tostu yedim",
  "language": "auto"
}
```

### 2. `POST /ai/chat/stream` — Real-Time SSE Token Stream
Streams chunks formatted as `data: {"token": "..."}\n\n`.

### 3. `POST /ai/voice` — Voice Chat (Multipart / Form-Data)
Accepts audio files (mp3/wav/ogg), transcribes via Whisper, and processes with full intent & macro extraction.
