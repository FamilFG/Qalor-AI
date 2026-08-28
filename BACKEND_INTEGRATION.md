# 📄 Backend Integration Specification: QalorAI AI Microservice

This technical specification is prepared by the **AI Engineer** for the Core Backend team (Java Spring Boot / Node.js / Go).

The AI Microservice (Python FastAPI) is fully developed, tested, and operational. It handles text analysis, voice processing, food image evaluation, macronutrient calculation (Calories, Protein, Fat, Carbs), and intent classification.

---

## 🛠 1. General Integration Parameters

* **Base URL:** `http://<ai-service-host>:8000`
* **Endpoint:** `POST /ai/chat` (or `POST /chat`)
* **Headers:** 
  * `Content-Type: application/json`
  * `X-Internal-API-Key: <INTERNAL_API_KEY>` (Secures internal microservice communication)

---

## 📥 2. Request Payload to AI Microservice

When a mobile app user sends a message, the **Core Backend** fetches the user profile and recent chat history from its database (PostgreSQL/MongoDB) and transmits the following JSON payload:

```json
{
  "message": "User text message or transcribed audio query",
  "image_base64": null,         // Base64 string if a food image is attached, otherwise null
  "product_barcode": null,      // Barcode string if scanned, otherwise null
  "product_name": null,         // Explicit product name selected from search, otherwise null
  "language": "auto",           // "auto" | "az" | "ru" | "en"
  "history": [                  // Last 6-10 chat messages from database
    { "role": "user", "content": "I ate pizza yesterday" },
    { "role": "assistant", "content": "Got it! A standard pizza slice is roughly 1500 kcal total." }
  ],
  "user_profile": {             // User metadata from 'users' table
    "age": 28,
    "weight_kg": 75.5,
    "goal": "weight_loss",
    "allergies": "gluten",
    "custom_notes": "vegan"
  }
}
```

### 🔹 Core Backend Responsibilities:
1. **User Profile (`user_profile`)**: Query the `users` table on each request to populate age, weight, health goals, and allergies.
2. **Chat Context (`history`)**: Fetch the **last 6–10 messages** from `chat_messages` for the active conversation session to provide short-term context.
3. **Voice Messages (Audio)**: Transcribe incoming audio via Speech-to-Text (or route to `/ai/voice`) and populate `message`.
4. **Food Images**: Convert uploaded food photos into a `base64` string and supply in `image_base64`.

---

## 📤 3. Response Payload from AI Microservice

The AI microservice returns the following JSON response:

```json
{
  "answer": "Calculated for a ~250g bowl of Borscht: 🔥 250 Calories, 💪 10g Protein, 🧈 15g Fat, 🍞 30g Carbohydrates...",
  "intent": "LOG_MEAL",          // "LOG_MEAL" | "QUERY_NUTRITION" | "OFF_TOPIC"
  "meal_type": "lunch",          // "breakfast" | "lunch" | "dinner" | "snack" | null
  "estimated_macros": {
    "calories": 250.0,
    "protein": 10.0,
    "fat": 15.0,
    "carbs": 30.0
  },
  "product_found": false,
  "product": null,
  "vision_items": null
}
```

---

## 💾 4. Database Persistence & Business Logic

Upon receiving the AI response, the Core Backend executes business logic based on the `intent` field:

### 🟢 Scenario 1: `intent == "LOG_MEAL"` (User logged food consumption)
1. Display the response message (`answer`) to the user in chat.
2. **Food Diary Logging**:
   * If `estimated_macros.calories != null` ➔ Automatically insert a new record into `food_diary` (or `meals`) table (`calories`, `protein`, `fat`, `carbs`, `meal_type`, `created_at`).
   * If `estimated_macros.calories == null` ➔ **DO NOT create an empty diary entry**. This indicates the AI is requesting clarification on portion size or ingredients. Display `answer` in chat and await user reply.

### 🔵 Scenario 2: `intent == "QUERY_NUTRITION"` (Nutritional Q&A / Advice)
1. Save user message and AI response (`answer`) to `chat_messages`.
2. Do not write to the food diary.

### 🔴 Scenario 3: `intent == "OFF_TOPIC"` (Non-nutrition queries / Refusal)
1. Display the refusal text (`answer`) in chat.
2. Do not write to the food diary.

---

## 📋 5. Backend Engineer Checklist

- [ ] **Database Schema**: Implement `chat_messages` (conversation history) and `food_diary` (daily calorie/macro tracking) tables.
- [ ] **HTTP Client**: Implement client calling `POST /ai/chat` with `X-Internal-API-Key`.
- [ ] **Context Builder**: Build dynamic context builder aggregating `user_profile` and recent `history` for each outbound AI request.
- [ ] **Auto-Logging Logic**: Automatically insert into `food_diary` when `LOG_MEAL` is returned with valid non-null macros.
- [ ] **STT / Voice Pipeline**: Handle user voice input and route transcription to the AI service.
