# QalorAI — AI Service Features & Architecture 🚀

This document outlines the core technical architecture, intent classification mechanisms, fuzzy RAG pipeline, and advanced capabilities implemented in the **QalorAI** FastAPI AI microservice.

---

## 📌 1. Intent Detection & Itemized Logging (`logged_items`)
The AI analyzes incoming queries, detects the user's intent into 3 core categories, and returns structured data formatted for direct database logging:

* 🟢 **`LOG_MEAL` (Meal Logging)**: 
  - Extracts total macros and breaks complex meals into an itemized `logged_items` array (e.g. eggs, toast, butter, coffee).
  - Each item includes name, weight (`weight_g`), calories, protein, fat, carbohydrates, and optional fiber/sugar/sodium.
  - Automatically identifies meal category (`breakfast`, `lunch`, `dinner`, `snack`).
* 🔵 **`QUERY_NUTRITION` (Nutritional Q&A)**: 
  - Informational queries (e.g., *"How many calories are in 100g of almonds?"*). Returns standard reference figures without food diary logging.
* 🔴 **`OFF_TOPIC` (Irrelevant Topics)**: 
  - Guardrails block non-health queries (coding, math, general chat) with a localized, polite refusal message.

---

## 🧠 2. Dynamic Memory & Health Personalization
* **Stateless Conversational Memory:** Accepts previous dialog turns (`history`) to track continuous modifications (e.g. *"I ate 1 apple"*, then *"Add another one"*).
* **Allergy & Health Constraints:** User parameters (`age`, `weight_kg`, `goal`, `allergies`) are injected into the system prompt to issue warnings when meals contain allergens.

---

## 🇦🇿 3. Fuzzy & Phonetic RAG for National Dishes
* Authentic Azerbaijani dishes database ([ai/data/national_foods.json](file:///c:/Users/smart/OneDrive/Dokumenter/GitHub/Qalor-AI/ai/data/national_foods.json)) supporting:
  - **Phonetic Normalization**: Maps transliterations and special characters (`ə/e`, `ğ/g`, `ı/i`, `ö/o`, `ş/s`, `ü/u`, `ç/c`, `kh/x`).
  - **Stem & Inflection Resilience**: Accurately recognizes conjugated words (*"долму"*, *"dovğanı"*, *"paxlavanın"*).
  - **Multi-Dish Contexts**: Detects multiple regional dishes in a single sentence (e.g., *"dünən axşam dovğa və piti yedim"*).

---

## 🥄 4. Household Portion Conversions & Smart Suggestions
* Converts informal measurements into realistic gram weights:
  - 1 tablespoon = ~15g (oil: 14g, sour cream/butter: 20g).
  - 1 glass/cup = ~250ml (water/milk) / ~180g (cooked rice).
  - 1 bowl of soup = ~250-300g.
  - 1 slice of bread = ~30g (~80 kcal).
* **Interactive Suggestions (`suggestions`)**: Returns quick suggestion chips for preparation methods or common variations (e.g. `["Boiled (200g)", "Fried (150g)", "Mashed (150g)"]`).

---

## ⚡ 5. Real-Time Token Streaming (SSE)
* Dedicated `POST /ai/chat/stream` endpoint with `text/event-stream` for live UI token rendering.

---

## 🎙️ 6. Voice Control (Whisper STT)
* Multipart `/ai/voice` endpoint transcribing user voice audio (mp3/wav/ogg) via Whisper and executing full nutritional parsing.

---

## 🖼️ 7. Multi-Item Vision Analysis
* Images are compressed asynchronously and processed through **NVIDIA Vision**, outputting an array of detected ingredients with macro estimations.

---

## 🛡️ 8. Security & Rate Limiting
* Protected with `X-Internal-API-Key` using constant-time string comparison (`secrets.compare_digest`).
* Multi-tier rate limiting via SlowAPI (20 req/min for text, 10 req/min for audio).
