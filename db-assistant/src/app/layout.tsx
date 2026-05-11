import type { Metadata } from 'next';
import { Inter } from 'next/font/google';
import './globals.css';

const inter = Inter({ subsets: ['latin'] });

export const metadata: Metadata = {
  title: 'AI Database Assistant',
  description:
    'Ask questions about your Supabase database in plain English and get instant SQL results.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // 'dark' class activates Tailwind dark-mode utilities throughout the app
    <html lang="en" className="dark">
      <body className={`${inter.className} bg-gray-950 text-gray-100 min-h-screen`}>
        {children}
      </body>
    </html>
  );
}
