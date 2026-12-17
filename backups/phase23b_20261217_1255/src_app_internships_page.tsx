import { CategoryListing } from "@/components/CategoryListing";

export default function InternshipsPage() {
  return (
    <CategoryListing
      title="Verified Student Internships"
      subtitle="Official summer, winter, research, and university internships from Tier 1 & Tier 2 companies."
      categories={["Internship"]}
      domainOptions={["CSE", "IT", "AI", "ML", "Data Science", "Cloud"]}
      showInternshipFilters
    />
  );
}
