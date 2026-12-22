import { memo, type ReactNode } from "react";

/**
 * Every dish on the menus, drawn from above. The menus come without photographs, and a stock photo
 * would show food that nobody here cooks, so each dish has an illustration of its kind instead.
 */

const C = {
  ember: "#ee3f24",
  emberDark: "#b92812",
  cream: "#ffefcb",
  matcha: "#023820",
  leaf: "#2f7d46",
  leafLight: "#6fae4e",
  yolk: "#f9a11b",
  yolkDark: "#cf7608",
  tofu: "#fff4e6",
  crust: "#c96a1c",
  brown: "#6e2f16",
  dark: "#3b1a10",
  pink: "#ff9d86",
  onion: "#a63a5c",
} as const;

type Point = { x: number; y: number; a: number; r: number };

/** The same dish always gets the same drawing. */
function random(seed: string) {
  let h = 2166136261;
  for (const ch of seed) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    return ((h ^= h >>> 16) >>> 0) / 4294967296;
  };
}

const round = (n: number) => Math.round(n * 10) / 10;

/** Evenly spread but irregular places inside a circle, as food falls on a plate. */
function spread(rand: () => number, n: number, radius: number, jitter = 5): Point[] {
  return Array.from({ length: n }, (_, i) => {
    const d = Math.sqrt((i + 0.5) / n) * radius;
    const angle = i * 2.39996 + rand() * 0.5;
    return {
      x: round(100 + Math.cos(angle) * d + (rand() - 0.5) * jitter),
      y: round(100 + Math.sin(angle) * d + (rand() - 0.5) * jitter),
      a: Math.round(rand() * 360),
      r: rand(),
    };
  });
}

const at = (p: Point, children: ReactNode, key: number, scale = 1) => (
  <g key={key} transform={`translate(${p.x} ${p.y}) rotate(${p.a}) scale(${scale})`}>
    {children}
  </g>
);

const Coriander = () => (
  <g fill={C.leaf}>
    <circle cx="0" cy="-4" r="4.2" />
    <circle cx="-4" cy="1.5" r="3.8" />
    <circle cx="4" cy="1.5" r="3.8" />
    <path d="M0 0v8" stroke={C.leaf} strokeWidth="1.8" />
  </g>
);

const Cube = ({ top, side }: { top: string; side: string }) => (
  <>
    <rect x="-10" y="-7" width="22" height="19" rx="4" fill={side} />
    <rect x="-11" y="-10" width="22" height="19" rx="4" fill={top} />
    <path d="M-6-5h9" stroke={side} strokeWidth="2" strokeLinecap="round" opacity=".55" />
  </>
);

const Chicken = ({ top, side }: { top: string; side: string }) => (
  <>
    <path d="M-14 3C-15-9-4-14 5-12s12 9 9 17-12 9-18 7-9-3-10-9Z" fill={side} />
    <path d="M-13 0C-14-10-4-14 5-12s10 8 8 14-11 8-17 7-8-3-9-9Z" fill={top} />
    <path
      d="M-6-5c4-3 8-3 11-1"
      stroke={side}
      strokeWidth="2.4"
      strokeLinecap="round"
      fill="none"
    />
  </>
);

const Prawn = () => (
  <>
    <path
      d="M-13 6C-15-7-4-15 7-12c7 2 9 8 6 12-4-4-9-5-13-2-3 2-4 6-3 10-5 1-9 0-10-2Z"
      fill={C.pink}
    />
    <path
      d="M-10-2 -4 2M-5-9l3 6M3-12l0 7"
      stroke={C.ember}
      strokeWidth="2.2"
      strokeLinecap="round"
    />
    <path d="M13 0l7-3-2 8Z" fill={C.ember} />
  </>
);

const Egg = () => (
  <>
    <ellipse rx="14" ry="11" fill={C.tofu} />
    <circle cx="1" r="6" fill={C.yolk} />
  </>
);

const Lemon = () => (
  <>
    <circle r="11" fill={C.yolk} />
    <circle r="8.4" fill={C.cream} />
    {[0, 60, 120].map((a) => (
      <path key={a} d="M-7 0H7" stroke={C.yolk} strokeWidth="2" transform={`rotate(${a})`} />
    ))}
  </>
);

const Bowl = ({
  x,
  y,
  r,
  fill,
  dots,
}: Record<"x" | "y" | "r", number> & { fill: string; dots?: string }) => (
  <g transform={`translate(${x} ${y})`}>
    <circle r={r} fill={C.tofu} />
    <circle r={r - 4} fill={fill} />
    {dots &&
      [40, 160, 280].map((a) => (
        <circle key={a} cx={(r - 11) * 0.8} r="2.6" fill={dots} transform={`rotate(${a})`} />
      ))}
  </g>
);

const Onion = () => (
  <g fill="none" stroke={C.onion} strokeWidth="2.6">
    <circle r="9" stroke="#e7a9bb" />
    <path d="M-9 0a9 9 0 0 1 18 0" />
  </g>
);

interface CurryLook {
  sauce: string;
  rim: string;
  piece?: () => ReactNode;
  n?: number;
  swirl?: boolean;
  bits?: string[];
}

function curry(seed: string, { sauce, rim, piece, n = 7, swirl, bits = [] }: CurryLook) {
  const rand = random(seed);
  return (
    <>
      <circle cx="100" cy="100" r="70" fill={rim} />
      <circle cx="100" cy="99" r="65" fill={sauce} />
      {bits.flatMap((colour, b) =>
        spread(rand, 7, 56, 14).map((p, i) =>
          at(p, <rect x="-6" y="-2.5" width="12" height="5" rx="2" fill={colour} />, b * 10 + i),
        ),
      )}
      {piece && spread(rand, n, 46, 6).map((p, i) => at(p, piece(), 100 + i, 1.12))}
      {swirl && (
        <path
          d="M60 104c4-30 40-44 62-24s8 52-18 48-22-34-2-34 12 20 2 18"
          fill="none"
          stroke={C.tofu}
          strokeWidth="4.5"
          strokeLinecap="round"
        />
      )}
      {spread(rand, 5, 54, 10).map((p, i) => at(p, <Coriander />, 200 + i))}
    </>
  );
}

function rice(seed: string, tints: string[], top: () => ReactNode, n = 5, garnish = true) {
  const rand = random(seed);
  const grains = spread(rand, 130, 65, 6);
  return (
    <>
      <circle cx="100" cy="100" r="68" fill={tints[0]} />
      {tints.slice(1).map((tint, t) => (
        <path
          key={tint}
          d={grains
            .filter((_, i) => i % (tints.length - 1) === t)
            .map((p) => {
              const [dx, dy] = [4.5 * Math.cos(p.a), 4.5 * Math.sin(p.a)];
              return `M${round(p.x - dx)} ${round(p.y - dy)}L${round(p.x + dx)} ${round(p.y + dy)}`;
            })
            .join("")}
          stroke={tint}
          strokeWidth="3.6"
          strokeLinecap="round"
        />
      ))}
      {spread(rand, n, 42, 8).map((p, i) => at(p, top(), 300 + i, 1.12))}
      {garnish && spread(rand, 6, 58, 8).map((p, i) => at(p, <Coriander />, 400 + i))}
    </>
  );
}

function noodles(seed: string) {
  const rand = random(seed);
  const colours = [C.yolk, "#ffc45e", C.yolkDark, "#ffd58a"];
  return (
    <>
      <circle cx="100" cy="100" r="67" fill={C.yolkDark} />
      {Array.from({ length: 26 }, (_, i) => {
        const r = 12 + (i % 9) * 6;
        const x = 100 + (rand() - 0.5) * 22;
        const y = 100 + (rand() - 0.5) * 22;
        return (
          <circle
            key={i}
            cx={round(x)}
            cy={round(y)}
            r={r}
            fill="none"
            stroke={colours[i % 4]}
            strokeWidth="4.4"
            strokeLinecap="round"
            strokeDasharray={`${round(r * 3.4)} ${round(r * 2.9)}`}
            transform={`rotate(${Math.round(rand() * 360)} 100 100)`}
          />
        );
      })}
      {[C.ember, C.leafLight, C.ember, C.leaf].flatMap((colour, c) =>
        spread(rand, 4, 50, 22).map((p, i) =>
          at(
            p,
            <path
              d="M-9 0q9-6 18 0"
              stroke={colour}
              strokeWidth="4"
              fill="none"
              strokeLinecap="round"
            />,
            c * 10 + i,
          ),
        ),
      )}
    </>
  );
}

const BananaLeaf = () => (
  <g transform="rotate(-24 100 100)">
    <path d="M22 100C40 48 150 44 180 100 150 156 40 152 22 100Z" fill={C.leaf} />
    <path d="M22 100h158" stroke={C.leafLight} strokeWidth="3" />
    {[50, 72, 94, 116, 138].map((x) => (
      <path key={x} d={`M${x} 100l10-34M${x} 100l10 34`} stroke={C.leafLight} strokeWidth="1.6" />
    ))}
  </g>
);

function dosa(filled: boolean) {
  return (
    <>
      <BananaLeaf />
      <g transform="rotate(-24 100 100)">
        <rect x="22" y="84" width="156" height="44" rx="21" fill={C.crust} />
        <rect x="22" y="78" width="156" height="44" rx="21" fill={C.yolk} />
        <path d="M36 92h128M34 104h120" stroke={C.yolkDark} strokeWidth="3" strokeLinecap="round" />
        {[48, 70, 96, 120, 146].map((x, i) => (
          <ellipse
            key={x}
            cx={x}
            cy={i % 2 ? 98 : 110}
            rx="8"
            ry="4"
            fill={C.crust}
            opacity=".75"
          />
        ))}
        {filled && <path d="M168 84c10 4 10 28 0 33-7-6-7-26 0-33Z" fill={C.ember} />}
      </g>
      <Bowl x={62} y={56} r={20} fill={C.tofu} dots={C.leaf} />
      <Bowl x={142} y={148} r={22} fill={filled ? C.ember : C.crust} dots={C.yolk} />
    </>
  );
}

function rounds(kind: "idli" | "vada" | "gulab" | "rasmalai") {
  const places =
    kind === "gulab"
      ? [
          [78, 76],
          [122, 78],
          [100, 114],
          [66, 118],
          [134, 120],
        ]
      : [
          [76, 78],
          [120, 72],
          [78, 124],
        ];
  return (
    <>
      {kind === "idli" || kind === "vada" ? (
        <BananaLeaf />
      ) : (
        <circle cx="100" cy="100" r="68" fill={kind === "gulab" ? C.yolkDark : "#ffe3a0"} />
      )}
      {places.map(([x, y], i) => (
        <g key={i} transform={`translate(${x} ${y})`}>
          {kind === "idli" && (
            <>
              <circle cy="4" r="25" fill="#e9d3a4" />
              <circle r="25" fill={C.tofu} />
              <circle r="15" fill="none" stroke="#f1dfb8" strokeWidth="3" />
            </>
          )}
          {kind === "vada" && (
            <>
              <circle cy="4" r="25" fill={C.brown} />
              <circle r="25" fill={C.crust} />
              <circle r="17" fill="none" stroke={C.yolk} strokeWidth="3" strokeDasharray="5 7" />
              <circle r="7" fill={C.leaf} />
            </>
          )}
          {kind === "gulab" && (
            <>
              <circle cy="3" r="19" fill={C.dark} />
              <circle r="19" fill={C.brown} />
              <path
                d="M-9-7a12 12 0 0 1 10-5"
                stroke={C.pink}
                strokeWidth="3.4"
                strokeLinecap="round"
                fill="none"
              />
            </>
          )}
          {kind === "rasmalai" && (
            <>
              <circle cy="3" r="24" fill="#e6b95a" />
              <circle r="24" fill={C.tofu} />
              <path
                d="M-7-3l5 4M3-6l3 6M-2 7l7-1"
                stroke={C.leaf}
                strokeWidth="3.4"
                strokeLinecap="round"
              />
              <path d="M-10 6l6 4M8 2l4-6" stroke={C.ember} strokeWidth="2" strokeLinecap="round" />
            </>
          )}
        </g>
      ))}
      {(kind === "idli" || kind === "vada") && (
        <Bowl x={136} y={128} r={28} fill={C.crust} dots={C.leafLight} />
      )}
      {kind === "gulab" && at({ x: 100, y: 88, a: 20, r: 0 }, <Coriander />, 9)}
    </>
  );
}

function buns(kind: "bhaji" | "vada" | "dabeli") {
  const Bun = ({ x, y, a, inside }: { x: number; y: number; a: number; inside?: string }) => (
    <g transform={`translate(${x} ${y}) rotate(${a})`}>
      {inside && <rect x="-33" y="-20" width="66" height="50" rx="16" fill={inside} />}
      <rect x="-31" y="-27" width="62" height="46" rx="17" fill={C.crust} />
      <rect x="-31" y="-31" width="62" height="46" rx="17" fill={C.yolk} />
      <path
        d="M-18-20q12-7 28-3"
        stroke={C.cream}
        strokeWidth="4"
        strokeLinecap="round"
        fill="none"
      />
    </g>
  );
  if (kind === "bhaji") {
    return (
      <>
        <Bun x={66} y={136} a={-18} />
        <Bun x={132} y={140} a={12} />
        <Bowl x={98} y={78} r={42} fill={C.ember} />
        <rect x="88" y="68" width="19" height="15" rx="3" fill={C.cream} />
        {[
          [74, 84],
          [118, 94],
          [98, 56],
        ].map(([x, y], i) => at({ x: x!, y: y!, a: i * 70, r: 0 }, <Coriander />, i))}
      </>
    );
  }
  return (
    <>
      <Bun x={76} y={82} a={-14} inside={kind === "vada" ? C.leafLight : C.emberDark} />
      <Bun x={126} y={130} a={16} inside={kind === "vada" ? C.leafLight : C.emberDark} />
      <Bowl x={136} y={66} r={20} fill={kind === "vada" ? C.leaf : C.ember} />
      <g transform="translate(62 142) rotate(-30)">
        <path d="M-20 0Q0-16 20-1 4 9-20 0Z" fill={C.leaf} />
        <path d="M-20 0l-8-3" stroke={C.leaf} strokeWidth="3" strokeLinecap="round" />
      </g>
    </>
  );
}

function puris() {
  const ring = Array.from({ length: 7 }, (_, i) => (i * 360) / 7);
  return (
    <>
      <circle cx="100" cy="100" r="68" fill="#ffdf9d" />
      {ring.map((a) => (
        <g key={a} transform={`rotate(${a} 100 100) translate(100 51)`}>
          <circle cy="3" r="18" fill={C.crust} />
          <circle r="18" fill={C.yolk} />
          <circle r="9.5" fill={C.leaf} />
          <circle cx="2" cy="-2" r="3" fill={C.leafLight} />
        </g>
      ))}
      <Bowl x={100} y={100} r={26} fill={C.leaf} dots={C.yolk} />
    </>
  );
}

function roll() {
  const One = ({ y }: { y: number }) => (
    <g transform={`translate(0 ${y})`}>
      <rect x="30" y="-13" width="140" height="35" rx="16" fill={C.crust} />
      <rect x="30" y="-18" width="140" height="35" rx="16" fill="#ffc97a" />
      {[52, 78, 98].map((x) => (
        <ellipse key={x} cx={x} cy={x % 4 ? -6 : 6} rx="8" ry="4" fill={C.crust} opacity=".7" />
      ))}
      <path d="M112-18h42a16 16 0 0 1 16 16v3a16 16 0 0 1-16 16h-42Z" fill={C.ember} />
      <path d="M124-18v35M138-18v35M152-17v33" stroke={C.cream} strokeWidth="4" />
      <ellipse cx="33" cy="0" rx="8" ry="15" fill={C.leafLight} />
      <circle cx="32" cy="-5" r="4" fill={C.ember} />
      <circle cx="34" cy="5" r="4" fill={C.onion} />
    </g>
  );
  return (
    <g transform="rotate(-28 100 100)">
      <One y={78} />
      <One y={124} />
    </g>
  );
}

function salad(seed: string, piece: () => ReactNode, n = 5) {
  const rand = random(seed);
  const greens = [C.leaf, C.leafLight, "#4c9750"];
  return (
    <>
      <circle cx="100" cy="100" r="66" fill={C.leaf} />
      {spread(rand, 17, 52, 6).map((p, i) =>
        at(
          p,
          <>
            <path d="M-22 0C-15-17 12-17 22 0 12 15-15 15-22 0Z" fill={greens[i % 3]} />
            <path d="M-18 0h34" stroke={C.matcha} strokeWidth="1.6" opacity=".5" />
          </>,
          i,
        ),
      )}
      {spread(rand, 5, 50, 16).map((p, i) =>
        at(
          p,
          i % 2 ? (
            <Onion />
          ) : (
            <>
              <circle r="9" fill={C.ember} />
              <circle r="5" fill={C.pink} />
            </>
          ),
          50 + i,
        ),
      )}
      {spread(rand, n, 40, 10).map((p, i) => at(p, piece(), 70 + i, 1.1))}
    </>
  );
}

function bread(kind: "paratha" | "bhature") {
  return (
    <>
      <circle cx="90" cy="90" r="56" fill={C.crust} />
      <circle cx="90" cy="86" r="56" fill={kind === "paratha" ? C.yolk : "#ffc765"} />
      <circle
        cx="90"
        cy="86"
        r="42"
        fill="none"
        stroke={C.yolkDark}
        strokeWidth="2.6"
        strokeDasharray="16 11"
      />
      {[
        [70, 62],
        [108, 70],
        [84, 98],
        [60, 96],
        [112, 104],
      ].map(([x, y], i) => (
        <ellipse
          key={i}
          cx={x}
          cy={y}
          rx="10"
          ry="6"
          fill={C.crust}
          opacity=".75"
          transform={`rotate(${i * 40} ${x} ${y})`}
        />
      ))}
      {kind === "paratha" ? (
        <>
          <rect x="80" y="74" width="20" height="16" rx="3" fill={C.tofu} />
          <Bowl x={146} y={138} r={26} fill={C.tofu} dots={C.leaf} />
        </>
      ) : (
        <>
          <Bowl x={138} y={136} r={35} fill={C.brown} />
          {[
            [126, 124],
            [146, 122],
            [134, 142],
            [152, 142],
            [140, 157],
          ].map(([x, y], i) => (
            <circle key={i} cx={x} cy={y} r="8" fill={i % 2 ? C.yolk : C.yolkDark} />
          ))}
        </>
      )}
    </>
  );
}

function thali() {
  const bowls = [C.ember, C.yolk, C.leaf, C.crust, C.tofu];
  return (
    <>
      <circle cx="100" cy="100" r="70" fill="#f3dcae" />
      <circle cx="100" cy="112" r="30" fill={C.crust} />
      <circle cx="100" cy="109" r="30" fill="#ffc765" />
      <circle
        cx="100"
        cy="109"
        r="20"
        fill="none"
        stroke={C.yolkDark}
        strokeWidth="2.4"
        strokeDasharray="9 8"
      />
      {bowls.map((fill, i) => {
        const a = ((-162 + i * 36) * Math.PI) / 180;
        return (
          <Bowl
            key={fill}
            x={round(100 + Math.cos(a) * 49)}
            y={round(104 + Math.sin(a) * 49)}
            r={16.5}
            fill={fill}
            dots={i % 2 ? C.leaf : C.cream}
          />
        );
      })}
      <ellipse cx="66" cy="142" rx="17" ry="10" fill={C.tofu} transform="rotate(38 66 142)" />
      {at({ x: 138, y: 142, a: 10, r: 0 }, <Lemon />, 1)}
    </>
  );
}

function fish() {
  return (
    <>
      <g transform="rotate(-24 100 100)">
        <path
          d="M30 104C52 62 118 62 148 100l26-20c6 14 6 34 0 48l-26-20C118 146 52 146 30 104Z"
          fill={C.brown}
        />
        <path
          d="M30 100C52 58 118 58 148 96l26-20c6 14 6 34 0 48l-26-20C118 142 52 142 30 100Z"
          fill={C.crust}
        />
        <path
          d="M66 82q10 18 0 38M88 76q11 24 0 50M110 80q10 20 0 42"
          stroke={C.yolk}
          strokeWidth="4.5"
          fill="none"
          strokeLinecap="round"
        />
        <circle cx="48" cy="96" r="4.5" fill={C.tofu} />
        <circle cx="48" cy="96" r="2" fill={C.dark} />
      </g>
      {at({ x: 146, y: 146, a: 20, r: 0 }, <Lemon />, 1, 1.3)}
      {at({ x: 58, y: 54, a: 0, r: 0 }, <Onion />, 2, 1.2)}
      {at({ x: 78, y: 150, a: 60, r: 0 }, <Coriander />, 3, 1.4)}
      {at({ x: 118, y: 48, a: 10, r: 0 }, <Coriander />, 4, 1.4)}
    </>
  );
}

function crab() {
  const leg = (y: number, side: 1 | -1) => (
    <path
      d={`M${side * 22} ${y}q${side * 24} ${y - 8} ${side * 30} ${y + 16}`}
      key={`${y}${side}`}
    />
  );
  return (
    <>
      <circle cx="100" cy="100" r="68" fill={C.yolkDark} />
      <g transform="translate(100 106)">
        <g fill="none" stroke={C.emberDark} strokeWidth="7" strokeLinecap="round">
          {[-6, 6, 18].flatMap((y) => [leg(y, 1), leg(y, -1)])}
          <path d="M20-14Q44-22 38-44M-20-14Q-44-22-38-44" />
        </g>
        <path d="M26-46a13 13 0 1 1 22 12l-9-10Z M-26-46a13 13 0 1 0-22 12l9-10Z" fill={C.ember} />
        <ellipse cy="3" rx="33" ry="25" fill={C.emberDark} />
        <ellipse rx="33" ry="25" fill={C.ember} />
        <path
          d="M-16-6q16-10 32 0"
          stroke={C.pink}
          strokeWidth="4"
          fill="none"
          strokeLinecap="round"
        />
      </g>
      {[
        [54, 134],
        [146, 136],
        [100, 148],
      ].map(([x, y], i) => at({ x: x!, y: y!, a: i * 50, r: 0 }, <Coriander />, i, 1.2))}
    </>
  );
}

function slabs(kind: "brownie" | "chikki") {
  const [top, side] = kind === "brownie" ? [C.brown, C.dark] : [C.yolk, C.crust];
  return (
    <>
      {[
        [72, 80, -12],
        [126, 74, 9],
        [98, 128, 4],
      ].map(([x, y, a], i) => (
        <g key={i} transform={`translate(${x} ${y}) rotate(${a})`}>
          <rect x="-25" y="-19" width="50" height="46" rx="5" fill={side} />
          <rect x="-25" y="-25" width="50" height="46" rx="5" fill={top} />
          {[
            [-13, -14],
            [6, -10],
            [-6, 4],
            [13, 8],
            [-16, 10],
          ].map(([dx, dy], n) => (
            <ellipse
              key={n}
              cx={dx}
              cy={dy}
              rx="6"
              ry="4"
              fill={kind === "brownie" ? (n % 2 ? C.crust : C.dark) : C.cream}
              transform={`rotate(${n * 50} ${dx} ${dy})`}
            />
          ))}
        </g>
      ))}
      {kind === "brownie" && (
        <path
          d="M40 120q22-34 48-26t44-34 34 6"
          stroke={C.cream}
          strokeWidth="4"
          fill="none"
          strokeLinecap="round"
        />
      )}
    </>
  );
}

function custard(seed: string) {
  const rand = random(seed);
  const fruit = [C.ember, C.leafLight, C.yolk, C.onion];
  return (
    <>
      <circle cx="100" cy="100" r="68" fill="#ffd982" />
      <circle cx="100" cy="98" r="62" fill="#ffe7ac" />
      {spread(rand, 15, 50, 8).map((p, i) =>
        at(
          p,
          i % 4 === 2 ? (
            <Lemon />
          ) : (
            <>
              <circle r="9" fill={fruit[i % 4]} />
              <circle cx="-2" cy="-3" r="2.6" fill={C.tofu} />
            </>
          ),
          i,
        ),
      )}
    </>
  );
}

const paneer = () => <Cube top={C.tofu} side="#eec77f" />;
const tikka = () => <Cube top="#ffb458" side={C.crust} />;
const chicken = () => <Chicken top={C.crust} side={C.brown} />;
const mutton = () => <Chicken top={C.brown} side={C.dark} />;
const ball = () => (
  <>
    <circle cy="2" r="14" fill={C.dark} />
    <circle r="14" fill={C.brown} />
    <path d="M-6-6q5-4 10-1" stroke={C.yolk} strokeWidth="2.6" fill="none" strokeLinecap="round" />
  </>
);
const veg = () => (
  <>
    <rect x="-9" y="-6" width="18" height="12" rx="4" fill={C.ember} />
    <circle cx="8" cy="7" r="6" fill={C.leafLight} />
  </>
);
const nothing = () => null;
const BIRYANI = ["#f2a93b", "#fff0c9", "#ffc55a", C.crust, "#ffe2a1"];
const FRIED = ["#e7a14a", "#ffe6b3", "#f6bc62"];

type Rim = "cream" | "ember" | "matcha" | "yolk";

/** First match wins, so the particular names come before the general ones. */
const DISHES: [RegExp, Rim, (name: string) => ReactNode][] = [
  [/Mysore Masala Dosa/, "cream", () => dosa(true)],
  [/Dosa/, "cream", () => dosa(false)],
  [/Idli/, "cream", () => rounds("idli")],
  [/Medu Vada/, "cream", () => rounds("vada")],
  [/Upma/, "ember", (n) => rice(n, ["#f0d49a", C.tofu, "#ffe9bd"], veg, 5)],
  [/Lemon Rice/, "matcha", (n) => rice(n, ["#f4b528", "#ffe07a", "#ffd04d"], () => <Lemon />, 3)],
  [/Jeera/, "ember", (n) => rice(n, ["#ecd5a3", C.tofu, "#fff9ee", C.brown], nothing, 0)],
  [/Khichdi/, "matcha", (n) => rice(n, ["#eeb23f", "#ffd978", "#f7c258"], veg, 4)],
  [/Schezwan/, "cream", (n) => rice(n, ["#c8391d", "#f7a05c", "#ff8152", C.cream], veg, 6)],
  [/Egg Fried/, "matcha", (n) => rice(n, FRIED, () => <Egg />, 4)],
  [/Egg Biryani/, "ember", (n) => rice(n, BIRYANI, () => <Egg />, 5)],
  [/Paneer Biryani/, "matcha", (n) => rice(n, BIRYANI, paneer, 6)],
  [/Mutton Biryani/, "cream", (n) => rice(n, BIRYANI, mutton, 5)],
  [/Chicken Biryani/, "ember", (n) => rice(n, BIRYANI, chicken, 5)],
  [/Biryani/, "matcha", (n) => rice(n, BIRYANI, veg, 7)],
  [/Noodles/, "ember", noodles],
  [/Pav Bhaji/, "cream", () => buns("bhaji")],
  [/Vada Pav/, "ember", () => buns("vada")],
  [/Dabeli/, "matcha", () => buns("dabeli")],
  [/Pani Puri/, "ember", puris],
  [/Bhel/, "matcha", (n) => rice(n, ["#eab35a", C.cream, "#ffd691", C.crust], () => <Onion />, 5)],
  [/Kathi/, "cream", roll],
  [/Sprouts/, "ember", (n) => salad(n, () => <circle r="7" fill={C.cream} />, 9)],
  [/Tikka Salad/, "cream", (n) => salad(n, tikka)],
  [/Quinoa/, "ember", (n) => salad(n, () => <Lemon />, 3)],
  [/Grilled Chicken/, "cream", (n) => salad(n, chicken)],
  [/Rasmalai/, "matcha", () => rounds("rasmalai")],
  [/Gulab/, "cream", () => rounds("gulab")],
  [/Custard/, "ember", custard],
  [/Chikki/, "matcha", () => slabs("chikki")],
  [/Brownie/, "cream", () => slabs("brownie")],
  [/Bhature/, "matcha", () => bread("bhature")],
  [/Paratha/, "ember", () => bread("paratha")],
  [/Thali/, "matcha", thali],
  [/Fish/, "cream", fish],
  [/Crab/, "cream", crab],
  [
    /Prawn/,
    "matcha",
    (n) => curry(n, { sauce: C.yolk, rim: C.yolkDark, piece: () => <Prawn />, n: 7 }),
  ],
  [
    /Manchurian/,
    "cream",
    (n) => curry(n, { sauce: "#8e3518", rim: C.dark, piece: ball, bits: [C.leafLight] }),
  ],
  [
    /Chilli Paneer/,
    "cream",
    (n) =>
      curry(n, { sauce: C.emberDark, rim: C.brown, piece: paneer, bits: [C.leafLight, C.ember] }),
  ],
  [
    /Kung Pao/,
    "matcha",
    (n) => curry(n, { sauce: "#a83a14", rim: C.brown, piece: chicken, bits: [C.ember, C.yolk] }),
  ],
  [
    /Chettinad/,
    "yolk",
    (n) => curry(n, { sauce: C.brown, rim: C.dark, piece: chicken, bits: [C.leaf] }),
  ],
  [/Rogan Josh/, "yolk", (n) => curry(n, { sauce: C.emberDark, rim: C.brown, piece: mutton })],
  [
    /Butter Chicken/,
    "matcha",
    (n) => curry(n, { sauce: "#f2702b", rim: C.ember, piece: chicken, n: 5, swirl: true }),
  ],
  [
    /Dal Makhani/,
    "yolk",
    (n) => curry(n, { sauce: "#7d3115", rim: C.dark, swirl: true, bits: [C.brown, C.crust] }),
  ],
  [
    /Kadai/,
    "yolk",
    (n) => curry(n, { sauce: "#d2521a", rim: C.brown, piece: paneer, bits: [C.leaf, C.ember] }),
  ],
  [/Paneer/, "matcha", (n) => curry(n, { sauce: "#f0642c", rim: C.ember, piece: paneer, n: 6 })],
];

const RIMS: Record<Rim, [string, string, string]> = {
  // rim, pattern on the rim, inside
  cream: ["#ffe2a6", C.ember, C.cream],
  ember: [C.ember, C.cream, C.tofu],
  matcha: ["#0d5a35", C.yolk, C.cream],
  yolk: [C.yolk, C.matcha, C.cream],
};

interface Props {
  name: string;
  className?: string;
}

export const Plate = memo(function Plate({ name, className = "" }: Props) {
  const [, rim, food] = DISHES.find(([kind]) => kind.test(name)) ?? DISHES.at(-1)!;
  const [edge, pattern, inside] = RIMS[rim];
  return (
    <svg viewBox="0 0 200 200" className={className} aria-hidden focusable="false">
      <circle cx="100" cy="100" r="99" fill={edge} />
      <circle
        cx="100"
        cy="100"
        r="89"
        fill="none"
        stroke={pattern}
        strokeWidth="6"
        strokeDasharray="6.4 9.13"
      />
      <circle cx="100" cy="100" r="79" fill={inside} />
      {food(name)}
    </svg>
  );
});
