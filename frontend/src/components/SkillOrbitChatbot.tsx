"use client";

import { useState } from "react";
import Link from "next/link";
import { Bot, MessageCircle, Send, X } from "lucide-react";
import { Opportunity } from "@/types/opportunity";

interface ChatMessage {
  sender: "bot" | "user";
  text: string;
  links?: { id: string; title: string; org: string }[];
}

const QUICK_PROMPTS = [
  "Show internships",
  "Free skill courses",
  "Hackathons",
  "Google or Microsoft",
];

export function SkillOrbitChatbot() {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      sender: "bot",
      text: "Hi! I'm SkillOrbit Assistant. Ask me about internships, free courses, hackathons, or companies!",
    },
  ]);

  const sendQuery = async (queryText: string) => {
    const q = queryText.trim();
    if (!q || loading) return;

    setMessages((prev) => [...prev, { sender: "user", text: q }]);
    setInput("");
    setLoading(true);

    try {
      const lower = q.toLowerCase();
      const params = new URLSearchParams({ approval_status: "Approved" });
      if (lower.includes("internship")) params.set("category", "Internships");
      else if (lower.includes("hackathon")) params.set("category", "Hackathons");
      else if (lower.includes("event")) params.set("category", "Events");
      else if (lower.includes("course") || lower.includes("skill")) params.set("category", "Company Courses");
      else params.set("search", q);

      const res = await fetch(`/api/opportunities?${params.toString()}`);
      const data: Opportunity[] = res.ok ? await res.json() : [];

      let filtered = data;
      if (lower.includes("google")) filtered = data.filter((o) => o.organization.toLowerCase().includes("google"));
      else if (lower.includes("microsoft")) filtered = data.filter((o) => o.organization.toLowerCase().includes("microsoft"));

      const top = (filtered.length > 0 ? filtered : data).slice(0, 4);

      if (top.length === 0) {
        setMessages((prev) => [
          ...prev,
          {
            sender: "bot",
            text: `I couldn't find an exact match for "${q}". Try searching "Google", "Internships", "Courses", or "Hackathons".`,
          },
        ]);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            sender: "bot",
            text: `Here are ${top.length} verified opportunities I found for you:`,
            links: top.map((o) => ({
              id: o.opportunity_id,
              title: o.title,
              org: o.organization,
            })),
          },
        ]);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        { sender: "bot", text: "Sorry, I had trouble reaching the SkillOrbit database." },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-50">
      {open && (
        <div className="mb-3 flex h-96 w-80 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl sm:w-96">
          <div className="flex items-center justify-between bg-[#6c5ce7] px-4 py-3 text-white">
            <div className="flex items-center gap-2">
              <Bot className="h-5 w-5" />
              <div>
                <div className="text-xs font-bold">SkillOrbit Assistant</div>
                <div className="text-[10px] text-indigo-100">Instant Opportunity Helper</div>
              </div>
            </div>
            <button onClick={() => setOpen(false)} aria-label="Close chatbot">
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="flex-1 space-y-2.5 overflow-y-auto bg-slate-50 p-3 text-xs">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex flex-col ${m.sender === "user" ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-3 py-2 ${
                    m.sender === "user"
                      ? "bg-[#6c5ce7] text-white"
                      : "border border-slate-200 bg-white text-slate-800"
                  }`}
                >
                  <p>{m.text}</p>
                  {m.links && (
                    <div className="mt-2 space-y-1">
                      {m.links.map((l) => (
                        <Link
                          key={l.id}
                          href={`/opportunities/${l.id}`}
                          className="block rounded-lg bg-indigo-50 px-2.5 py-1.5 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100"
                        >
                          {l.org}: {l.title}
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {loading && <p className="text-[11px] text-slate-400">Searching opportunities...</p>}
          </div>

          <div className="flex flex-wrap gap-1 border-t border-slate-200 bg-white px-3 py-1.5">
            {QUICK_PROMPTS.map((qp) => (
              <button
                key={qp}
                onClick={() => sendQuery(qp)}
                className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-700 hover:bg-indigo-100 hover:text-indigo-700"
              >
                {qp}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuery(input);
            }}
            className="flex items-center gap-2 border-t border-slate-200 bg-white p-2.5"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about internships, courses..."
              className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-800 focus:border-[#6c5ce7] focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-xl bg-[#6c5ce7] p-2 text-white hover:opacity-90"
              aria-label="Send message"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}

      <button
        onClick={() => setOpen((o) => !o)}
        className="flex h-12 w-12 items-center justify-center rounded-full bg-[#6c5ce7] text-white shadow-xl transition hover:scale-105 hover:bg-[#5b4cc4]"
        aria-label="Open SkillOrbit Chatbot"
        title="Ask SkillOrbit"
      >
        {open ? <X className="h-5 w-5" /> : <MessageCircle className="h-6 w-6" />}
      </button>
    </div>
  );
}
