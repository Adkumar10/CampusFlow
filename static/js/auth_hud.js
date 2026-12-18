// 0. Theme Persistence & Toggle
(function initTheme() {
  if (localStorage.getItem("campusflow-theme") === "light") {
    document.body.classList.add("light");
  }
  const themeToggle = document.getElementById("themeToggle");
  themeToggle?.addEventListener("click", () => {
    document.body.classList.toggle("light");
    localStorage.setItem(
      "campusflow-theme",
      document.body.classList.contains("light") ? "light" : "dark"
    );
  });
})();

// 1. Cyber Text Scramble on Main Heading
(function scrambleHeading() {
  const h1 = document.querySelector(".setup-container h1, .hero h1");
  if (!h1 || h1.children.length > 0) return;
  const finalText = h1.textContent;
  const chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@#$%&*";
  const duration = 850;
  const start = performance.now();

  function step(now) {
    const p = Math.min((now - start) / duration, 1);
    const revealed = Math.floor(p * finalText.length);
    let out = "";
    for (let i = 0; i < finalText.length; i++) {
      const ch = finalText[i];
      out += ch === " " || i < revealed ? ch : chars[Math.floor(Math.random() * chars.length)];
    }
    h1.textContent = out;
    if (p < 1) requestAnimationFrame(step);
    else h1.textContent = finalText;
  }
  requestAnimationFrame(step);
})();

// 2. Click Shockwave Ring
document.addEventListener("click", (e) => {
  if (e.target.closest("button, a, input, select, textarea, label")) return;
  const wave = document.createElement("span");
  wave.className = "cyber-shockwave";
  wave.style.left = `${e.clientX}px`;
  wave.style.top = `${e.clientY}px`;
  document.body.appendChild(wave);
  wave.addEventListener("animationend", () => wave.remove(), { once: true });
});

// 3. Interactive Neural Particle Constellation Background
(function initParticles() {
  const canvas = document.createElement("canvas");
  canvas.id = "cyber-canvas";
  document.body.prepend(canvas);

  const ctx = canvas.getContext("2d");
  let w = (canvas.width = window.innerWidth);
  let h = (canvas.height = window.innerHeight);

  const mouse = { x: null, y: null };
  window.addEventListener("mousemove", (e) => {
    mouse.x = e.clientX;
    mouse.y = e.clientY;
  });
  window.addEventListener("mouseleave", () => {
    mouse.x = null;
    mouse.y = null;
  });
  window.addEventListener("resize", () => {
    w = canvas.width = window.innerWidth;
    h = canvas.height = window.innerHeight;
  });

  const count = Math.min(55, Math.floor((w * h) / 24000));
  const nodes = Array.from({ length: count }, () => ({
    x: Math.random() * w,
    y: Math.random() * h,
    vx: (Math.random() - 0.5) * 0.5,
    vy: (Math.random() - 0.5) * 0.5,
    r: Math.random() * 1.7 + 0.8,
  }));

  function loop() {
    ctx.clearRect(0, 0, w, h);
    const isLight = document.body.classList.contains("light");
    const nodeColor = isLight ? "rgba(79, 70, 229, 0.35)" : "rgba(139, 130, 255, 0.5)";

    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i];
      a.x += a.vx;
      a.y += a.vy;
      if (a.x < 0 || a.x > w) a.vx *= -1;
      if (a.y < 0 || a.y > h) a.vy *= -1;

      ctx.beginPath();
      ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
      ctx.fillStyle = nodeColor;
      ctx.fill();

      for (let j = i + 1; j < nodes.length; j++) {
        const b = nodes[j];
        const d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d < 125) {
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(b.x, b.y);
          ctx.strokeStyle = `rgba(139, 130, 255, ${(1 - d / 125) * 0.2})`;
          ctx.lineWidth = 0.8;
          ctx.stroke();
        }
      }

      if (mouse.x !== null) {
        const md = Math.hypot(a.x - mouse.x, a.y - mouse.y);
        if (md < 165) {
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(mouse.x, mouse.y);
          ctx.strokeStyle = `rgba(56, 189, 248, ${(1 - md / 165) * 0.42})`;
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      }
    }
    requestAnimationFrame(loop);
  }
  loop();
})();

// 4. Dynamic Academic Year -> Semester Selector
(function initYearSemesterSelectors() {
  const yearMap = {
    "1st Year": ["Semester 1", "Semester 2"],
    "2nd Year": ["Semester 3", "Semester 4"],
    "3rd Year": ["Semester 5", "Semester 6"],
    "4th Year": ["Semester 7", "Semester 8"],
    "5th Year": ["Semester 9", "Semester 10"],
  };
  const allSems = Array.from({ length: 10 }, (_, i) => `Semester ${i + 1}`);

  document.querySelectorAll("select[data-semester-target]").forEach((yearEl) => {
    const semEl = document.getElementById(yearEl.dataset.semesterTarget);
    if (!semEl) return;

    function syncOptions(preserveCurrent) {
      const options = yearMap[yearEl.value] || allSems;
      const previous = semEl.value || semEl.dataset.initialSemester || "";
      semEl.innerHTML = "";
      options.forEach((sem) => {
        const opt = document.createElement("option");
        opt.value = sem;
        opt.textContent = sem;
        semEl.appendChild(opt);
      });
      if (preserveCurrent && options.includes(previous)) {
        semEl.value = previous;
      } else {
        semEl.value = options[0];
      }
      semEl.dispatchEvent(new Event("input", { bubbles: true }));
    }

    syncOptions(true);
    yearEl.addEventListener("change", () => syncOptions(false));
  });
})();
