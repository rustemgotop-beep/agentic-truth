"use client";
import { useEffect, useRef, type ReactNode } from "react";
import Markdown from "react-markdown";
import remarkMath from "remark-math";
import remarkGfm from "remark-gfm";
import rehypeKatex from "rehype-katex";
import { solutionMath } from "../lib/solutionMath";
import { AlertCircle, ChevronDown, X } from "lucide-react";

export function MathText({
  children,
  solution = false,
}: {
  children?: string | null;
  solution?: boolean;
}) {
  if (!children?.trim()) return null;
  const md = children
    .split(/(\x60{3}[\s\S]*?\x60{3}|\x60[^\x60]*\x60)/)
    .map((part, i) =>
      i % 2
        ? part
        : (solution
            ? part.replace(
                /\$\$([^$\n]+)\$\$/g,
                (_, s) => "\n\n$$\n" + s.trim() + "\n$$\n\n",
              )
            : part
          )
            .replace(/\\\(([\s\S]*?)\\\)/g, (_, s) => "$" + s.trim() + "$")
            .replace(
              /\\\[([\s\S]*?)\\\]/g,
              (_, s) => "\n\n$$\n" + s.trim() + "\n$$\n\n",
            ),
    )
    .join("");
  return (
    <div className="md">
      <Markdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[
          ...(solution ? [solutionMath] : []),
          [
            rehypeKatex,
            { trust: false, maxSize: 20, maxExpand: 500, strict: "ignore" },
          ],
        ]}
        components={{
          img: ({ alt }) => <span>{alt}</span>,
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer">
              {children}
            </a>
          ),
        }}
      >
        {md}
      </Markdown>
    </div>
  );
}
export function Notice({
  error,
  retry,
}: {
  error?: string;
  retry?: () => void;
}) {
  return error ? (
    <div role="alert" className="notice">
      <AlertCircle size={17} />
      <span>{error}</span>
      {retry && (
        <button className="link" onClick={retry}>
          Повторить
        </button>
      )}
    </div>
  ) : null;
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="modal-body stack">
        <div className="row">
          <h2>{title}</h2>
          <button className="icon ml-auto" aria-label="Закрыть" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function Fold({
  title,
  children,
}: {
  title: ReactNode;
  children: ReactNode;
}) {
  return (
    <details className="fold">
      <summary>
        {title}
        <ChevronDown size={16} />
      </summary>
      <div className="stack">{children}</div>
    </details>
  );
}
export function Loading() {
  return (
    <p role="status" className="muted">
      Загрузка…
    </p>
  );
}
