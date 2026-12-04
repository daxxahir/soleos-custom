from erpnext.buying.doctype.purchase_order.purchase_order import PurchaseOrder
from erpnext.selling.doctype.sales_order.sales_order import SalesOrder


class CustomPurchaseOrder(PurchaseOrder):
	"""Custom Purchase Order controller extending ERPNext PurchaseOrder."""

	def validate(self):
		super().validate()


class CustomSalesOrder(SalesOrder):
	"""Custom Sales Order controller extending ERPNext SalesOrder."""

	def validate(self):
		super().validate()
