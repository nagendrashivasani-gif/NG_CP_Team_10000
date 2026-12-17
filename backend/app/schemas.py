from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class OpportunityBase(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    organization: str = Field(..., min_length=2, max_length=160)
    company_tier: str = "Other"
    category: str = "Internship"
    subcategory: str = "Not Specified"
    domain: List[str] = Field(default_factory=lambda: ["Other"])
    short_description: str = "Not Specified"
    detailed_description: str = "Not Specified"
    skills_required: List[str] = Field(default_factory=list)
    technologies_covered: List[str] = Field(default_factory=list)
    benefits: str = "Not Specified"

    eligible_qualifications: str = "Not Specified"
    eligible_branches: List[str] = Field(default_factory=list)
    eligible_degrees: List[str] = Field(default_factory=list)
    eligible_academic_years: str = "Not Specified"
    min_cgpa: str = "Not Specified"
    required_skills: str = "Not Specified"
    experience_requirements: str = "Not Specified"
    eligible_countries: str = "India"
    eligible_states: str = "Not Specified"
    other_eligibility: str = "Not Specified"
    eligibility_summary: str = "All Students"

    application_start_date: str = "Not Specified"
    application_deadline: str = "Not Specified"
    event_start_date: str = "Not Specified"
    event_end_date: str = "Not Specified"
    duration: str = "Not Specified"
    application_process: str = "Not Specified"
    registration_fee: str = "Not Specified"
    cost_type: str = "Not Specified"
    stipend_or_prize: str = "Not Specified"
    certificate_available: str = "Not Specified"
    official_registration_url: str

    mode: str = "Online"
    location: str = "India"
    available_seats: str = "Not Specified"
    participation_type: str = "Not Specified"
    team_size: str = "Not Specified"
    selection_process: str = "Not Specified"
    assessment_details: str = "Not Specified"
    contact_email: str = "Not Specified"
    contact_info: str = "Not Specified"
    source_url: str
    verification_date: Optional[str] = None
    last_updated_date: str = "Not Specified"
    status: str = "Open"
    company_logo_url: str = ""
    poster_url: str = ""
    whatsapp_group_url: str = ""
    is_featured: bool = False


class OpportunityCreate(OpportunityBase):
    approval_status: Optional[str] = "Pending"
    admin_notes: str = ""


class OpportunityOut(OpportunityBase):
    id: int
    opportunity_id: str
    verification_status: str
    approval_status: str
    admin_notes: str
    is_duplicate: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AdminDecision(BaseModel):
    admin_notes: str = ""


class UrlVerifyRequest(BaseModel):
    url: str
    organization: Optional[str] = None


class UrlVerifyResponse(BaseModel):
    url: str
    is_official: bool
    is_blocked_third_party: bool
    matched_source: Optional[str] = None
    matched_tier: Optional[str] = None
    reachable: bool
    http_status: Optional[int] = None
    page_title: Optional[str] = None
    meta_description: Optional[str] = None
    reason: str


class SourceOut(BaseModel):
    id: int
    name: str
    organization: str
    tier: str
    official_domain: str
    portal_url: str
    monitoring_frequency: str
    is_active: bool
    last_checked_at: Optional[datetime]
    last_status: str
    opportunities_found: int

    class Config:
        from_attributes = True


class DiscoveryRunOut(BaseModel):
    id: int
    started_at: datetime
    finished_at: Optional[datetime]
    sources_checked: int
    new_discovered: int
    updated_count: int
    closing_soon_count: int
    expired_marked: int
    duplicates_skipped: int
    summary: str

    class Config:
        from_attributes = True


class NotificationOut(BaseModel):
    id: int
    audience: str
    alert_type: str
    title: str
    message: str
    opportunity_id: Optional[str]
    is_read: bool
    created_at: datetime

    class Config:
        from_attributes = True


class DashboardStats(BaseModel):
    total_opportunities: int
    approved_open: int
    pending_approval: int
    closing_soon: int
    total_sources: int
    by_category: dict[str, int]
    by_tier: dict[str, int]
    by_cost: dict[str, int]


# --- Auth, Profile, Achievements, Registrations & Saved ---


class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    mobile: str = Field(..., min_length=10, max_length=15)
    email: str = Field(..., min_length=5, max_length=160)
    college_name: str = ""
    bio: str = ""
    role: str = "student"
    avatar_url: str = ""
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    full_name: str
    mobile: str
    email: str
    college_name: str
    bio: str = ""
    role: str = "student"
    avatar_url: str
    notifications_enabled: bool
    theme_mode: str
    created_at: str


class AuthResponse(BaseModel):
    token: str
    user: UserOut


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    college_name: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    notifications_enabled: Optional[bool] = None
    theme_mode: Optional[str] = None


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6, max_length=128)


class OtpRequest(BaseModel):
    target: str
    purpose: str  # "forgot_password" | "change_email" | "change_mobile"


class OtpVerifyUpdateRequest(BaseModel):
    target: str
    otp_code: str
    purpose: str
    new_password: Optional[str] = None


class AchievementCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    organization: str = Field(..., min_length=2, max_length=160)
    certificate_url: str = ""
    certificate_name: str = ""
    description: str = ""
    achievement_date: str = ""
    skills: List[str] = Field(default_factory=list)


class AchievementOut(AchievementCreate):
    id: int
    user_id: int
    created_at: str
    updated_at: str


class RegistrationCreate(BaseModel):
    opportunity_id: str
    full_name: str = Field(..., min_length=2, max_length=120)
    mobile: str = Field(..., min_length=10, max_length=15)
    email: str = Field(..., min_length=5, max_length=160)
    college_name: str = ""
    profile_image: str = ""


class RegistrationOut(BaseModel):
    id: int
    user_id: int
    opportunity_id: str
    full_name: str
    mobile: str
    email: str
    college_name: str
    profile_image: str
    status: str
    created_at: str
    opportunity_title: Optional[str] = None
    organization: Optional[str] = None
    category: Optional[str] = None
    official_registration_url: Optional[str] = None
