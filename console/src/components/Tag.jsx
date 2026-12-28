// Engraved label plate: the honesty badge carried by every group of figures.
const TEXT = {
  real: "Real data",
  synthetic: "Synthetic data",
  simulated: "Simulated",
  proxy: "Proxy",
  assumption: "Planning assumption",
  missing: "Not available",
  roadmap: "Not built yet",
};

export default function Tag({ kind }) {
  return <span className={`tag tag-${kind}`}>{TEXT[kind]}</span>;
}
