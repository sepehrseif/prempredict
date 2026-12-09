// Turns each team <select> into a vertical ring of crests.
// The <select> stays in the form as the source of truth; without JavaScript it is shown instead.

const ITEM_HEIGHT = 64;
const FLING_SECONDS = 0.18; // how much of a fling's speed carries into the snap target
const DRAG_SPRING = { stiffness: 200, damping: 24 }; // slight settle after a fling
const STEP_SPRING = { stiffness: 500, damping: 45 }; // keyboard, wheel and clicks: no bounce
const NUMBER_TWEEN_MS = 250; // matches the stat bars' transition in prediction.css
const EASE_OUT = "cubic-bezier(0.23, 1, 0.32, 1)";
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const cards = JSON.parse(document.getElementById("team-cards").textContent);

const wrap = (value, size) => ((value % size) + size) % size;
const shortestTurn = (degrees) => wrap(degrees + 180, 360) - 180;
const formatRating = (value) => (Number.isInteger(value) ? String(value) : value.toFixed(1));
const easeOutQuart = (t) => 1 - (1 - t) ** 4;

// Count a rating from the value on screen to `to`, retargeting if called again mid-count.
function countTo(element, to) {
  cancelAnimationFrame(element.countFrame);
  const from = Number(element.dataset.value ?? element.textContent);
  element.dataset.value = to;
  if (reduceMotion.matches || from === to) {
    element.textContent = formatRating(to);
    return;
  }
  const whole = Number.isInteger(from) && Number.isInteger(to);
  const start = performance.now();
  const tick = (now) => {
    const progress = Math.min((now - start) / NUMBER_TWEEN_MS, 1);
    const value = from + (to - from) * easeOutQuart(progress);
    element.textContent = progress === 1 ? formatRating(to) : whole ? Math.round(value) : value.toFixed(1);
    if (progress < 1) element.countFrame = requestAnimationFrame(tick);
  };
  element.countFrame = requestAnimationFrame(tick);
}

class TeamRing {
  constructor(side, select) {
    this.side = side;
    this.select = select;
    this.ring = side.querySelector("[data-ring]");
    this.window = this.ring.querySelector(".ring-window");
    this.track = this.ring.querySelector(".ring-track");
    this.items = [...this.ring.querySelectorAll(".ring-item")];
    this.card = side.querySelector(".team-card");
    this.step = 360 / this.items.length;
    this.radius = ITEM_HEIGHT / 2 / Math.tan(Math.PI / this.items.length);
    this.disabledIndex = -1;
    this.wheelDelta = 0;
    this.highlight = this.ring.querySelector(".ring-highlight");

    this.items.forEach((item, index) => {
      item.style.transform = `rotateX(${-index * this.step}deg) translateZ(${this.radius}px)`;
    });
    this.index = Math.max(0, this.items.findIndex((item) => item.dataset.value === select.value));
    this.angle = this.target = this.index * this.step;
    this.settledIndex = this.index;
    this.render();
    this.markSelected();

    select.hidden = true;
    this.ring.hidden = false;
    this.bindEvents();
  }

  bindEvents() {
    this.ring.querySelectorAll("[data-step]").forEach((button) => {
      button.addEventListener("click", () => this.move(Number(button.dataset.step)));
    });
    this.window.addEventListener("keydown", (event) => this.onKey(event));
    this.window.addEventListener("wheel", (event) => this.onWheel(event), { passive: false });
    this.window.addEventListener("pointerdown", (event) => this.onPointerDown(event));
  }

  // ---- rendering: one transform on the track, opacity per item

  render() {
    this.track.style.transform = `translateZ(${-this.radius}px) rotateX(${this.angle}deg)`;
    const centre = wrap(Math.round(this.angle / this.step), this.items.length);
    this.items.forEach((item, index) => {
      const distance = Math.abs(shortestTurn(this.angle - index * this.step));
      item.style.opacity = Math.max(0, 1 - distance / (this.step * 4.2)).toFixed(3);
      item.classList.toggle("is-centre", index === centre);
    });
  }

  // ---- motion: a spring towards this.target, seeded with the current velocity

  animate(spring, velocity = 0) {
    cancelAnimationFrame(this.frame);
    if (reduceMotion.matches && !this.dragging && velocity === 0) {
      this.angle = this.target;
      this.render();
      this.settle();
      return;
    }
    this.velocity = velocity;
    let last = performance.now();
    const tick = (now) => {
      let remaining = Math.min(now - last, 64) / 1000;
      last = now;
      while (remaining > 0) {
        const dt = Math.min(remaining, 0.004);
        const force = -spring.stiffness * (this.angle - this.target) - spring.damping * this.velocity;
        this.velocity += force * dt;
        this.angle += this.velocity * dt;
        remaining -= dt;
      }
      if (Math.abs(this.velocity) < 0.5 && Math.abs(this.angle - this.target) < 0.05) {
        this.angle = this.target;
        this.render();
        this.settle();
        return;
      }
      this.render();
      this.frame = requestAnimationFrame(tick);
    };
    this.frame = requestAnimationFrame(tick);
  }

  // ---- selection

  indexAt(angle) {
    return wrap(Math.round(angle / this.step), this.items.length);
  }

  // Aim at the item nearest `angle`, stepping past the team picked on the other side.
  aimAt(angle, direction = 1) {
    let target = Math.round(angle / this.step) * this.step;
    if (this.indexAt(target) === this.disabledIndex) target += (direction || 1) * this.step;
    this.target = target;
    this.choose(this.indexAt(target));
  }

  move(steps) {
    this.aimAt(this.target + steps * this.step, Math.sign(steps));
    this.animate(STEP_SPRING);
  }

  goTo(index) {
    if (index === this.disabledIndex) return;
    this.aimAt(this.target + shortestTurn(index * this.step - this.target));
    this.animate(STEP_SPRING);
  }

  choose(index) {
    if (index === this.index) return;
    this.index = index;
    this.select.value = this.items[index].dataset.value;
    this.select.dispatchEvent(new Event("change", { bubbles: true }));
    this.markSelected();
    this.updateCard();
  }

  // The ring came to rest on a new team: flash its highlight to lock the pick in.
  // Runs once per pick, not for every team the ring passes while spinning.
  settle() {
    if (this.index === this.settledIndex) return;
    this.settledIndex = this.index;
    if (reduceMotion.matches) return;
    this.highlight.animate(
      [
        { boxShadow: "0 0 0 0 rgb(196 246 106 / 35%)", borderColor: "rgb(196 246 106 / 90%)" },
        { boxShadow: "0 0 0 0.5rem rgb(196 246 106 / 0%)", borderColor: "rgb(196 246 106 / 40%)" },
      ],
      { duration: 500, easing: EASE_OUT },
    );
  }

  markSelected() {
    this.items.forEach((item, index) => item.setAttribute("aria-selected", String(index === this.index)));
    this.window.setAttribute("aria-activedescendant", this.items[this.index].id);
  }

  disable(value) {
    this.disabledIndex = this.items.findIndex((item) => item.dataset.value === value);
    this.items.forEach((item, index) => item.setAttribute("aria-disabled", String(index === this.disabledIndex)));
  }

  updateCard() {
    const team = cards[this.index];
    this.card.querySelector(".card-crest").replaceChildren(
      this.items[this.index].querySelector(".crest").cloneNode(true),
    );
    this.card.querySelector(".card-name").textContent = team.name;
    this.card.style.setProperty("--team-colour", team.colour);
    countTo(this.card.querySelector(".overall-value"), team.overall);
    this.card.querySelectorAll(".stat").forEach((row, i) => {
      const [value, length] = team.stats[i];
      countTo(row.querySelector(".stat-value"), value);
      row.querySelector(".stat-fill").style.transform = `scaleX(${length})`;
    });
    // Fade the new crest and name in; skip it while the ring is spinning through teams quickly.
    const content = this.card.querySelectorAll(".card-crest > *, .card-name");
    if (content[1].getAnimations().length) return;
    const offset = reduceMotion.matches ? "none" : "translateY(4px)";
    content.forEach((element) => element.animate(
      [{ opacity: 0, transform: offset }, { opacity: 1, transform: "none" }],
      { duration: 200, easing: "cubic-bezier(0.23, 1, 0.32, 1)" },
    ));
  }

  // ---- input

  onKey(event) {
    const steps = { ArrowDown: 1, ArrowUp: -1, PageDown: 5, PageUp: -5 }[event.key];
    if (steps) {
      event.preventDefault();
      this.move(steps);
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      const last = this.items.length - 1;
      const edge = event.key === "Home" ? 0 : last;
      this.goTo(edge === this.disabledIndex ? edge + (edge === 0 ? 1 : -1) : edge);
    } else if (event.key === "Enter") {
      event.preventDefault();
      this.select.form.requestSubmit();
    } else if (/^[a-z]$/i.test(event.key)) {
      // Type a letter to jump to the next team starting with it.
      const count = this.items.length;
      for (let offset = 1; offset <= count; offset += 1) {
        const index = (this.index + offset) % count;
        const name = this.items[index].querySelector(".ring-name").textContent.trim().toLowerCase();
        if (name.startsWith(event.key.toLowerCase()) && index !== this.disabledIndex) {
          this.goTo(index);
          break;
        }
      }
    }
  }

  onWheel(event) {
    event.preventDefault();
    clearTimeout(this.wheelTimer);
    this.wheelTimer = setTimeout(() => { this.wheelDelta = 0; }, 200);
    this.wheelDelta += event.deltaMode === 1 ? event.deltaY * 33 : event.deltaY;
    if (Math.abs(this.wheelDelta) >= 50) {
      this.move(Math.sign(this.wheelDelta));
      this.wheelDelta = 0;
    }
  }

  onPointerDown(event) {
    if (event.button !== 0) return;
    this.window.setPointerCapture(event.pointerId);
    cancelAnimationFrame(this.frame); // catch the ring mid-spin
    this.dragging = true;
    const pressedItem = event.target.closest(".ring-item");
    const startY = event.clientY;
    const startAngle = this.angle;
    const degPerPx = this.step / ITEM_HEIGHT;
    let samples = [{ y: startY, t: event.timeStamp }];
    let moved = false;

    const onMove = (moveEvent) => {
      const dy = moveEvent.clientY - startY;
      if (Math.abs(dy) > 4) moved = true;
      // Track phase: the ring follows the pointer 1:1.
      this.angle = startAngle - dy * degPerPx;
      this.render();
      samples.push({ y: moveEvent.clientY, t: moveEvent.timeStamp });
      samples = samples.filter((sample) => moveEvent.timeStamp - sample.t < 100);
    };

    const onUp = (upEvent) => {
      this.window.removeEventListener("pointermove", onMove);
      this.window.removeEventListener("pointerup", onUp);
      this.window.removeEventListener("pointercancel", onUp);
      this.dragging = false;

      if (!moved) {
        // A tap on a crest brings that team to the centre.
        if (pressedItem) this.goTo(this.items.indexOf(pressedItem));
        else this.animate(STEP_SPRING);
        return;
      }
      // Release phase: carry the pointer's speed into a spring that snaps to a team.
      const first = samples[0];
      const elapsed = (upEvent.timeStamp - first.t) / 1000;
      const pxPerSecond = elapsed > 0 ? (upEvent.clientY - first.y) / elapsed : 0;
      const velocity = reduceMotion.matches ? 0 : -pxPerSecond * degPerPx;
      this.aimAt(this.angle + velocity * FLING_SECONDS, Math.sign(velocity));
      this.animate(DRAG_SPRING, velocity);
    };

    this.window.addEventListener("pointermove", onMove);
    this.window.addEventListener("pointerup", onUp);
    this.window.addEventListener("pointercancel", onUp);
  }
}

const sides = [...document.querySelectorAll(".side")].map(
  (side) => new TeamRing(side, side.querySelector(".team-select")),
);
const [home, away] = sides;
home.disable(away.select.value);
away.disable(home.select.value);
home.select.addEventListener("change", () => away.disable(home.select.value));
away.select.addEventListener("change", () => home.disable(away.select.value));
