import frappe
import json
import face_recognition
import numpy as np
import cv2
import qrcode
import secrets
import base64
from frappe.utils import now_datetime
from frappe.utils.file_manager import save_file


# ---------------------------------------------------
# SCAN QR (CHECK-IN / CHECK-OUT)
# ---------------------------------------------------

@frappe.whitelist()
def scan_qr(qr_data, gate=None):

    try:
        data = json.loads(qr_data)
        token = data.get("token")
        visitor_request_name = data.get("docname")
    except Exception:
        frappe.throw("Invalid QR Code format.")

    if not token or not visitor_request_name:
        frappe.throw("QR Code data incomplete.")

    v_req = frappe.get_doc("Visitor Request", {
        "name": visitor_request_name,
        "qr_token": token,
        "docstatus": 1
    })

    if not v_req:
        frappe.throw("Unauthorized QR Code.")

    if v_req.expiry_time and now_datetime() > v_req.expiry_time:
        frappe.throw("QR Code Expired.")

    current_time = now_datetime()

    # ---------------------------
    # CHECK IN
    # ---------------------------

    if v_req.status == "Approved":

        if v_req.check_in_time:
            frappe.throw("Already checked in.")

        v_req.db_set("status", "Check-In")
        v_req.db_set("check_in_time", current_time)

        log = frappe.get_doc({
            "doctype": "Visitor Log",
            "visitor_request": v_req.name,
            "visitor_name": v_req.visitor_name,
            "employee": v_req.employee,
            "company": v_req.company,
            "action": "Check-In",
            "entry_time": current_time,
            "gate": gate
        })

        log.insert(ignore_permissions=True)

        frappe.db.commit()

        return {
            "message": f"Welcome, {v_req.visitor_name}!",
            "status": "Check-In",
            "docname": v_req.name,
            "logname": log.name
        }

    # ---------------------------
    # CHECK OUT
    # ---------------------------

    elif v_req.status == "Check-In":

        if v_req.check_out_time:
            frappe.throw("Already checked out.")

        v_req.db_set("status", "Check-Out")
        v_req.db_set("check_out_time", current_time)

        log = frappe.get_doc({
            "doctype": "Visitor Log",
            "visitor_request": v_req.name,
            "visitor_name": v_req.visitor_name,
            "employee": v_req.employee,
            "company": v_req.company,
            "action": "Check-Out",
            "exit_time": current_time,
            "gate": gate
        })

        log.insert(ignore_permissions=True)

        frappe.db.commit()

        return {
            "message": f"Goodbye, {v_req.visitor_name}!",
            "status": "Check-Out"
        }

    else:
        frappe.throw(f"Cannot process. Current status: {v_req.status}")


# ---------------------------------------------------
# SAVE PHOTO + GENERATE BADGE
# ---------------------------------------------------

@frappe.whitelist()
def save_photo_and_generate_badge(visitor_request, visitor_log, image):

    image_data = image.split(",")[1]
    decoded = base64.b64decode(image_data)

    file_doc = save_file(
        f"{visitor_request}_photo.png",
        decoded,
        "Visitor Log",
        visitor_log,
        is_private=0
    )

    # attach photo to visitor log
    log = frappe.get_doc("Visitor Log", visitor_log)
    log.photo = file_doc.file_url
    log.save(ignore_permissions=True)

    v_req = frappe.get_doc("Visitor Request", visitor_request)

    badge_html = f"""
    <div style="border:2px solid black; width:300px; padding:15px;">
        <h3>{v_req.visitor_name}</h3>
        <img src="{file_doc.file_url}" width="150"><br><br>
        <b>Company:</b> {v_req.company}<br>
        <b>Host:</b> {v_req.employee}<br>
        <b>Check-In:</b> {v_req.check_in_time}
    </div>
    """

    return badge_html
@frappe.whitelist()
def get_active_visitors():
    return frappe.get_all(
        "Visitor Request",
        filters={
            "status": "Check-In"
        },
        fields=[
            "visitor_name",
            "company",
            "check_in_time"
        ]
    )


@frappe.whitelist()
def verify_face(docname, image):

    v_req = frappe.get_doc("Visitor_request", docname)

    if not v_req.photo:
        frappe.throw("No stored photo found.")

    # Convert base64 live image
    imgdata = base64.b64decode(image.split(',')[1])
    nparr = np.frombuffer(imgdata, np.uint8)
    live_img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    # Load stored photo
    stored_path = frappe.get_site_path(v_req.photo.replace("/files/", "public/files/"))
    stored_img = face_recognition.load_image_file(stored_path)

    live_encoding = face_recognition.face_encodings(live_img)
    stored_encoding = face_recognition.face_encodings(stored_img)

    if not live_encoding or not stored_encoding:
        frappe.throw("Face not detected properly.")

    match = face_recognition.compare_faces(
        [stored_encoding[0]],
        live_encoding[0]
    )

    if match[0]:
        return {"status": "Matched"}
    else:
        frappe.throw("Face does not match.")