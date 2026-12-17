import { CategoryListing } from "@/components/CategoryListing";

export default function CoursesPage() {
  return (
    <CategoryListing
      title="Skill Courses & Certifications"
      subtitle="Free and industry-recognized training programs from TCS iON, Infosys Springboard, IBM SkillsBuild, Postman, and Zoho Schools."
      categories={["Skill Development", "Training"]}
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
