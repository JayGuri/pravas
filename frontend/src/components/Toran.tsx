import { cn } from "@/lib/cn";

/** One marigold head: two rings of petals around a centre. */
function Flower({ x, y, r, tone }: { x: number; y: number; r: number; tone: "orange" | "yellow" }) {
  const [outer, inner, core] = tone === "orange" ? ["#e8590c", "#f97316", "#fdba4d"] : ["#fff1b8", "#ffe07a", "#f97316"];
  const ring = (n: number, dist: number, size: number, turn = 0) =>
    Array.from({ length: n }, (_, i) => {
      const a = ((i + turn) / n) * 2 * Math.PI;
      return <circle key={i} cx={+(x + Math.cos(a) * dist).toFixed(1)} cy={+(y + Math.sin(a) * dist).toFixed(1)} r={size} />;
    });
  return (
    <g>
      <g fill={outer}>{ring(9, r * 0.68, r * 0.36)}</g>
      <g fill={inner}>{ring(7, r * 0.36, r * 0.32, 0.5)}</g>
      <circle cx={x} cy={y} r={r * 0.26} fill={core} />
    </g>
  );
}

const Leaf = ({ x, y, h }: { x: number; y: number; h: number }) => (
  <g>
    <path d={`M${x} ${y}c${-h * 0.3} ${h * 0.3} ${-h * 0.2} ${h * 0.72} 0 ${h}c${h * 0.2} ${-h * 0.28} ${h * 0.3} ${-h * 0.7} 0 ${-h}z`} fill="#1f7a45" />
    <path d={`M${x} ${y + 4}v${h - 12}`} stroke="#10301f" strokeOpacity="0.35" strokeWidth="1.2" />
  </g>
);

const TILE = 180;
const DROP = [0, 13, 21, 24, 21, 13]; // the swag between two hanging strings

/** A marigold-and-mango-leaf garland, the kind hung over a doorway when someone leaves for a journey. */
export function Toran({ className }: { className?: string }) {
  return (
    <svg aria-hidden className={cn("pointer-events-none block w-full", className)} height="112">
      <defs>
        <pattern id="toran" width={TILE} height="112" patternUnits="userSpaceOnUse">
          {[45, 90, 135].map((x) => <Leaf key={x} x={x} y={x === 90 ? 28 : 20} h={42} />)}
          {/* The hanging string sits on the tile edge, so each half is drawn on its own side. */}
          {[0, TILE].map((x) => (
            <g key={x}>
              <Leaf x={x} y={66} h={40} />
              {[26, 44, 62].map((y, i) => <Flower key={y} x={x} y={y} r={11} tone={i % 2 ? "orange" : "yellow"} />)}
            </g>
          ))}
          {[...DROP, 0].map((dy, i) => <Flower key={i} x={i * 30} y={6 + dy} r={i % 3 === 0 ? 15 : 13} tone={i % 2 ? "yellow" : "orange"} />)}
        </pattern>
      </defs>
      <rect width="100%" height="112" fill="url(#toran)" />
    </svg>
  );
}
