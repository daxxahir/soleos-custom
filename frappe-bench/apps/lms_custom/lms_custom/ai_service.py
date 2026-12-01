import json
import re
import requests
import frappe
from frappe import _


SYSTEM_PROMPT = (
	"You are an instructional designer. Given source training material, produce ONLY valid JSON "
	"matching this exact schema:\n"
	"{\n"
	'  "lesson_title": "string",\n'
	'  "learning_objectives": ["string", ...],\n'
	'  "lesson_summary": "string",\n'
	'  "lesson_content": "markdown string",\n'
	'  "suggested_activities": ["string", ...],\n'
	'  "quiz_title": "string",\n'
	'  "quiz_questions": [\n'
	'    {"question": "string", "options": [{"text": "string", "is_correct": true|false}], "explanation": "string"}\n'
	"  ]\n"
	"}\n"
	"Ensure each quiz question has at least 2 options and exactly 1 correct option."
)


def get_ai_config() -> dict:
	"""Load configurable AI provider settings without hardcoding keys or models."""
	settings = frappe.get_single("Soleos AI Settings")
	if not settings.enabled:
		frappe.throw(_("AI Content Generation is disabled in Soleos AI Settings."))

	api_key = settings.get_password("api_key", raise_exception=False) or (frappe.conf.get("lms_custom_ai_api_key") or frappe.conf.get("soleos_ai_api_key"))
	provider = settings.provider or ""
	model = (settings.model_name or "").strip()
	base_url = (settings.api_base_url or "").strip()

	if not provider:
		frappe.throw(_("AI Provider is not configured in Soleos AI Settings."))
	if not model and provider != "Custom Webhook":
		frappe.throw(_("Model Name is not configured in Soleos AI Settings."))
	if not api_key and provider != "Custom Webhook":
		frappe.throw(_("API Key is not configured in Soleos AI Settings or site_config."))

	return {
		"provider": provider,
		"api_base_url": base_url,
		"api_key": api_key,
		"model_name": model,
		"temperature": float(settings.temperature if settings.temperature is not None else 0.3),
		"timeout_seconds": int(settings.timeout_seconds or 45),
		"max_source_chars": int(settings.max_source_chars or 24000),
	}


def _extract_json_object(raw_text: str) -> dict:
	if not raw_text or not isinstance(raw_text, str):
		frappe.throw(_("AI returned an empty response."))

	text = raw_text.strip()
	fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
	if fence_match:
		text = fence_match.group(1)

	try:
		data = json.loads(text)
	except json.JSONDecodeError as exc:
		frappe.throw(_("AI returned malformed JSON: {0}").format(str(exc)))

	if not isinstance(data, dict):
		frappe.throw(_("AI response must be a JSON object."))
	return data


def validate_ai_generation_payload(payload: dict) -> dict:
	"""Validate structured lesson and quiz output from AI."""
	required_str = ("lesson_title", "lesson_summary", "lesson_content")
	for key in required_str:
		if not isinstance(payload.get(key), str) or not payload[key].strip():
			frappe.throw(_("AI response missing required non-empty field: {0}").format(key))

	objectives = payload.get("learning_objectives")
	if not isinstance(objectives, list) or not objectives:
		frappe.throw(_("AI response must include a non-empty 'learning_objectives' list."))

	activities = payload.get("suggested_activities") or []
	if not isinstance(activities, list):
		frappe.throw(_("'suggested_activities' must be a list."))

	questions = payload.get("quiz_questions") or []
	if not isinstance(questions, list) or not questions:
		frappe.throw(_("AI response must include at least one quiz question in 'quiz_questions'."))

	validated_questions = []
	for idx, q in enumerate(questions, start=1):
		if not isinstance(q, dict) or not (q.get("question") or "").strip():
			frappe.throw(_("Quiz question #{0} is missing 'question' text.").format(idx))
		opts = q.get("options") or []
		if not isinstance(opts, list) or len(opts) < 2:
			frappe.throw(_("Quiz question #{0} must have at least 2 options.").format(idx))
		correct_count = sum(1 for o in opts if isinstance(o, dict) and o.get("is_correct"))
		if correct_count < 1:
			frappe.throw(_("Quiz question #{0} must have at least 1 correct option.").format(idx))
		validated_questions.append({
			"question": q["question"].strip(),
			"options": [
				{"text": str(o.get("text", "")).strip(), "is_correct": bool(o.get("is_correct"))}
				for o in opts
				if str(o.get("text", "")).strip()
			],
			"explanation": str(q.get("explanation") or "").strip(),
		})

	return {
		"lesson_title": payload["lesson_title"].strip(),
		"learning_objectives": [str(x).strip() for x in objectives if str(x).strip()],
		"lesson_summary": payload["lesson_summary"].strip(),
		"lesson_content": payload["lesson_content"].strip(),
		"suggested_activities": [str(x).strip() for x in activities if str(x).strip()],
		"quiz_title": str(payload.get("quiz_title") or f"{payload['lesson_title'].strip()} Quiz").strip(),
		"quiz_questions": validated_questions,
	}


def _call_provider(config: dict, source_text: str) -> str:
	provider = config["provider"]
	timeout = config["timeout_seconds"]
	user_prompt = f"Source training content:\n\n{source_text[:config['max_source_chars']]}"

	if provider == "OpenAI-Compatible":
		url = (config["api_base_url"] or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
		resp = requests.post(
			url,
			headers={"Authorization": f"Bearer {config['api_key']}", "Content-Type": "application/json"},
			json={
				"model": config["model_name"],
				"temperature": config["temperature"],
				"messages": [
					{"role": "system", "content": SYSTEM_PROMPT},
					{"role": "user", "content": user_prompt},
				],
			},
			timeout=timeout,
		)
		resp.raise_for_status()
		return resp.json()["choices"][0]["message"]["content"]

	if provider == "Anthropic":
		url = (config["api_base_url"] or "https://api.anthropic.com/v1").rstrip("/") + "/messages"
		resp = requests.post(
			url,
			headers={
				"x-api-key": config["api_key"],
				"anthropic-version": "2023-06-01",
				"Content-Type": "application/json",
			},
			json={
				"model": config["model_name"],
				"max_tokens": 4096,
				"temperature": config["temperature"],
				"system": SYSTEM_PROMPT,
				"messages": [{"role": "user", "content": user_prompt}],
			},
			timeout=timeout,
		)
		resp.raise_for_status()
		return resp.json()["content"][0]["text"]

	if provider == "Google Gemini":
		base = (config["api_base_url"] or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
		url = f"{base}/models/{config['model_name']}:generateContent?key={config['api_key']}"
		resp = requests.post(
			url,
			headers={"Content-Type": "application/json"},
			json={
				"contents": [{"parts": [{"text": f"{SYSTEM_PROMPT}\n\n{user_prompt}"}]}],
				"generationConfig": {"temperature": config["temperature"]},
			},
			timeout=timeout,
		)
		resp.raise_for_status()
		return resp.json()["candidates"][0]["content"]["parts"][0]["text"]

	if provider == "Custom Webhook":
		if not config["api_base_url"]:
			frappe.throw(_("API Base URL is required for Custom Webhook provider."))
		headers = {"Content-Type": "application/json"}
		if config["api_key"]:
			headers["Authorization"] = f"Bearer {config['api_key']}"
		resp = requests.post(
			config["api_base_url"],
			headers=headers,
			json={"system": SYSTEM_PROMPT, "source_text": user_prompt, "model": config["model_name"]},
			timeout=timeout,
		)
		resp.raise_for_status()
		data = resp.json()
		return data if isinstance(data, str) else json.dumps(data)

	frappe.throw(_("Unsupported AI Provider: {0}").format(provider))


def generate_structured_training_content(source_text: str) -> dict:
	"""Call configured AI provider and return validated structured lesson & quiz data."""
	if not (source_text or "").strip():
		frappe.throw(_("Source text is required for AI generation."))

	config = get_ai_config()
	try:
		raw_response = _call_provider(config, source_text)
	except frappe.ValidationError:
		raise
	except Exception as exc:
		frappe.log_error(frappe.get_traceback(), "Soleos AI: Provider Request Failed")
		frappe.throw(_("AI provider request failed: {0}").format(str(exc)))

	parsed = _extract_json_object(raw_response)
	validated = validate_ai_generation_payload(parsed)
	validated["_metadata"] = {"provider": config["provider"], "model": config["model_name"]}
	return validated
