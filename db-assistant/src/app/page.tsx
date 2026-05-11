import ChatInterface from '@/components/ChatInterface';

/**
 * Root page — renders the full-screen chat interface.
 * All interactivity lives inside the client component tree.
 */
export default function Home() {
  return (
    <main className="flex h-screen overflow-hidden">
      <ChatInterface />
    </main>
  );
}
