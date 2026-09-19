import { GenerateMessage } from "@/features/generate-message/generate-message";

export default function Home() {
  return (
    <main className="page-shell">
      <header className="hero">
        <p className="eyebrow">Diplomat AI</p>
        <h1>Say what you mean, professionally.</h1>
        <p>Turn a difficult workplace message into a clear, professional draft while keeping your facts, requests, and boundaries intact.</p>
      </header>
      <GenerateMessage />
      <p className="privacy-note">Drafts require your review. Content is processed by an external AI provider and is never sent automatically.</p>
    </main>
  );
}
