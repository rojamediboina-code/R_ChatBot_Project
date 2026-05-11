'use client';

// =============================================================================
// ExamplePrompts — a grid of clickable prompt cards shown on the empty state.
// =============================================================================

interface Props {
  /** Called when the user clicks a prompt card. */
  onSelect: (prompt: string) => void;
}

/** Pre-defined example questions that demonstrate the assistant's capabilities. */
const EXAMPLE_PROMPTS: { icon: string; text: string }[] = [
  { icon: '💰', text: 'Show employees earning above 50000' },
  { icon: '📊', text: 'Which department has the highest average salary?' },
  { icon: '📅', text: 'List employees hired after 2023' },
  { icon: '👥', text: 'How many employees are in each department?' },
  { icon: '🏢', text: 'Show all departments and their locations' },
  { icon: '🏆', text: 'Who are the top 5 highest paid employees?' },
];

export default function ExamplePrompts({ onSelect }: Props) {
  return (
    <div className="w-full max-w-2xl px-2">
      <p className="text-sm text-gray-500 text-center mb-4">Try one of these examples</p>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {EXAMPLE_PROMPTS.map((prompt) => (
          <button
            key={prompt.text}
            onClick={() => onSelect(prompt.text)}
            className="flex items-start gap-3 px-4 py-3 bg-gray-800/60 hover:bg-gray-800 border border-gray-700 hover:border-gray-600 rounded-xl text-left group transition-all"
          >
            <span className="text-xl leading-none mt-0.5">{prompt.icon}</span>
            <span className="text-sm text-gray-300 group-hover:text-white transition-colors leading-snug">
              {prompt.text}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
