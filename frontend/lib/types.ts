export type User = {
  id: number; email: string; full_name: string; first_name: string; last_name: string; phone: string;
  roles: string[]; permissions: string[]; preferred_language: "en" | "am"; is_demo_account: boolean;
  account_status: "pending_email"|"onboarding"|"pending_approval"|"approved"|"active"|"suspended"|"rejected"|"deleted";
  email_verified_at: string|null; two_factor_enabled: boolean; onboarding_step: string;
  account_profile?: {date_of_birth:string|null;gender:string;address:string;city:string;completed_at:string|null;is_minor:boolean}|null;
};
export type DashboardData = {
  academic_year: string | null;
  metrics: { total_students:number; active_students:number; new_admissions:number; teachers:number; classes:number; present_today:number; absent_today:number; late_today:number; outstanding_tuition:string; today_payments:string; monthly_revenue:string; average_score:number | null };
  charts: {
    enrollment_by_grade: {"enrollments__classroom__grade__name":string; count:number}[];
    gender_distribution: {gender:string; count:number}[];
    attendance_trend: {"session__date":string; status:string; count:number}[];
    revenue_trend: {month:string; total:string}[];
  };
  upcoming_exams: {id:string; title:string; exam_date:string; "classroom__name":string; "subject__name":string}[];
  upcoming_events: {id:string; title:string; event_type:string; starts_at:string; location:string}[];
  announcements: {id:string; title:string; published_at:string; audience:string}[];
  recent_activity: {id:string; actor_name:string; action:string; resource_type:string; created_at:string}[];
  alerts: {overdue_invoices:number; pending_applications:number; pending_identity_reviews:number};
};
export type Student = {id:string; student_id:string; full_name:string; first_name:string; middle_name:string; last_name:string; gender:string; status:string; admission_date:string; phone:string; email:string; masked_fayda:string; current_class:string; guardian_phone:string};
export type Page<T> = {count:number; next:string|null; previous:string|null; results:T[]};
