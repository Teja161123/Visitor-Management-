import frappe
import json
import qrcode
import secrets
from io import BytesIO
from frappe.model.document import Document
from frappe.utils.file_manager import save_file
from frappe.utils import getdate, nowdate, get_datetime


class VisitorRequest(Document):

    # ---------------------------------------------------
    # VALIDATIONS (Runs on Save + Submit)
    # ---------------------------------------------------
    def validate(self):
        self.validate_visit_date()
        self.validate_expiry_time()

    def validate_visit_date(self):
        if self.date_of_visit and getdate(self.date_of_visit) < getdate(nowdate()):
            frappe.throw("Date of Visit cannot be in the past.")

    def validate_expiry_time(self):
        if not self.date_of_visit or not self.time_of_visit or not self.expiry_time:
            return

        visit_datetime = get_datetime(
            f"{self.date_of_visit} {self.time_of_visit}"
        )

        expiry_datetime = get_datetime(self.expiry_time)

        if expiry_datetime <= visit_datetime:
            frappe.throw("Expiry Time must be after Visit Date and Time.")


    # ---------------------------------------------------
    # AUTO TRIGGER WHEN STATUS CHANGES
    # ---------------------------------------------------
    def on_update(self):
        """
        Generate QR immediately when status becomes Approved.
        Prevent duplicate QR generation.
        """
        if self.status == "Approved" and not self.qr_code:
            self.generate_qr()
            self.send_qr_email()


    # ---------------------------------------------------
    # AFTER SUBMIT (Enterprise Safe)
    # ---------------------------------------------------
    def on_submit(self):
        """
        Auto create Visitor Master after submission.
        """
        self.create_visitor_if_new()



    def on_submit(self):
        if not self.qr_token:
            self.qr_token = secrets.token_hex(16)


    # ---------------------------------------------------
    # CREATE VISITOR MASTER IF NEW
    # ---------------------------------------------------
    def create_visitor_if_new(self):

        existing = frappe.db.exists(
            "Visitor",
            {
                "id_number": self.id_number
            }
        )

        if not existing:
            visitor = frappe.new_doc("Visitor")
            visitor.visitor_type = self.visitor_type
            visitor.visitor_name = self.visitor_name
            visitor.email = self.email
            visitor.phone = self.phone
            visitor.id_type = self.id_type
            visitor.id_number = self.id_number
            visitor.company = self.company
            visitor.insert(ignore_permissions=True)


    # ---------------------------------------------------
    # QR GENERATION
    # ---------------------------------------------------
    def generate_qr(self):

        if not self.qr_token:
            self.qr_token = frappe.generate_hash(self.name, 20)
            self.db_set("qr_token", self.qr_token)

        qr_data = {
            "visitor_name": self.visitor_name,
            "date_of_visit": str(self.date_of_visit),
            "valid_till": str(self.expiry_time),
            "docname": self.name,
            "token": self.qr_token,
            "company": self.company,
            "visitor_type": self.visitor_type
        }

        qr = qrcode.make(json.dumps(qr_data))
        buffer = BytesIO()
        qr.save(buffer, format="PNG")

        file_doc = save_file(
            fname=f"{self.name}_qr.png",
            content=buffer.getvalue(),
            dt=self.doctype,
            dn=self.name,
            is_private=0
        )

        self.db_set("qr_code", file_doc.file_url)


    # ---------------------------------------------------
    # EMAIL SENDING
    # ---------------------------------------------------
    def send_qr_email(self):

        frappe.sendmail(
            recipients=[self.email],
            subject=f"Visitor QR Code - {self.company}",
            message=f"""
                <p>Hello {self.visitor_name},</p>
                <p>Your visit has been approved. Please find your entry QR code attached.</p>
                <p><b>Date:</b> {self.date_of_visit}<br>
                <b>Host:</b> {self.employee}<br>
                <b>Valid Till:</b> {self.expiry_time}</p>
            """,
            attachments=[{
                "file_url": self.qr_code
            }],
            delayed=True
        )