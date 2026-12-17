export interface Opportunity {
  id: number;
  opportunity_id: string;
  title: string;
  organization: string;
  company_tier: string;
  category: string;
  subcategory: string;
  domain: string[];
  short_description: string;
  detailed_description: string;
  skills_required: string[];
  technologies_covered: string[];
  benefits: string;
  eligible_qualifications: string;
  eligible_branches: string[];
  eligible_degrees: string[];
  eligible_academic_years: string;
  min_cgpa: string;
  required_skills: string;
  experience_requirements: string;
  eligible_countries: string;
  eligible_states: string;
  other_eligibility: string;
  eligibility_summary: string;
  application_start_date: string;
  application_deadline: string;
  event_start_date: string;
  event_end_date: string;
  duration: string;
  application_process: string;
  registration_fee: string;
  cost_type: string;
  stipend_or_prize: string;
  certificate_available: string;
  official_registration_url: string;
  mode: string;
  location: string;
  available_seats: string;
  participation_type: string;
  team_size: string;
  selection_process: string;
  assessment_details: string;
  contact_email: string;
  contact_info: string;
  source_url: string;
  verification_date: string;
  last_updated_date: string;
  status: string;
  verification_status: string;
  approval_status: string;
  admin_notes: string;
  is_duplicate: boolean;
  company_logo_url: string;
  poster_url: string;
  whatsapp_group_url: string;
  is_featured: boolean;
  created_at: string;
  updated_at: string;
}

export interface User {
  id: number;
  full_name: string;
  mobile: string;
  email: string;
  college_name: string;
  bio: string;
  role: "student" | "admin";
  avatar_url: string;
  notifications_enabled: boolean;
  theme_mode: "light" | "dark";
  created_at: string;
}

export interface Achievement {
  id: number;
  user_id: number;
  title: string;
  organization: string;
  certificate_url: string;
  certificate_name: string;
  description: string;
  achievement_date: string;
  skills: string[];
  created_at: string;
  updated_at: string;
}

export interface Registration {
  id: number;
  user_id: number;
  opportunity_id: string;
  full_name: string;
  mobile: string;
  email: string;
  college_name: string;
  profile_image: string;
  status: string;
  created_at: string;
  opportunity_title?: string;
  organization?: string;
  category?: string;
  official_registration_url?: string;
}

export interface CompanySpotlight {
  organization: string;
  tier: string;
  opportunity_count: number;
  logo_url: string;
  categories: string[];
  latest_update_title?: string;
  latest_update_category?: string;
  last_updated_date?: string;
  source_status?: string;
}

export interface DashboardStats {
  total_opportunities: number;
  approved_open: number;
  pending_approval: number;
  closing_soon: number;
  total_sources: number;
  by_category: Record<string, number>;
  by_tier: Record<string, number>;
  by_cost: Record<string, number>;
}

export interface SourcePortal {
  id: number;
  name: string;
  organization: string;
  tier: string;
  official_domain: string;
  portal_url: string;
  monitoring_frequency: string;
  is_active: boolean;
  last_checked_at: string | null;
  last_status: string;
  opportunities_found: number;
}

export interface DiscoveryRunLog {
  id: number;
  started_at: string;
  finished_at: string | null;
  sources_checked: number;
  new_discovered: number;
  updated_count: number;
  closing_soon_count: number;
  expired_marked: number;
  duplicates_skipped: number;
  summary: string;
}

export interface NotificationItem {
  id: number;
  audience: string;
  alert_type: string;
  title: string;
  message: string;
  opportunity_id: string | null;
  is_read: boolean;
  created_at: string;
}
