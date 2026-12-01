import json
from unittest.mock import patch
import frappe
from frappe.tests.utils import FrappeTestCase

from lms_custom.ai_authoring import (
	approve_ai_draft,
	create_ai_draft,
	edit_ai_draft,
	extract_source_for_ai_draft,
	generate_ai_draft_content,
	publish_ai_draft,
	submit_ai_draft_for_review,
)


VALID_AI_JSON = json.dumps({
	"lesson_title": "Solar PV Earthing & Surge Protection",
	"learning_objectives": [
		"Understand DC and AC earthing requirements",
		"Select appropriate SPD ratings for rooftop plants",
	],
	"lesson_summary": "Covers earthing resistance targets and surge protection placement.",
	"lesson_content": "## Earthing Basics\nMaintain earth resistance below 2 ohms for inverter safety.",
	"suggested_activities": ["Inspect a sample single-line diagram for SPD placement."],
	"quiz_title": "Earthing & SPD Quiz",
	"quiz_questions": [
		{
			"question": "What is the target earth resistance for solar inverter safety?",
			"options": [
				{"text": "Below 2 ohms", "is_correct": True},
				{"text": "Above 50 ohms", "is_correct": False},
			],
			"explanation": "Low impedance earthing ensures fault current dissipates safely.",
		}
	],
})


class TestSoleosLMSStep5B(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for email, role in (
			("lms_author@soleos.test", "Course Creator"),
			("lms_moderator@soleos.test", "Moderator"),
			("lms_student_only@soleos.test", "LMS Student"),
		):
			if not frappe.db.exists("User", email):
				frappe.get_doc({
					"doctype": "User",
					"email": email,
					"first_name": "Test",
					"last_name": role,
					"user_type": "System User" if role != "LMS Student" else "Website User",
					"roles": [{"role": role}],
				}).insert(ignore_permissions=True)

		self.course = frappe.db.get_value("LMS Course", {"title": "Test Step5B Course"}, "name")
		if not self.course:
			self.course = frappe.get_doc({
				"doctype": "LMS Course",
				"title": "Test Step5B Course",
				"short_introduction": "AI Course",
				"description": "Course for Step 5B",
				"published": 1,
			}).insert(ignore_permissions=True).name

		self.chapter = frappe.db.get_value("Course Chapter", {"course": self.course, "title": "Ch 5B"}, "name")
		if not self.chapter:
			self.chapter = frappe.get_doc({
				"doctype": "Course Chapter",
				"title": "Ch 5B",
				"course": self.course,
			}).insert(ignore_permissions=True).name

		settings = frappe.get_single("Soleos AI Settings")
		settings.enabled = 1
		settings.provider = "OpenAI-Compatible"
		settings.model_name = "configured-test-model"
		settings.api_key = "test-secret-key"
		settings.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def _upload_test_file(self, filename: str, content: bytes) -> str:
		f = frappe.get_doc({
			"doctype": "File",
			"file_name": filename,
			"content": content,
			"is_private": 1,
		}).insert(ignore_permissions=True)
		return f.file_url

	def test_01_file_upload_extract_generate_edit_approve_publish(self):
		frappe.set_user("lms_author@soleos.test")
		file_url = self._upload_test_file("earthing_guide.txt", b"Solar PV Earthing Guide: keep earth resistance < 2 ohms.")

		draft_name = create_ai_draft(source_file=file_url, course=self.course, chapter=self.chapter)
		ext_res = extract_source_for_ai_draft(draft_name)
		self.assertEqual(ext_res["format"], "txt")
		self.assertGreater(ext_res["chars"], 10)

		with patch("lms_custom.ai_service._call_provider", return_value=VALID_AI_JSON):
			gen_res = generate_ai_draft_content(draft_name)

		self.assertEqual(gen_res["status"], "Generated")
		self.assertEqual(gen_res["question_count"], 1)

		doc = frappe.get_doc("Soleos AI Content Draft", draft_name)
		self.assertEqual(doc.ai_provider, "OpenAI-Compatible")
		self.assertEqual(doc.ai_model, "configured-test-model")
		self.assertFalse(doc.published_lesson, "AI draft must never auto-publish")

		edit_ai_draft(draft_name, lesson_title="Solar PV Earthing & SPD (Reviewed)")
		sub = submit_ai_draft_for_review(draft_name)
		self.assertEqual(sub["status"], "Under Review")

		# Author cannot publish before approval
		with self.assertRaises(frappe.ValidationError):
			publish_ai_draft(draft_name)

		# Moderator approves and publishes
		frappe.set_user("lms_moderator@soleos.test")
		app = approve_ai_draft(draft_name, "Approved", "Verified technical accuracy")
		self.assertEqual(app["status"], "Approved")

		pub = publish_ai_draft(draft_name)
		self.assertEqual(pub["status"], "Published")
		self.assertTrue(frappe.db.exists("Course Lesson", pub["lesson"]))
		self.assertTrue(frappe.db.exists("LMS Quiz", pub["quiz"]))

	def test_02_unsupported_file_and_ai_failure_handling(self):
		frappe.set_user("lms_author@soleos.test")
		bad_url = self._upload_test_file("bad_binary.exe", b"MZ\x90\x00")
		bad_draft = create_ai_draft(source_file=bad_url, course=self.course, chapter=self.chapter)
		with self.assertRaises(frappe.ValidationError):
			extract_source_for_ai_draft(bad_draft)
		self.assertEqual(frappe.db.get_value("Soleos AI Content Draft", bad_draft, "extraction_status"), "Failed")

		# Malformed JSON response
		text_draft = create_ai_draft(source_text="Solar safety basics.", course=self.course, chapter=self.chapter)
		with patch("lms_custom.ai_service._call_provider", return_value="not valid json"):
			with self.assertRaises(frappe.ValidationError):
				generate_ai_draft_content(text_draft)
		self.assertEqual(frappe.db.get_value("Soleos AI Content Draft", text_draft, "generation_status"), "Failed")

		# Invalid schema (missing quiz_questions)
		incomplete_json = json.dumps({
			"lesson_title": "Incomplete",
			"learning_objectives": ["Obj 1"],
			"lesson_summary": "Sum",
			"lesson_content": "Body",
			"quiz_questions": [],
		})
		with patch("lms_custom.ai_service._call_provider", return_value=incomplete_json):
			with self.assertRaises(frappe.ValidationError):
				generate_ai_draft_content(text_draft)

	def test_03_permissions_blocked_for_unauthorized_users(self):
		frappe.set_user("lms_student_only@soleos.test")
		with self.assertRaises(frappe.PermissionError):
			create_ai_draft(source_text="Unauthorized source")

		frappe.set_user("lms_author@soleos.test")
		draft_name = create_ai_draft(source_text="Authorized source", course=self.course, chapter=self.chapter)
		with self.assertRaises(frappe.PermissionError):
			approve_ai_draft(draft_name, "Approved", "Self-approve should fail")
