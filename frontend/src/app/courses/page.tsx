import { CategoryListing } from "@/components/CategoryListing";

export default function CoursesPage() {
  return (
    <CategoryListing
      title="Skill Courses & Certifications"
      subtitle="Free and industry-recognized Company Courses from verified official portals."
      categories={["Company Courses"]}
      domainOptions={[
        "Programming",
        "AI",
        "Machine Learning",
        "Web Development",
        "Data Science",
        "Cloud",
        "Cybersecurity",
      ]}
    />
  );
}
