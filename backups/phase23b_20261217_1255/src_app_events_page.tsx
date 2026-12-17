import { CategoryListing } from "@/components/CategoryListing";

export default function EventsPage() {
  return (
    <CategoryListing
      title="Hackathons, Competitions & Events"
      subtitle="National coding competitions, engineering hackathons, and developer events from TCS, Infosys, Flipkart, and more."
      categories={["Hackathon", "Event"]}
      domainOptions={["CSE", "IT", "AI", "ML", "Security"]}
    />
  );
}
