"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Mic, MicOff, Search, X } from "lucide-react";
import { useApp } from "@/context/AppContext";

const SAMPLE_COMMANDS = [
  "Open courses",
  "Show internships",
  "Find hackathons",
  "Open achievements",
  "Search Python courses",
  "Open my profile",
];

export function VoiceCommandModal() {
  const { voiceOpen, setVoiceOpen, showToast } = useApp();
  const router = useRouter();
  const [listening, setListening] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [statusText, setStatusText] = useState("Tap the microphone and speak a command.");
  const [fallbackSearch, setFallbackSearch] = useState("");

  useEffect(() => {
    if (!voiceOpen) {
      setListening(false);
      setTranscript("");
      setStatusText("Tap the microphone and speak a command.");
    }
  }, [voiceOpen]);

  if (!voiceOpen) return null;

  const handleCommand = (raw: string) => {
    const cmd = raw.toLowerCase().trim();
    setTranscript(raw);

    if (cmd.includes("course")) {
      const cleaned = cmd.replace("search", "").replace("open", "").replace("courses", "").replace("course", "").trim();
      setVoiceOpen(false);
      if (cleaned) {
        router.push(`/search?q=${encodeURIComponent(cleaned)}`);
      } else {
        router.push("/courses");
      }
      return;
    }
    if (cmd.includes("internship")) {
      setVoiceOpen(false);
      router.push("/internships");
      return;
    }
    if (cmd.includes("hackathon") || cmd.includes("event")) {
      setVoiceOpen(false);
      router.push("/events");
      return;
    }
    if (cmd.includes("achievement")) {
      setVoiceOpen(false);
      router.push("/achievements");
      return;
    }
    if (cmd.includes("profile") || cmd.includes("setting")) {
      setVoiceOpen(false);
      router.push("/profile");
      return;
    }
    if (cmd.startsWith("search ")) {
      const q = cmd.replace("search ", "").trim();
      setVoiceOpen(false);
      router.push(`/search?q=${encodeURIComponent(q)}`);
      return;
    }

    setStatusText(`Didn't match a direct route for "${raw}". Try searching below.`);
    setFallbackSearch(raw);
  };

  const startListening = () => {
    const SpeechRec =
      (window as unknown as { SpeechRecognition?: new () => unknown; webkitSpeechRecognition?: new () => unknown })
        .SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => unknown }).webkitSpeechRecognition;

    if (!SpeechRec) {
      setStatusText("Browser speech recognition is unavailable here. Use the text search below.");
      return;
    }

    try {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const recognition: any = new SpeechRec();
      recognition.lang = "en-IN";
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;

      setListening(true);
      setStatusText("Listening... Speak now (microphone stops automatically).");

      recognition.onresult = (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => {
        const spoken = event.results[0][0].transcript;
        setListening(false);
        handleCommand(spoken);
      };

      recognition.onerror = () => {
        setListening(false);
        setStatusText("Microphone permission denied or speech not detected. Use text search below.");
        showToast("Speech recognition stopped. Text search is ready.", "info");
      };

      recognition.onend = () => {
        setListening(false);
      };

      recognition.start();
    } catch {
      setListening(false);
      setStatusText("Could not start microphone. Please use the text search below.");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm">
      <div className="so-card w-full max-w-md p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold">Voice Command Navigation</h2>
          <button
            onClick={() => setVoiceOpen(false)}
            className="rounded-lg p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
            aria-label="Close voice command"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-5 flex flex-col items-center text-center">
          <button
            onClick={startListening}
            className={`flex h-20 w-20 items-center justify-center rounded-full shadow-lg transition ${
              listening
                ? "animate-pulse bg-[var(--accent-coral)] text-white"
                : "bg-[var(--accent-lavender)] text-white hover:opacity-90"
            }`}
            aria-label="Activate microphone"
          >
            {listening ? <Mic className="h-9 w-9" /> : <MicOff className="h-8 w-8" />}
          </button>
          <p className="mt-3 text-sm font-medium">{statusText}</p>
          {transcript && (
            <p className="mt-1 rounded-lg bg-[var(--bg-lavender)] px-3 py-1 text-xs font-semibold text-[var(--accent-lavender)]">
              Recognized: &ldquo;{transcript}&rdquo;
            </p>
          )}
        </div>

        <div className="mt-5">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Try saying or clicking:
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {SAMPLE_COMMANDS.map((cmd) => (
              <button
                key={cmd}
                onClick={() => handleCommand(cmd)}
                className="rounded-full border border-[var(--border-color)] bg-[var(--bg-subtle)] px-2.5 py-1 text-xs hover:border-[var(--accent-lavender)]"
              >
                &ldquo;{cmd}&rdquo;
              </button>
            ))}
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (fallbackSearch.trim()) {
              setVoiceOpen(false);
              router.push(`/search?q=${encodeURIComponent(fallbackSearch.trim())}`);
            }
          }}
          className="mt-5 flex gap-2 border-t border-[var(--border-color)] pt-4"
        >
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-[var(--text-secondary)]" />
            <input
              value={fallbackSearch}
              onChange={(e) => setFallbackSearch(e.target.value)}
              placeholder="Or type to search SkillOrbit..."
              className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] py-2 pl-9 pr-3 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-xl bg-[var(--accent-lavender)] px-4 py-2 text-xs font-semibold text-white"
          >
            Go
          </button>
        </form>
      </div>
    </div>
  );
}
