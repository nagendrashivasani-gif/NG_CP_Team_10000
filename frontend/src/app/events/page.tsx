import { CategoryListing } from "@/components/CategoryListing";

export default function EventsPage() {
  return (
    <CategoryListing
      title="Hackathons, Competitions & Events"
      subtitle="Verified coding competitions, engineering hackathons, and official developer events."
      categories={["Hackathons", "Events"]}
      domainOptions={["CSE", "IT", "AI", "ML", "Security"]}
    />
  );
}
