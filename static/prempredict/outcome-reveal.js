// Fills the outcome bar once, left to right, and counts each percentage with its own segment.
// The page renders the final numbers and widths, so without JavaScript nothing is lost.

const FILL_DELAY_MS = 500; // the crests are almost together by then
const FILL_MS = 1800; // the headline in prediction.css lands as the fill settles
const easeOutQuad = (t) => 1 - (1 - t) ** 2;

function revealOutcomes() {
  const segments = [...document.querySelectorAll(".outcome-share")];
  const numbers = [...document.querySelectorAll(".outcome-percent")];
  if (!segments.length || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const shares = segments.map((segment) => Number(segment.dataset.percent));
  const render = (filled) => {
    let before = 0;
    shares.forEach((share, i) => {
      // How much of this segment the fill has reached: 0 until it gets there, then up to its share.
      const reached = Math.min(Math.max(filled - before, 0), share);
      segments[i].style.width = `${reached}%`;
      numbers[i].textContent = `${Math.round(reached)}%`;
      before += share;
    });
  };

  render(0);
  const start = performance.now() + FILL_DELAY_MS;
  const tick = (now) => {
    const progress = Math.min(Math.max((now - start) / FILL_MS, 0), 1);
    render(100 * easeOutQuad(progress));
    if (progress < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

revealOutcomes();
