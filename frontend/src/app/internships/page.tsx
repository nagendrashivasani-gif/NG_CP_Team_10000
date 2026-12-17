import { CategoryListing } from "@/components/CategoryListing";

export default function InternshipsPage() {
  return (
    <CategoryListing
      title="Verified Student Internships"
      subtitle="Official summer, winter, research, and university internships from verified organizations."
      categories={["Internships"]}
      domainOptions={["CSE", "IT", "AI", "ML", "Data Science", "Cloud"]}
      showInternshipFilters
    />
  );
}
