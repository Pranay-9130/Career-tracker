APPLICATION_STATUSES = [
    "Saved / Planning to Apply",
    "Applied",
    "Application Acknowledged",
    "Under Review",
    "Shortlisted",
    "Assessment Scheduled",
    "Assessment Completed",
    "Interview Scheduled",
    "Interview In Progress",
    "HR Round",
    "On Hold",
    "Selected",
    "Offer Received",
    "Offer Accepted",
    "Offer Declined",
    "Rejected",
    "Withdrawn",
    "No Response",
]

APPLICATION_SOURCES = [
    "LinkedIn",
    "Company Careers Website",
    "AspirePath",
    "Naukri",
    "Indeed",
    "Internshala",
    "Unstop",
    "Campus Placement",
    "Employee Referral",
    "Other",
]

JOB_TYPES = ["Full-time", "Internship", "Part-time", "Contract"]
WORK_MODES = ["Remote", "Hybrid", "Work From Office"]
PRIORITIES = ["Low", "Medium", "High", "Urgent"]

ROUND_TYPES = [
    "Online Assessment",
    "Aptitude Test",
    "Coding Test",
    "Technical Interview",
    "Group Discussion",
    "Managerial Interview",
    "HR Interview",
    "Final Interview",
    "Other",
]

INTERVIEW_RESULTS = [
    "Scheduled",
    "Completed",
    "Passed",
    "Failed",
    "Rescheduled",
    "Cancelled",
    "Awaiting Result",
]

RESUME_CATEGORIES = [
    "AI/ML Engineer Resume",
    "Python Developer Resume",
    "Full Stack Developer Resume",
    "Software Engineer Resume",
    "Software Testing Resume",
    "General Resume",
]

KANBAN_COLUMNS = [
    {"id": "saved", "title": "Saved", "default_status": "Saved / Planning to Apply", "statuses": ["Saved / Planning to Apply"]},
    {"id": "applied", "title": "Applied", "default_status": "Applied", "statuses": ["Applied", "Application Acknowledged"]},
    {"id": "under_review", "title": "Under Review", "default_status": "Under Review", "statuses": ["Under Review", "On Hold"]},
    {"id": "shortlisted", "title": "Shortlisted", "default_status": "Shortlisted", "statuses": ["Shortlisted"]},
    {"id": "assessment", "title": "Assessment", "default_status": "Assessment Scheduled", "statuses": ["Assessment Scheduled", "Assessment Completed"]},
    {"id": "interview", "title": "Interview", "default_status": "Interview Scheduled", "statuses": ["Interview Scheduled", "Interview In Progress", "HR Round"]},
    {"id": "selected", "title": "Selected / Offered", "default_status": "Selected", "statuses": ["Selected", "Offer Received", "Offer Accepted"]},
    {"id": "closed", "title": "Rejected / Closed", "default_status": "Rejected", "statuses": ["Rejected", "Offer Declined", "Withdrawn", "No Response"]},
]

SHORTLISTED_OR_BEYOND_STATUSES = {
    "Shortlisted",
    "Assessment Scheduled",
    "Assessment Completed",
    "Interview Scheduled",
    "Interview In Progress",
    "HR Round",
    "Selected",
    "Offer Received",
    "Offer Accepted",
    "Offer Declined",
}

INTERVIEW_STAGE_STATUSES = {
    "Interview Scheduled",
    "Interview In Progress",
    "HR Round",
    "Selected",
    "Offer Received",
    "Offer Accepted",
    "Offer Declined",
}

OFFER_STATUSES = {"Offer Received", "Offer Accepted", "Offer Declined"}
