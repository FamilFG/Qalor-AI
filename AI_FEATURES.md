# QalorAI — AI Service Features & Capabilities 🚀

This document describes the key technical features, security policies, and **Phase 2 (Extended)** architecture implemented in the Python FastAPI AI microservice for the **QalorAI** project.

---

## 📌 1. Intent Detection & Extraction (JSON Output & Intent Engine)
The AI analyzes every incoming request, categorizes the user's intent into one of 3 categories, and returns a **structured JSON** response easily consumed by the Java backend:

* 🟢 **`LOG_MEAL` (Meal Logging)**: When a user states what they ate (via text or voice), the AI detects it, assigns a `meal_type` (`breakfast`, `lunch`, `dinner`, `snack`), and calculates numeric macro values (`calories`, `protein`, `fat`, `carbs`).
* 🔵 **`QUERY_NUTRITION` (Nutritional Q&A)**: When a user only requests information (e.g., *"How many calories are in an apple?"*). The system provides an informative answer without logging it to the food diary.
* 🔴 **`OFF_TOPIC` (Irrelevant Topics)**: Queries unrelated to nutrition and health are politely declined.

*Note: If a user logs a meal while also asking an off-topic question (e.g., "How many calories are in the Sun? By the way, I ate an apple this morning"), the system automatically prioritizes **meal logging (`LOG_MEAL`)** and ignores the off-topic component.*

---

## 🧠 2. Dynamic Memory & Personalization
* **Stateless Memory:** The Python API receives previous conversation history (`history`) within the JSON payload. If a user says *"I ate 1 apple"* followed by *"Add one more"*, the AI retains context and computes the correct total.
* **Health Profile:** The `user_profile` object sent within `ChatRequest` (age, weight, goal, **allergies**, custom notes) is directly integrated into the `SYSTEM_PROMPT`. This transforms the AI into a personalized dietitian capable of providing tailored warnings (e.g., peanut allergy alerts).

---

## 🎙️ 3. Voice Control (Voice-to-Text via Whisper)
* Users can upload audio files via the dedicated `/ai/voice` endpoint.
* **NVIDIA / OpenAI Whisper API** transcribes speech to text within seconds with high accuracy and feeds it into the core NLP pipeline, removing friction in the user flow.

---

## 🎯 4. Strict Domain Scope & Edge-Case Handling
* The AI assistant is **strictly specialized** in nutrition, calories, macronutrients, diets, fitness, and health topics.
* **Transliteration & Typos**: The AI seamlessly comprehends and logs transliterated or misspelled queries (e.g., *"obede pelemwni sjel"*).
* **Absurd Food Items**: If a user jokingly submits an impossible item like *"I ate 2 elephants"*, the system logs it as `LOG_MEAL` with 0 calories while maintaining conversational integrity.

---

## 🌐 5. Natural Multilingual Support (AZ / RU / EN)
* **Contextual Time Parsing**: Automatically maps time keywords (e.g., *"səhər"*, *"günorta"*, *"axşam"*, *"morning"*, *"evening"*) to the appropriate meal slot (`breakfast`, `lunch`, `dinner`).
* Responses are formatted natively in the user's selected or detected language.

---

## 🖼️ 6. Multi-Item Food Photo Analysis & Optimization
* **Multi-Item JSON Support**: When a user submits a photo of a mixed plate (e.g., pilaf, salad, and chicken), the Vision model returns an array of `vision_items`, detailing the name, estimated weight, and macros for each constituent item.
* Images are asynchronously resized to a maximum of 1024px in the background (`asyncio.to_thread`) before transmission.
* **Failover & Tenacity**: Requests to the NVIDIA NIM API automatically retry up to 3 times using the `tenacity` library.

---

## 🔍 7. Food Databases: OpenFoodFacts & USDA (Cascaded Search)
* When a user mentions or scans a specific product, the system first queries the international **OpenFoodFacts** database.
* **Fallback:** If OpenFoodFacts does not find a match, the system immediately falls back to the **USDA FoodData Central** database.

---

## ⚡ 8. High Performance, Caching & Rate Limiting
* All food database lookups are cached in memory for 1 hour (3600 seconds) using `cachetools`.
* **Anti-Spam (SlowAPI):** Request quotas per user/IP are enforced by FastAPI (e.g., 20 text requests/min, 10 voice requests/min) to safeguard system resources and API quotas.

---

## 🛡️ 9. Security
* Validates `X-Internal-API-Key` to block unauthorized external requests.
* Uses constant-time string comparison (`secrets.compare_digest`) instead of `==` to prevent **Timing Attacks**.

---

## 🧪 10. Automated Evaluation Pipeline
* `scripts/evaluate_prompts.py`: Automated testing script to validate AI logic and prompt behavior against test suites.
* 17+ edge-case scenarios in `scripts/test_cases.json` evaluate model robustness, logging errors automatically.
