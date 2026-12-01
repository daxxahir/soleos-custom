from hrms.overrides.employee_master import EmployeeMaster


class CustomEmployeeMaster(EmployeeMaster):
	"""Custom Employee controller extending Frappe HRMS EmployeeMaster."""

	def validate(self):
		super().validate()
