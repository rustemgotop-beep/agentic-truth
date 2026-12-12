// Orthographic projection of a saddle, drawn back to front.
function point(u: number, v: number) {
  const x = 150 + 77 * u - 48 * v,
    y = 69 + 18 * u + 26 * v - 35 * (u * u - v * v);
  return x.toFixed(1) + "," + y.toFixed(1);
}
function line(v: number, flip = false) {
  return Array.from({ length: 41 }, (_, i) =>
    flip ? point(v, i / 20 - 1) : point(i / 20 - 1, v),
  ).join(" ");
}
export default function Surface() {
  return (
    <svg
      className="surface"
      viewBox="0 0 300 145"
      fill="none"
      aria-hidden="true"
    >
      <g stroke="currentColor" strokeWidth=".95" strokeLinecap="round">
        <path d="M8 36 286 101m-7-6 7 6-9 2M265 8 26 137l5-8m-5 8 9 1M150 140V5l-4 8m4-8 4 8" />
        <path
          strokeDasharray="3 4"
          opacity=".6"
          d="M55 8v105l167-66v58M95 115l154-72M206 7l-4 89"
        />
        {Array.from({ length: 20 }, (_, i) => {
          const v = i / 10 - 1;
          return (
            <polygon
              key={i}
              points={
                line(v) +
                " " +
                line(v + 0.1)
                  .split(" ")
                  .reverse()
                  .join(" ")
              }
              fill="var(--paper)"
              strokeWidth=".82"
            />
          );
        })}
        {Array.from({ length: 21 }, (_, i) => (
          <polyline key={i} points={line(i / 10 - 1, true)} strokeWidth=".8" />
        ))}
        <polyline points={line(0.2)} stroke="var(--accent)" strokeWidth="2.6" />
        <path d="M150 5v64M171 71v54" strokeDasharray="3 3" />
        <circle
          cx="171"
          cy="71"
          r="4.5"
          stroke="var(--paper)"
          fill="var(--accent)"
        />
      </g>
      <g
        fill="currentColor"
        fontFamily="Georgia,serif"
        fontStyle="italic"
        fontSize="15"
      >
        <text x="158" y="12">
          z
        </text>
        <text x="287" y="113">
          x
        </text>
        <text x="13" y="140">
          y
        </text>
      </g>
    </svg>
  );
}
