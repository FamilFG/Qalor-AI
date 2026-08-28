# 📄 Backend Integration Specification: QalorAI AI Microservice

This document is prepared for the Core Backend team (Java Spring Boot / Node.js / Go) to integrate the **QalorAI** AI microservice.

---

## 🛠 1. General Integration Parameters

* **Base URL:** `http://<ai-service-host>:8000`
* **Endpoints:** 
  * `POST /ai/chat` (Standard text/image analysis)
  * `POST /ai/chat/stream` (Server-Sent Events streaming)
  * `POST /ai/voice` (Multipart voice transcription & analysis)
* **Headers:** 
  * `Content-Type: application/json`
  * `X-Internal-API-Key: <INTERNAL_API_KEY>`

---

## 📥 2. Request Payload to AI Microservice

```json
{
  "message": "səhər 2 yumurta və avokado tostu yedim",
  "image_base64": null,         // Base64 string if food photo attached, otherwise null
  "product_barcode": null,      // Barcode string if scanned, otherwise null
  "product_name": null,         // Explicit search query, otherwise null
  "language": "auto",           // "auto" | "az" | "ru" | "en"
  "history": [                  // Last 6-10 chat messages from active session
    { "role": "user", "content": "Dünən pizza yedim" },
    { "role": "assistant", "content": "Qeydə alındı! Pizzada təxminən 1500 kkal var." }
  ],
  "user_profile": {             // User metadata from 'users' table
    "age": 28,
    "weight_kg": 75.5,
    "goal": "weight_loss",
    "allergies": "peanut",
    "custom_notes": null
  }
}
```

---

## 📤 3. Response Payload from AI Microservice

```json
{
  "answer": "Səhər yeməyiniz uğurla qeydə alındı: 🔥 360 Kalori, 💪 17q Zülal, 🧈 22q Yağ, 🍞 23q Karbohidrat.",
  "intent": "LOG_MEAL",          // "LOG_MEAL" | "QUERY_NUTRITION" | "OFF_TOPIC"
  "meal_type": "breakfast",      // "breakfast" | "lunch" | "dinner" | "snack" | null
  "estimated_macros": {
    "calories": 360.0,
    "protein": 17.0,
    "fat": 22.0,
    "carbs": 23.0,
    "fiber": 5.0,
    "sugar": 2.0,
    "sodium": 280.0,
    "water_ml": null
  },
  "product_found": false,
  "product": null,
  "logged_items": [
    {
      "item_name": "Yumurta (2 ədəd)",
      "weight_g": 110.0,
      "calories": 140.0,
      "protein": 12.0,
      "fat": 10.0,
      "carbs": 1.0,
      "fiber": 0.0,
      "sugar": 0.0,
      "sodium": 140.0
    },
    {
      "item_name": "Avokado tostu",
      "weight_g": 120.0,
      "calories": 220.0,
      "protein": 5.0,
      "fat": 12.0,
      "carbs": 22.0,
      "fiber": 5.0,
      "sugar": 2.0,
      "sodium": 140.0
    }
  ],
  "vision_items": null,
  "suggestions": [
    "Şəkərsiz yaşıl çay",
    "Portağal şirəsi (200ml)"
  ]
}
```

---

## 💾 4. Backend Business Logic Guide

### 🟢 `intent == "LOG_MEAL"`
1. Display `answer` in chat.
2. If `logged_items` is provided and non-empty:
   * Store individual items in the database (e.g. `meal_items` table linked to the meal log) so users can edit or delete specific ingredients in the mobile UI.
3. Save total entry in `food_diary` (`calories`, `protein`, `fat`, `carbs`, `fiber`, `sugar`, `sodium`, `meal_type`).
4. Pass `suggestions` as interactive quick-reply chips to the client.

### 🔵 `intent == "QUERY_NUTRITION"`
1. Save conversation turn to `chat_messages`.
2. Do not insert records into `food_diary`.

### 🔴 `intent == "OFF_TOPIC"`
1. Display refusal text in chat.
2. Do not insert records into `food_diary`.

---

## ⚡ 5. Real-Time Streaming (`POST /ai/chat/stream`)

For streaming responses token-by-token:
```http
POST /ai/chat/stream HTTP/1.1
Host: <ai-service-host>:8000
Content-Type: application/json
X-Internal-API-Key: <INTERNAL_API_KEY>

{
  "message": "How many calories in a bowl of borscht?"
}
```
**Response Format (SSE):**
```
data: {"token": "A"}

data: {"token": " standard"}

data: {"token": " bowl..."}

data: [DONE]
```
