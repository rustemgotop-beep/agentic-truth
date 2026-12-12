import "katex/dist/katex.min.css";
import "./globals.css";
import "./notebook.css";
import "./progress.css";
import "./graph.css";
import "./responsive.css";
import Shell from "../components/Shell";
export const metadata = {
  title: "Agentic Truth — Математическая тетрадь",
  description: "Разбор задач по математическому анализу",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" suppressHydrationWarning>
      <body>
        <script
          dangerouslySetInnerHTML={{
            __html: `try{document.documentElement.dataset.theme=localStorage.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')}catch{}`,
          }}
        />
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
