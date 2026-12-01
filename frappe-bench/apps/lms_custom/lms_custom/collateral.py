import frappe
from frappe import _
from frappe.utils import now_datetime, today

from lms_custom.lms_custom.doctype.soleos_training_collateral.soleos_training_collateral import (
	PRIVILEGED_ROLES,
	_user_matches_allowed_roles,
)

COLLATERAL_AUTHOR_ROLES = PRIVILEGED_ROLES | {"Course Creator"}


def _require_collateral_author():
	user = frappe.session.user
	if user == "Administrator":
		return
	if not (set(frappe.get_roles(user)) & COLLATERAL_AUTHOR_ROLES):
		frappe.throw(_("Only authorized content creators or managers can manage collateral."), frappe.PermissionError)


def _require_collateral_approver():
	user = frappe.session.user
	if user == "Administrator":
		return
	if not (set(frappe.get_roles(user)) & PRIVILEGED_ROLES):
		frappe.throw(_("Only Moderators, HR Managers, or System Managers can approve collateral."), frappe.PermissionError)


@frappe.whitelist()
def create_collateral(
	title: str,
	category: str,
	file_url: str | None = None,
	external_link: str | None = None,
	description: str | None = None,
	version: str = "1.0",
	effective_date: str | None = None,
	review_date: str | None = None,
	expiry_date: str | None = None,
	allowed_roles: str | None = None,
):
	_require_collateral_author()
	doc = frappe.get_doc({
		"doctype": "Soleos Training Collateral",
		"title": title,
		"category": category,
		"file": file_url or "",
		"external_link": external_link or "",
		"description": description or "",
		"owner_user": frappe.session.user,
		"version": version or "1.0",
		"version_number": 1,
		"approval_status": "Draft",
		"is_current_version": 0,
		"effective_date": effective_date,
		"review_date": review_date,
		"expiry_date": expiry_date,
		"allowed_roles": allowed_roles or "",
	})
	doc.insert(ignore_permissions=True)
	return doc.name


@frappe.whitelist()
def submit_collateral_for_review(collateral_name: str):
	_require_collateral_author()
	doc = frappe.get_doc("Soleos Training Collateral", collateral_name)
	doc.check_permission("write")
	if doc.approval_status not in ("Draft", "Rejected"):
		frappe.throw(_("Only Draft or Rejected collateral can be submitted for review."))
	doc.approval_status = "Under Review"
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "approval_status": doc.approval_status}


@frappe.whitelist()
def approve_collateral(
	collateral_name: str,
	decision: str = "Approved",
	effective_date: str | None = None,
	review_date: str | None = None,
	expiry_date: str | None = None,
):
	_require_collateral_approver()
	if decision not in ("Approved", "Rejected"):
		frappe.throw(_("Decision must be 'Approved' or 'Rejected'."))

	doc = frappe.get_doc("Soleos Training Collateral", collateral_name)
	if decision == "Rejected":
		doc.approval_status = "Rejected"
		doc.is_current_version = 0
		doc.save(ignore_permissions=True)
		return {"name": doc.name, "approval_status": doc.approval_status, "is_current_version": 0}

	# Supersede previous approved version(s) without overwriting their historical file/version
	if doc.previous_version and frappe.db.exists("Soleos Training Collateral", doc.previous_version):
		frappe.db.set_value(
			"Soleos Training Collateral",
			doc.previous_version,
			{"is_current_version": 0, "approval_status": "Superseded"},
			update_modified=False,
		)

	doc.approval_status = "Approved"
	doc.is_current_version = 1
	doc.approved_by = frappe.session.user
	doc.approved_on = now_datetime()
	if effective_date:
		doc.effective_date = effective_date
	elif not doc.effective_date:
		doc.effective_date = today()
	if review_date:
		doc.review_date = review_date
	if expiry_date:
		doc.expiry_date = expiry_date
	doc.save(ignore_permissions=True)
	return {
		"name": doc.name,
		"approval_status": doc.approval_status,
		"is_current_version": doc.is_current_version,
		"previous_version": doc.previous_version,
	}


@frappe.whitelist()
def create_new_collateral_version(
	collateral_name: str,
	new_version: str | None = None,
	file_url: str | None = None,
	external_link: str | None = None,
	description: str | None = None,
	effective_date: str | None = None,
	review_date: str | None = None,
	expiry_date: str | None = None,
):
	"""Create a new Draft version linked to previous_version without modifying the historical record."""
	_require_collateral_author()
	prev = frappe.get_doc("Soleos Training Collateral", collateral_name)
	next_seq = (prev.version_number or 1) + 1
	ver_label = new_version or f"{next_seq}.0"

	new_doc = frappe.get_doc({
		"doctype": "Soleos Training Collateral",
		"title": prev.title,
		"category": prev.category,
		"description": description if description is not None else prev.description,
		"file": file_url if file_url is not None else prev.file,
		"external_link": external_link if external_link is not None else prev.external_link,
		"owner_user": frappe.session.user,
		"version": ver_label,
		"version_number": next_seq,
		"approval_status": "Draft",
		"is_current_version": 0,
		"previous_version": prev.name,
		"effective_date": effective_date,
		"review_date": review_date,
		"expiry_date": expiry_date,
		"allowed_roles": prev.allowed_roles,
	})
	new_doc.insert(ignore_permissions=True)
	return new_doc.name


@frappe.whitelist()
def get_collateral_library(category: str | None = None, include_history: int = 0):
	"""Return approved collateral accessible to the current user."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Login required to access the Collateral Library."), frappe.PermissionError)

	filters = {}
	if not int(include_history):
		filters["approval_status"] = "Approved"
		filters["is_current_version"] = 1
	else:
		filters["approval_status"] = ["in", ["Approved", "Superseded"]]

	if category:
		filters["category"] = category

	rows = frappe.get_all(
		"Soleos Training Collateral",
		filters=filters,
		fields=[
			"name", "title", "category", "file", "external_link", "version", "version_number",
			"approval_status", "is_current_version", "previous_version", "effective_date",
			"review_date", "expiry_date", "owner_user", "allowed_roles",
		],
		order_by="modified desc",
	)

	if user == "Administrator" or (set(frappe.get_roles(user)) & PRIVILEGED_ROLES):
		return rows

	return [r for r in rows if _user_matches_allowed_roles(frappe._dict(r), user)]


@frappe.whitelist()
def get_collateral_history(collateral_name: str):
	"""Walk the previous_version chain for a collateral record."""
	doc = frappe.get_doc("Soleos Training Collateral", collateral_name)
	doc.check_permission("read")
	chain = []
	curr = doc
	visited = set()
	while curr and curr.name not in visited:
		visited.add(curr.name)
		chain.append({
			"name": curr.name,
			"title": curr.title,
			"version": curr.version,
			"approval_status": curr.approval_status,
			"is_current_version": curr.is_current_version,
			"file": curr.file,
			"effective_date": str(curr.effective_date) if curr.effective_date else None,
			"approved_by": curr.approved_by,
		})
		if curr.previous_version and frappe.db.exists("Soleos Training Collateral", curr.previous_version):
			curr = frappe.get_doc("Soleos Training Collateral", curr.previous_version)
		else:
			curr = None
	return chain


@frappe.whitelist()
def access_collateral_file(collateral_name: str):
	"""Verify permission and return file/link details for an authorized user."""
	doc = frappe.get_doc("Soleos Training Collateral", collateral_name)
	doc.check_permission("read")
	return {
		"name": doc.name,
		"title": doc.title,
		"version": doc.version,
		"file": doc.file,
		"external_link": doc.external_link,
		"is_current_version": doc.is_current_version,
	}
