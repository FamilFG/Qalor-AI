# QalorAI — AI Service

Official Python microservice built with **FastAPI** for smart calorie counting, food recognition via photo and voice, and RAG-based search for national dishes for the **QalorAI** application.

The Java (Spring Boot) backend interacts with this microservice via a secured REST API (`X-Internal-API-Key`).

📄 **[AI Features & Capabilities](AI_FEATURES.md)** | **[Java Backend Integration Guide](BACKEND_INTEGRATION.md)**

---

## 🌟 Key Features

- **Intent Detection Engine**:
  - `LOG_MEAL`: Extracts macronutrients (Calories, Protein, Fat, Carbs), meal types (`breakfast`, `lunch`, `dinner`, `snack`), and portion sizes for automated database logging.
  - `QUERY_NUTRITION`: Answers health and diet questions, compares product nutrition facts, and provides tailored recommendations.
  - `OFF_TOPIC`: Politely refuses off-topic queries, featuring guardrails against logical riddles and math puzzles.
- **RAG for Azerbaijani National Dishes (`ai/national_foods.py`)**:
  - Local database of authentic Azerbaijani dishes (Dovga, Piti, Shah Plov, Qutab, Pakhlava, etc.) with multi-dish search support for comparisons in a single request.
- **Comprehensive Food Search**:
  - Integrated with **OpenFoodFacts API** and fallback search via **USDA FoodData Central API**.
  - Two-tier caching (in-memory `TTLCache` + `Redis` support).
- **Multimodality**:
  - Food analysis from photos via **NVIDIA Vision API**.
  - Voice message recognition (STT) via **NVIDIA Whisper API** (`/ai/voice`).
- **Robustness & Localization**:
  - Automatic language detection (Azerbaijani, Russian, English) and localized responses.

---

## 📁 Project Structure

```
qalorai-ai/
├── main.py                  # FastAPI entry point, CORS, Rate Limiting (SlowAPI)
├── config.py                # Pydantic Settings configuration (.env)
├── requirements.txt         # Python dependencies
├── .env                     # Environment variables (API keys)
├── ai/
│   ├── router.py            # Endpoints: POST /ai/chat, POST /ai/voice
│   ├── security.py          # X-Internal-API-Key validation
│   ├── schemas.py           # Pydantic request and response schemas
│   ├── nvidia_client.py     # NVIDIA NIM client (Text, Vision, Audio)
│   ├── food_client.py       # OpenFoodFacts & USDA API + Redis/TTL cache
│   ├── national_foods.py    # Azerbaijani cuisine RAG search engine
│   ├── prompts.py           # System Prompt & post-parsing recovery
│   └── data/
│       └── national_foods.json # National dishes knowledge base for RAG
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
NVIDIA_MODEL=meta/llama-3.1-8b-instruct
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
# Model integration test
python scripts/test_models.py

# Run comprehensive 20-scenario production evaluation suite
python scripts/run_checklist_eval.py
```

---

## 📡 API Endpoints

### 1. `POST /ai/chat` — Text and Photo Chat
Header: `X-Internal-API-Key: qalorai-secret-key-123`

```json
{
  "message": "dünən axşam dovğa və piti yedim",
  "language": "auto"
}
```

### 2. `POST /ai/voice` — Voice Chat (Multipart / Form-Data)
Accepts an audio file (mp3/wav/ogg) alongside history and profile parameters. The microservice transcribes the audio via Whisper and executes the full analysis pipeline.

---

## ☕ Java (Spring Boot) Integration

In the Java backend, the microservice is called via `WebClient` or `RestClient` with the mandatory header:

```java
HttpHeaders headers = new HttpHeaders();
headers.set("X-Internal-API-Key", "qalorai-secret-key-123");
headers.setContentType(MediaType.APPLICATION_JSON);
```
